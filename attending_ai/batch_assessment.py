"""
Batch Assessment Mode for AttendingAI
Allows assessing multiple cards in sequence with progress tracking
"""

from datetime import datetime
from pathlib import Path
import json
from aqt import mw
from aqt.utils import tooltip
import logging

logger = logging.getLogger("AttendingAI.BatchAssessment")

class BatchSession:
    """Manages a batch assessment session"""
    
    def __init__(self, card_ids, session_name=None):
        """
        Initialize a batch session
        
        Args:
            card_ids: List of card IDs to assess
            session_name: Optional name for the session
        """
        self.card_ids = card_ids
        self.session_name = session_name or f"Session_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        self.current_index = 0
        self.results = []
        self.start_time = datetime.now()
        self.end_time = None
        self.paused = False
        self.pause_time = None
        self.total_pause_duration = 0
        
    def get_current_card(self):
        """Get the current card being assessed"""
        if self.current_index < len(self.card_ids):
            try:
                return mw.col.get_card(self.card_ids[self.current_index])
            except (KeyError, IndexError, AttributeError) as e:
                logger.warning(f"Card not found: {e}")
                return None
            except Exception as e:
                logger.error(f"Unexpected error getting card: {e}", exc_info=True)
                return None
        return None
    
    def add_result(self, card_id, score, result_data):
        """
        Add assessment result for a card
        
        Args:
            card_id: Card ID
            score: Score (0-5)
            result_data: Full grading result dict
        """
        self.results.append({
            'card_id': card_id,
            'score': score,
            'timestamp': datetime.now().isoformat(),
            'result': result_data
        })
    
    def advance(self):
        """Move to next card"""
        self.current_index += 1
    
    def skip_current(self):
        """Skip current card and move to next"""
        self.results.append({
            'card_id': self.card_ids[self.current_index],
            'score': None,
            'timestamp': datetime.now().isoformat(),
            'skipped': True
        })
        self.advance()
    
    def pause(self):
        """Pause the session"""
        if not self.paused:
            self.paused = True
            self.pause_time = datetime.now()
    
    def resume(self):
        """Resume the session"""
        if self.paused and self.pause_time:
            pause_duration = (datetime.now() - self.pause_time).total_seconds()
            self.total_pause_duration += pause_duration
            self.paused = False
            self.pause_time = None
    
    def complete(self):
        """Mark session as complete"""
        self.end_time = datetime.now()
    
    def get_progress(self):
        """Get current progress"""
        total = len(self.card_ids)
        completed = len([r for r in self.results if not r.get('skipped', False)])
        skipped = len([r for r in self.results if r.get('skipped', False)])
        remaining = total - completed - skipped
        
        return {
            'total': total,
            'completed': completed,
            'skipped': skipped,
            'remaining': remaining,
            'current': self.current_index + 1,
            'percent': int((completed / total * 100)) if total > 0 else 0
        }
    
    def get_statistics(self):
        """Get session statistics"""
        completed_results = [r for r in self.results if not r.get('skipped', False) and r['score'] is not None]
        
        if not completed_results:
            return {
                'total_assessed': 0,
                'average_score': 0,
                'score_distribution': {},
                'duration_seconds': 0,
                'cards_per_minute': 0
            }
        
        scores = [r['score'] for r in completed_results]
        score_distribution = {}
        for i in range(6):
            score_distribution[i] = scores.count(i)
        
        # Calculate duration (excluding pauses)
        if self.end_time:
            total_seconds = (self.end_time - self.start_time).total_seconds()
            active_seconds = total_seconds - self.total_pause_duration
        else:
            total_seconds = (datetime.now() - self.start_time).total_seconds()
            active_seconds = total_seconds - self.total_pause_duration
        
        cards_per_minute = (len(completed_results) / (active_seconds / 60)) if active_seconds > 0 else 0
        
        return {
            'total_assessed': len(completed_results),
            'total_skipped': len([r for r in self.results if r.get('skipped', False)]),
            'average_score': sum(scores) / len(scores) if scores else 0,
            'score_distribution': score_distribution,
            'duration_seconds': int(active_seconds),
            'total_time_seconds': int(total_seconds),
            'pause_duration_seconds': int(self.total_pause_duration),
            'cards_per_minute': round(cards_per_minute, 1)
        }
    
    def is_complete(self):
        """Check if session is complete"""
        return self.current_index >= len(self.card_ids)
    
    def save_session(self):
        """Save session data to file"""
        try:
            session_dir = Path(__file__).parent / "batch_sessions"
            session_dir.mkdir(exist_ok=True)
            
            session_file = session_dir / f"{self.session_name}.json"
            
            session_data = {
                'name': self.session_name,
                'card_ids': self.card_ids,
                'current_index': self.current_index,
                'results': self.results,
                'start_time': self.start_time.isoformat(),
                'end_time': self.end_time.isoformat() if self.end_time else None,
                'total_pause_duration': self.total_pause_duration,
                'statistics': self.get_statistics()
            }
            
            with open(session_file, 'w') as f:
                json.dump(session_data, f, indent=2)

            logger.info(f"Session saved: {session_file}")
            return True

        except Exception as e:
            logger.error(f"Error saving session: {e}")
            return False
    
    @staticmethod
    def load_session(session_name):
        """Load a saved session"""
        try:
            session_dir = Path(__file__).parent / "batch_sessions"
            session_file = session_dir / f"{session_name}.json"
            
            if not session_file.exists():
                return None
            
            with open(session_file, 'r') as f:
                data = json.load(f)
            
            session = BatchSession(data['card_ids'], session_name=data['name'])
            session.current_index = data['current_index']
            session.results = data['results']
            session.start_time = datetime.fromisoformat(data['start_time'])
            if data['end_time']:
                session.end_time = datetime.fromisoformat(data['end_time'])
            session.total_pause_duration = data['total_pause_duration']

            logger.info(f"Session loaded: {session_name}")
            return session

        except Exception as e:
            logger.error(f"Error loading session: {e}")
            return None


