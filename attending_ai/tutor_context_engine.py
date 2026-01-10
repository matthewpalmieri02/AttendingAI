"""
Tutor Mode Context Engine - FIXED
Gathers rich contextual information beyond a single card to improve tutoring quality
"""

from typing import List, Dict, Any, Optional
from aqt import mw


class RelatedCardsFetcher:
    """Fetches related cards from the same deck for contextual understanding"""
    
    def __init__(self, card_id: int, deck_id: int):
        self.card_id = card_id
        self.deck_id = deck_id
    
    def fetch_related_cards(self, limit: int = 5) -> List[Dict[str, Any]]:
        """
        Fetch related cards based on tags and deck
        
        Priority:
        1. Same deck + same tags (highest relevance)
        2. Same deck + overlapping tags
        3. Same deck (lowest relevance)
        
        Returns:
            List of card data dicts with question, answer, tags, relevance score
        """
        try:
            # Get the current card's tags
            current_card = mw.col.get_card(self.card_id)
            current_note = current_card.note()
            current_tags = set(current_note.tags)
            
            # FIXED: Search for cards in same deck, excluding current card
            # Use proper Anki search syntax
            card_ids = mw.col.find_cards(f"did:{self.deck_id}")
            
            # Remove current card from results
            card_ids = [cid for cid in card_ids if cid != self.card_id]
            
            if not card_ids:
                print("[TutorContext] No other cards found in deck")
                return []
            
            print(f"[TutorContext] Found {len(card_ids)} cards in deck (excluding current)")
            
            # Score and collect cards
            related_cards = []
            for cid in card_ids[:100]:  # Limit search to first 100 for performance
                try:
                    card = mw.col.get_card(cid)
                    note = card.note()
                    note_tags = set(note.tags)
                    
                    # Calculate relevance score
                    common_tags = current_tags & note_tags
                    relevance_score = len(common_tags)
                    
                    # Only include if has some relevance OR we need more cards
                    if relevance_score > 0 or len(related_cards) < limit:
                        # Get question and answer
                        from .compat import get_card_question, get_card_answer
                        question = get_card_question(card)
                        answer = get_card_answer(card)
                        
                        # Clean HTML for context (strip images, keep text)
                        question_clean = self._clean_html(question)
                        answer_clean = self._clean_html(answer)
                        
                        related_cards.append({
                            'card_id': cid,
                            'question': question_clean,
                            'answer': answer_clean,
                            'tags': list(note_tags),
                            'relevance_score': relevance_score,
                            'common_tags': list(common_tags)
                        })
                except Exception as e:
                    print(f"[TutorContext] Error processing card {cid}: {e}")
                    continue
            
            # Sort by relevance and return top N
            related_cards.sort(key=lambda x: x['relevance_score'], reverse=True)
            result = related_cards[:limit]
            
            print(f"[TutorContext] Returning {len(result)} related cards")
            return result
            
        except Exception as e:
            print(f"[TutorContext] Error fetching related cards: {e}")
            import traceback
            traceback.print_exc()
            return []
    
    def _clean_html(self, html: str) -> str:
        """Strip HTML tags and clean text for context"""
        if not html:
            return ""
        
        # Remove images
        import re
        html = re.sub(r'<img[^>]*>', '[IMAGE]', html)
        
        # Remove HTML tags
        html = re.sub(r'<[^>]+>', '', html)
        
        # Clean up whitespace
        html = re.sub(r'\s+', ' ', html).strip()
        
        # Limit length
        if len(html) > 500:
            html = html[:500] + "..."
        
        return html


