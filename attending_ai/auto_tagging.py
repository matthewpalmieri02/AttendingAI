"""
Auto-tagging system for AttendingAI
Automatically tags cards based on assessment performance
"""

from aqt import mw
from aqt.utils import tooltip
import logging

logger = logging.getLogger("AttendingAI.AutoTagging")

# Tag definitions
TAG_DEFINITIONS = {
    'excellent': {
        'name': 'ai_excellent',
        'threshold': 5,
        'description': 'Perfect answer (5/5)'
    },
    'good': {
        'name': 'ai_good',
        'threshold': 4,
        'description': 'Good answer (4/5)'
    },
    'review': {
        'name': 'ai_review',
        'threshold': 2,
        'description': 'Needs review (2-3/5)'
    },
    'weak': {
        'name': 'ai_weak',
        'threshold': 0,
        'description': 'Weak answer (0-1/5)'
    }
}

ALL_AI_TAGS = [tag['name'] for tag in TAG_DEFINITIONS.values()]

def auto_tag_card(card, score):
    """
    Automatically tag a card based on its assessment score
    
    Args:
        card: Anki card object
        score: Assessment score (0-5)
    
    Returns:
        tuple: (success: bool, tag_applied: str)
    """
    try:
        note = card.note()
        
        # Remove all existing AI tags first
        for tag in ALL_AI_TAGS:
            if note.has_tag(tag):
                note.remove_tag(tag)
        
        # Determine which tag to apply based on score
        tag_to_apply = None
        if score >= 5:
            tag_to_apply = TAG_DEFINITIONS['excellent']['name']
        elif score >= 4:
            tag_to_apply = TAG_DEFINITIONS['good']['name']
        elif score >= 2:
            tag_to_apply = TAG_DEFINITIONS['review']['name']
        else:
            tag_to_apply = TAG_DEFINITIONS['weak']['name']
        
        # Apply the new tag
        if tag_to_apply:
            note.add_tag(tag_to_apply)
        
        # Save the note
        from .compat import update_note_compat
        update_note_compat(note)

        logger.info(f"Tagged card with '{tag_to_apply}' (score: {score}/5)")
        return True, tag_to_apply

    except Exception as e:
        logger.error(f"Error tagging card: {e}")
        return False, None

def remove_auto_tags(card):
    """
    Remove all AI auto-tags from a card
    
    Args:
        card: Anki card object
    
    Returns:
        bool: Success status
    """
    try:
        note = card.note()
        
        tags_removed = []
        for tag in ALL_AI_TAGS:
            if note.has_tag(tag):
                note.remove_tag(tag)
                tags_removed.append(tag)
        
        if tags_removed:
            from .compat import update_note_compat
            update_note_compat(note)
            logger.info(f"Removed tags: {', '.join(tags_removed)}")

        return True

    except Exception as e:
        logger.error(f"Error removing tags: {e}")
        return False

def get_card_tag(card):
    """
    Get the current AI auto-tag on a card, if any
    
    Args:
        card: Anki card object
    
    Returns:
        str or None: The AI tag, or None if no tag
    """
    try:
        note = card.note()
        
        for tag in ALL_AI_TAGS:
            if note.has_tag(tag):
                return tag
        
        return None

    except Exception as e:
        logger.error(f"Error getting card tag: {e}")
        return None

def get_tag_stats():
    """
    Get statistics about tagged cards
    
    Returns:
        dict: Tag name -> count
    """
    try:
        stats = {}
        
        for tag in ALL_AI_TAGS:
            # Search for cards with this tag
            card_ids = mw.col.find_cards(f"tag:{tag}")
            stats[tag] = len(card_ids)
        
        return stats

    except Exception as e:
        logger.error(f"Error getting tag stats: {e}")
        return {}

def create_filtered_deck_by_tag(tag_name, deck_name=None, limit=50):
    """
    Create a filtered deck for cards with a specific tag
    
    Args:
        tag_name: The tag to filter by (e.g., 'ai_weak')
        deck_name: Optional custom name for the deck
        limit: Maximum number of cards
    
    Returns:
        bool: Success status
    """
    try:
        from aqt import mw
        from aqt.utils import tooltip
        
        if deck_name is None:
            # Get human-readable name from tag definitions
            tag_display = tag_name.replace('ai_', '').title()
            deck_name = f"AttendingAI - {tag_display} Cards"
        
        # Create or get the deck
        deck_id = mw.col.decks.id(deck_name, create=True)
        deck = mw.col.decks.get(deck_id)
        
        # Make it a filtered deck - FIXED: Added resched field
        deck['dyn'] = True
        deck['resched'] = False  # Don't reschedule cards when studying
        deck['terms'] = [[f"tag:{tag_name}", limit, 0]]  # search query, limit, order
        
        # Save and rebuild
        mw.col.decks.save(deck)
        mw.col.sched.rebuild_filtered_deck(deck_id)
        
        # Count cards in deck
        card_count = mw.col.decks.card_count(deck_id, include_subdecks=False)

        tooltip(f"Created '{deck_name}' with {card_count} cards")
        logger.info(f"Created filtered deck: {deck_name}")

        return True

    except Exception as e:
        logger.error(f"Error creating filtered deck: {e}", exc_info=True)
        return False

def bulk_retag_from_history(days=30):
    """
    Retroactively tag cards based on assessment history
    
    Args:
        days: Look back this many days in history
    
    Returns:
        dict: Statistics about retagging
    """
    try:
        from .analytics import get_recent_assessments
        from datetime import datetime, timedelta
        
        cutoff = datetime.now() - timedelta(days=days)
        
        # Get all recent assessments
        assessments = get_recent_assessments(limit=1000)  # Get more assessments
        
        # Group by card_id, keep only the most recent
        card_scores = {}
        for assess in assessments:
            card_id = assess.get('card_id')
            score = assess.get('score', 0)
            timestamp = assess.get('timestamp', '')
            
            if card_id and timestamp:
                try:
                    assess_time = datetime.fromisoformat(timestamp)
                    if assess_time > cutoff:
                        # Keep only if this is the most recent for this card
                        if card_id not in card_scores or assess_time > card_scores[card_id]['time']:
                            card_scores[card_id] = {'score': score, 'time': assess_time}
                except (ValueError, TypeError) as e:
                    logger.warning(f"Invalid timestamp format: {timestamp}, error: {e}")
                except Exception as e:
                    logger.error(f"Unexpected error parsing timestamp: {e}")
        
        # Apply tags
        stats = {'tagged': 0, 'failed': 0, 'skipped': 0}
        
        for card_id, data in card_scores.items():
            try:
                card = mw.col.get_card(card_id)
                success, tag = auto_tag_card(card, data['score'])

                if success:
                    stats['tagged'] += 1
                else:
                    stats['failed'] += 1
            except (KeyError, AttributeError) as e:
                logger.warning(f"Card {card_id} not found or invalid: {e}")
                stats['skipped'] += 1
            except Exception as e:
                logger.error(f"Error tagging card {card_id}: {e}")
                stats['skipped'] += 1

        logger.info(f"Bulk retag complete: {stats}")
        return stats

    except Exception as e:
        logger.error(f"Error in bulk retag: {e}")
        return {'tagged': 0, 'failed': 0, 'skipped': 0, 'error': str(e)}