def get_cards_by_criteria(criteria_type, criteria_value, limit=50):
    """
    Get cards based on various criteria
    
    Args:
        criteria_type: 'tag', 'deck', 'search', or 'due'
        criteria_value: The value for the criteria (tag name, deck id, search query)
        limit: Maximum number of cards
    
    Returns:
        List of card IDs
    """
    try:
        if criteria_type == 'tag':
            search_query = f"tag:{criteria_value}"
        elif criteria_type == 'deck':
            deck_name = mw.col.decks.name(criteria_value)
            search_query = f'deck:"{deck_name}"'
        elif criteria_type == 'search':
            search_query = criteria_value
        elif criteria_type == 'due':
            search_query = "is:due"
        else:
            search_query = ""
        
        card_ids = mw.col.find_cards(search_query)
        
        # Limit results
        if limit and len(card_ids) > limit:
            card_ids = card_ids[:limit]
        
        return card_ids

    except Exception as e:
        logger.error(f"Error getting cards: {e}")
        return []


def format_session_summary(session):
    """
    Format session summary for display
    
    Args:
        session: BatchSession object
    
    Returns:
        Formatted string
    """
    stats = session.get_statistics()
    progress = session.get_progress()
    
    lines = []
    lines.append("=" * 70)
    lines.append("BATCH ASSESSMENT SESSION SUMMARY")
    lines.append("=" * 70)
    lines.append("")
    
    # Session info
    lines.append(f"Session: {session.session_name}")
    lines.append(f"Started: {session.start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    if session.end_time:
        lines.append(f"Ended: {session.end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    lines.append("")
    
    # Progress
    lines.append("PROGRESS")
    lines.append("-" * 70)
    lines.append(f"Total Cards: {progress['total']}")
    lines.append(f"Assessed: {stats['total_assessed']}")
    lines.append(f"Skipped: {stats['total_skipped']}")
    lines.append(f"Completion: {progress['percent']}%")
    lines.append("")
    
    # Performance
    lines.append("PERFORMANCE")
    lines.append("-" * 70)
    lines.append(f"Average Score: {stats['average_score']:.2f}/5")
    lines.append(f"Time Spent: {stats['duration_seconds'] // 60}m {stats['duration_seconds'] % 60}s")
    if stats['pause_duration_seconds'] > 0:
        lines.append(f"Paused Time: {stats['pause_duration_seconds'] // 60}m {stats['pause_duration_seconds'] % 60}s")
    lines.append(f"Speed: {stats['cards_per_minute']} cards/minute")
    lines.append("")
    
    # Score distribution
    lines.append("SCORE DISTRIBUTION")
    lines.append("-" * 70)
    dist = stats['score_distribution']
    for score in range(5, -1, -1):
        count = dist.get(score, 0)
        bar = "█" * count
        lines.append(f"{score}/5: {bar} ({count})")
    lines.append("")
    
    # Auto-tagging summary (if enabled)
    try:
        from .feature_toggles import is_enabled
        if is_enabled('auto_tagging'):
            from .auto_tagging import get_tag_stats
            tag_stats = get_tag_stats()
            lines.append("AUTO-TAG DISTRIBUTION")
            lines.append("-" * 70)
            for tag, count in tag_stats.items():
                lines.append(f"{tag}: {count}")
            lines.append("")
    except ImportError as e:
        logger.debug(f"Auto-tagging feature not available: {e}")
    except Exception as e:
        logger.error(f"Error getting auto-tag stats: {e}")
    
    lines.append("=" * 70)
    
    return "\n".join(lines)


def create_weak_cards_deck_from_session(session):
    """
    Create a filtered deck from cards that scored poorly in the session
    
    Args:
        session: BatchSession object
    
    Returns:
        bool: Success status
    """
    try:
        from aqt import mw
        from aqt.utils import tooltip
        
        # Get card IDs with low scores (0-2)
        weak_card_ids = [
            r['card_id'] for r in session.results 
            if not r.get('skipped', False) and r.get('score', 5) <= 2
        ]
        
        if not weak_card_ids:
            tooltip("No weak cards found in this session")
            return False
        
        # Create search query for these specific cards
        deck_name = f"Batch Review - {session.session_name}"
        
        # Use tag-based filtering if auto-tagging is enabled
        try:
            from .feature_toggles import is_enabled
            if is_enabled('auto_tagging'):
                search_query = "tag:ai_weak OR tag:ai_review"
            else:
                # Fallback: use specific card IDs
                # Note: This is less reliable but works without tags
                search_query = f"cid:{','.join(str(cid) for cid in weak_card_ids[:50])}"
        except ImportError:
            # If feature toggles unavailable, use tags
            logger.debug("Feature toggles module not available, using tag-based search")
            search_query = "tag:ai_weak OR tag:ai_review"
        except Exception as e:
            logger.error(f"Error checking auto-tagging feature: {e}")
            search_query = "tag:ai_weak OR tag:ai_review"
        
        # Create the filtered deck - FIXED: Added resched field
        deck_id = mw.col.decks.id(deck_name, create=True)
        deck = mw.col.decks.get(deck_id)
        
        deck['dyn'] = True
        deck['resched'] = False  # Don't reschedule cards
        deck['terms'] = [[search_query, 50, 0]]
        
        mw.col.decks.save(deck)
        mw.col.sched.rebuild_filtered_deck(deck_id)
        
        # Count actual cards
        card_count = mw.col.decks.card_count(deck_id, include_subdecks=False)

        tooltip(f"Created '{deck_name}' with {card_count} cards")
        logger.info(f"Created filtered deck with {card_count} cards")

        return True

    except Exception as e:
        logger.error(f"Error creating weak cards deck: {e}", exc_info=True)
        return False
        
        # Create search query for these specific cards
        deck_name = f"Batch Review - {session.session_name}"
        
        # Use tag-based filtering if auto-tagging is enabled
        from .feature_toggles import is_enabled
        if is_enabled('auto_tagging'):
            search_query = "tag:ai_weak OR tag:ai_review"
        else:
            # Fallback: create a custom deck with these cards
            # Note: Anki doesn't support "cid:123,456" directly, so we use tags
            search_query = f"cid:{','.join(str(cid) for cid in weak_card_ids[:50])}"
        
        # Create the filtered deck
        deck_id = mw.col.decks.id(deck_name, create=True)
        deck = mw.col.decks.get(deck_id)
        
        deck['dyn'] = True
        deck['terms'] = [[search_query, 50, 0]]
        
        mw.col.decks.save(deck)
        mw.col.sched.rebuild_filtered_deck(deck_id)
        
        tooltip(f"Created '{deck_name}' with {len(weak_card_ids)} weak cards")
        return True
        
    except Exception as e:
        print(f"[BatchAssessment] Error creating weak cards deck: {e}")
        return False