class TutorContextEngine:
    """Main context engine that orchestrates gathering all contextual information"""
    
    def __init__(self, card_id: int, deck_id: int):
        self.card_id = card_id
        self.deck_id = deck_id
        self.related_cards_fetcher = RelatedCardsFetcher(card_id, deck_id)
    
    def build_full_context(self,
                          include_related_cards: bool = True,
                          related_cards_limit: int = 5,
                          include_materials: bool = True,
                          materials_max_chars: int = 50000,
                          materials_query: str = None) -> Dict[str, Any]:
        """
        Build comprehensive context for tutor mode

        Args:
            include_related_cards: Whether to include related cards
            related_cards_limit: Max number of related cards to include
            include_materials: Whether to include uploaded materials
            materials_max_chars: Maximum characters from materials (default 50K, used as fallback only)
            materials_query: Query string for RAG retrieval (if None, falls back to full dump)

        Returns:
            Dict containing all context information
        """
        context = {
            'card_id': self.card_id,
            'deck_id': self.deck_id,
            'related_cards': [],
            'deck_name': '',
            'learning_objectives': [],
            'materials': {
                'content': '',
                'metadata': {}
            }
        }

        # Get deck name
        try:
            deck = mw.col.decks.get(self.deck_id)
            context['deck_name'] = deck['name'] if deck else 'Unknown Deck'
        except:
            context['deck_name'] = 'Unknown Deck'

        # Get related cards if enabled
        if include_related_cards:
            context['related_cards'] = self.related_cards_fetcher.fetch_related_cards(
                limit=related_cards_limit
            )

        # Get deck learning objectives if available
        try:
            from .deck_config import get_learning_objectives
            context['learning_objectives'] = get_learning_objectives(self.deck_id)
        except:
            context['learning_objectives'] = []

        # Get materials if enabled - USE RAG RETRIEVAL FOR BETTER RELEVANCE
        if include_materials:
            try:
                if materials_query:
                    # Use RAG/TF-IDF retrieval for semantic search (prioritizes uploaded materials)
                    from .materials_manager import retrieve_relevant_materials
                    content, metadata = retrieve_relevant_materials(
                        deck_id=self.deck_id,
                        query=materials_query,
                        top_k=5
                    )
                    
                    # Check if RAG failed and we need to fall back
                    if metadata.get('error') == 'no_embeddings':
                        print("[TutorContext] No embeddings found, falling back to full dump")
                        from .materials_manager import get_materials_content
                        content, metadata = get_materials_content(self.deck_id, max_chars=materials_max_chars)
                    elif metadata.get('chunks_retrieved', 0) > 0:
                        chunks = metadata.get('chunks_retrieved', 0)
                        sources = len(metadata.get('sources_used', []))
                        print(f"[TutorContext] RAG retrieved {chunks} chunks from {sources} source(s)")
                else:
                    # No query provided, fall back to full dump
                    print("[TutorContext] No query provided, using full material dump")
                    from .materials_manager import get_materials_content
                    content, metadata = get_materials_content(self.deck_id, max_chars=materials_max_chars)
                
                context['materials'] = {
                    'content': content,
                    'metadata': metadata
                }
                if metadata.get('count', 0) > 0:
                    print(f"[TutorContext] Loaded {metadata['count']} material(s) for context")
            except Exception as e:
                print(f"[TutorContext] Error loading materials: {e}")
                import traceback
                traceback.print_exc()
                context['materials'] = {'content': '', 'metadata': {}}

        return context
    
    def format_context_for_prompt(self, context: Dict[str, Any]) -> str:
        """
        Format context into a string suitable for LLM prompt

        Args:
            context: Context dict from build_full_context()

        Returns:
            Formatted string for prompt injection
        """
        parts = []

        # Deck context
        if context.get('deck_name'):
            parts.append(f"DECK: {context['deck_name']}")

        # Learning objectives
        if context.get('learning_objectives'):
            parts.append("\nDECK LEARNING OBJECTIVES:")
            for i, lo in enumerate(context['learning_objectives'][:5], 1):
                parts.append(f"  {i}. {lo}")

        # Materials (most important - include early in context, highest priority)
        materials = context.get('materials', {})
        if materials.get('content'):
            metadata = materials.get('metadata', {})
            parts.append("\n" + "="*60)
            parts.append("REFERENCE MATERIALS (HIGHEST PRIORITY - USE THIS OVER INTRINSIC KNOWLEDGE):")
            parts.append("="*60)
            if metadata.get('files'):
                file_list = ', '.join(metadata['files'])
                parts.append(f"Source files: {file_list}")
                parts.append("IMPORTANT: When citing information from these materials, use format: (from {filename})")
            if metadata.get('truncated'):
                total = metadata.get('total_chars', 0)
                parts.append(f"(Showing first 50,000 of {total:,} characters)")
            parts.append("\n" + materials['content'])

        # Related cards (second priority after materials)
        related_cards = context.get('related_cards', [])
        if related_cards:
            parts.append(f"\n" + "="*60)
            parts.append(f"RELATED CARDS FROM STUDENT'S DECK ({len(related_cards)} cards) - SECOND PRIORITY:")
            parts.append("="*60)
            parts.append("Use these for conceptual explanations. When citing, use format: (from related card: [card identifier])")
            parts.append("")

            for i, card in enumerate(related_cards, 1):
                # Create a clear identifier from question preview (first 60 chars)
                question_preview = card['question'][:60].strip()
                if len(card['question']) > 60:
                    question_preview += "..."
                card_identifier = f"Card #{i}: {question_preview}"
                
                parts.append(f"\nCARD #{i} - Identifier: {card_identifier}")
                parts.append(f"Q: {card['question'][:150]}")
                parts.append(f"A: {card['answer'][:150]}")
                if card.get('common_tags'):
                    parts.append(f"   (Common tags: {', '.join(card['common_tags'])})")
                parts.append(f"   Citation format: (from related card: {card_identifier})")

        return "\n".join(parts)


def get_tutor_context(card_id: int, deck_id: int) -> Dict[str, Any]:
    """
    Convenience function to get tutor context
    
    Args:
        card_id: Anki card ID
        deck_id: Anki deck ID
    
    Returns:
        Full context dictionary
    """
    engine = TutorContextEngine(card_id, deck_id)
    return engine.build_full_context(
        include_related_cards=True,
        related_cards_limit=5
    )


def format_context_for_tutor(card_id: int, deck_id: int) -> str:
    """
    Convenience function to get formatted context string
    
    Args:
        card_id: Anki card ID
        deck_id: Anki deck ID
    
    Returns:
        Formatted context string for prompt
    """
    engine = TutorContextEngine(card_id, deck_id)
    context = engine.build_full_context()
    return engine.format_context_for_prompt(context)