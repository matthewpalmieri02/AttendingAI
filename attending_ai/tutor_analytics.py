"""
Tutor Mode Analytics and Training Data Collection
Logs conversations and prepares data for fine-tuning
"""

import sqlite3
import json
from pathlib import Path
from datetime import datetime
from typing import List, Dict, Any, Optional
import threading
from contextlib import contextmanager
import atexit

# SECURITY FIX #7: Global database lock for thread-safe access
_tutor_db_lock = threading.Lock()
_tutor_db_connection = None
_tutor_db_initialized = False

@contextmanager
def get_tutor_db_connection(db_path):
    """
    Context manager for thread-safe tutor database access.

    Acquires lock, provides connection, releases lock on exit.
    Enables WAL mode for better concurrency.
    """
    global _tutor_db_connection, _tutor_db_initialized

    _tutor_db_lock.acquire()
    try:
        # Create persistent connection if needed
        if _tutor_db_connection is None:
            _tutor_db_connection = sqlite3.connect(
                str(db_path),
                timeout=30.0,  # Increased timeout
                check_same_thread=False
            )

            # Enable WAL mode for better concurrency
            if not _tutor_db_initialized:
                _tutor_db_connection.execute("PRAGMA journal_mode=WAL")
                _tutor_db_connection.execute("PRAGMA busy_timeout=30000")
                _tutor_db_initialized = True

        yield _tutor_db_connection
        _tutor_db_connection.commit()

    except Exception as e:
        if _tutor_db_connection:
            _tutor_db_connection.rollback()
        raise e
    finally:
        _tutor_db_lock.release()


class TutorAnalytics:
    """Analytics and data logging for Tutor Mode conversations"""

    def __init__(self):
        self.db_path = Path(__file__).parent / "tutor_conversations.db"
        self._initialize_database()
    
    def _initialize_database(self):
        """Create database and tables if they don't exist with thread-safe access"""
        # SECURITY FIX #7: Use thread-safe connection manager
        try:
            with get_tutor_db_connection(self.db_path) as conn:
                cursor = conn.cursor()

                cursor.execute("""
                    CREATE TABLE IF NOT EXISTS tutor_conversations (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        card_id INTEGER NOT NULL,
                        deck_id INTEGER NOT NULL,
                        timestamp TEXT NOT NULL,
                        assessment_score INTEGER,
                        assessment_percent INTEGER,
                        assessment_verdict TEXT,
                        user_answer TEXT,
                        question TEXT,
                        official_answer TEXT,
                        conversation_json TEXT NOT NULL,
                        conversation_length INTEGER,
                        grade_revised BOOLEAN DEFAULT 0,
                        original_score INTEGER,
                        revised_score INTEGER,
                        revision_reason TEXT,
                        user_satisfaction INTEGER,
                        context_used TEXT,
                        related_cards_count INTEGER DEFAULT 0,
                        materials_uploaded INTEGER DEFAULT 0
                    )
                """)

                # Commit is handled by context manager
                print("[TutorAnalytics] Database initialized successfully")

        except Exception as e:
            print(f"[TutorAnalytics] Error initializing database: {e}")
    
    def log_conversation(self,
                        card_id: int,
                        deck_id: int,
                        assessment_result: Dict[str, Any],
                        user_answer: str,
                        question: str,
                        official_answer: str,
                        conversation_history: List[Dict[str, str]],
                        satisfaction_rating: Optional[int] = None,
                        context_info: Optional[Dict[str, Any]] = None) -> Optional[int]:
        """
        Log a complete tutor conversation with thread-safe access

        Args:
            card_id: Anki card ID
            deck_id: Deck ID
            assessment_result: Original assessment result dict
            user_answer: Student's original answer
            question: Card question
            official_answer: Card official answer
            conversation_history: List of {user: str, tutor: str} exchanges
            satisfaction_rating: Optional 1-5 star rating
            context_info: Optional context data (related cards, materials)

        Returns:
            Conversation ID if successful, None otherwise
        """
        # SECURITY FIX #7 & #8: Use thread-safe connection manager with size limits
        try:
            with get_tutor_db_connection(self.db_path) as conn:
                cursor = conn.cursor()

                # SECURITY FIX #8: Limit conversation history before storing
                MAX_EXCHANGES = 50
                MAX_JSON_SIZE = 50000  # 50KB max

                # Truncate history if needed
                limited_history = conversation_history[-MAX_EXCHANGES:] if conversation_history else []

                # Truncate each message
                for exchange in limited_history:
                    if "user" in exchange:
                        exchange["user"] = exchange["user"][:2000]
                    if "tutor" in exchange:
                        exchange["tutor"] = exchange["tutor"][:5000]

                # Serialize and check size
                conversation_json = json.dumps(limited_history)
                if len(conversation_json) > MAX_JSON_SIZE:
                    # Further truncate
                    limited_history = limited_history[-20:]  # Only keep last 20
                    conversation_json = json.dumps(limited_history)

                # Prepare context info
                related_cards_count = 0
                materials_uploaded = 0
                context_used = ""

                if context_info:
                    related_cards_count = len(context_info.get('related_cards', []))
                    materials_uploaded = len(context_info.get('materials', []))
                    context_used = json.dumps(context_info)

                # Insert conversation
                cursor.execute("""
                    INSERT INTO tutor_conversations (
                        card_id, deck_id, timestamp,
                        assessment_score, assessment_percent, assessment_verdict,
                        user_answer, question, official_answer,
                        conversation_json, conversation_length,
                        user_satisfaction, context_used,
                        related_cards_count, materials_uploaded
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    card_id, deck_id, datetime.now().isoformat(),
                    assessment_result.get('score', 0),
                    assessment_result.get('percent', 0),
                    assessment_result.get('verdict', ''),
                    user_answer[:1000], question[:1000], official_answer[:1000],  # Truncate these too
                    conversation_json,
                    len(limited_history),
                    satisfaction_rating,
                    context_used[:10000],  # Limit context size
                    related_cards_count,
                    materials_uploaded
                ))

                conversation_id = cursor.lastrowid
                # Commit is handled by context manager

                print(f"[TutorAnalytics] Logged conversation {conversation_id}")
                return conversation_id

        except Exception as e:
            print(f"[TutorAnalytics] Error logging conversation: {e}")
            return None
    
    def log_grade_revision(self,
                          conversation_id: int,
                          original_score: int,
                          revised_score: int,
                          revision_reason: str):
        """
        Log a grade revision event with thread-safe access

        Args:
            conversation_id: ID from log_conversation()
            original_score: Original assessment score
            revised_score: New revised score
            revision_reason: Explanation for revision
        """
        # SECURITY FIX #7: Use thread-safe connection manager
        try:
            with get_tutor_db_connection(self.db_path) as conn:
                cursor = conn.cursor()

                cursor.execute("""
                    UPDATE tutor_conversations
                    SET grade_revised = 1,
                        original_score = ?,
                        revised_score = ?,
                        revision_reason = ?
                    WHERE id = ?
                """, (original_score, revised_score, revision_reason, conversation_id))

                # Commit is handled by context manager

                print(f"[TutorAnalytics] Logged grade revision for conversation {conversation_id}")

        except Exception as e:
            print(f"[TutorAnalytics] Error logging grade revision: {e}")
    
    def get_conversation_stats(self) -> Dict[str, Any]:
        """
        Get overall statistics about tutor conversations with thread-safe access

        Returns:
            Dict with stats like total conversations, avg length, satisfaction, etc.
        """
        # SECURITY FIX #7: Use thread-safe connection manager
        try:
            with get_tutor_db_connection(self.db_path) as conn:
                cursor = conn.cursor()

                # Total conversations
                cursor.execute("SELECT COUNT(*) FROM tutor_conversations")
                total = cursor.fetchone()[0]

                # Average conversation length
                cursor.execute("SELECT AVG(conversation_length) FROM tutor_conversations")
                avg_length = cursor.fetchone()[0] or 0

                # Average satisfaction (where rated)
                cursor.execute("""
                    SELECT AVG(user_satisfaction)
                    FROM tutor_conversations
                    WHERE user_satisfaction IS NOT NULL
                """)
                avg_satisfaction = cursor.fetchone()[0]

                # Grade revisions
                cursor.execute("SELECT COUNT(*) FROM tutor_conversations WHERE grade_revised = 1")
                revisions = cursor.fetchone()[0]

                # Context usage
                cursor.execute("SELECT AVG(related_cards_count) FROM tutor_conversations")
                avg_related_cards = cursor.fetchone()[0] or 0

                return {
                    'total_conversations': total,
                    'avg_conversation_length': round(avg_length, 2),
                    'avg_satisfaction': round(avg_satisfaction, 2) if avg_satisfaction else None,
                    'grade_revisions': revisions,
                    'revision_rate': round(revisions / total * 100, 2) if total > 0 else 0,
                    'avg_related_cards_used': round(avg_related_cards, 2)
                }

        except Exception as e:
            print(f"[TutorAnalytics] Error getting stats: {e}")
            return {}
    
    def export_to_jsonl(self, output_file: str = "tutor_training_data.jsonl") -> bool:
        """
        Export conversations to JSONL format for fine-tuning with thread-safe access

        Format:
        {"prompt": "...", "completion": "...", "metadata": {...}}

        Args:
            output_file: Output filename

        Returns:
            True if successful
        """
        # SECURITY FIX #7: Use thread-safe connection manager
        try:
            with get_tutor_db_connection(self.db_path) as conn:
                cursor = conn.cursor()

                cursor.execute("""
                    SELECT
                        card_id, deck_id, assessment_score, assessment_percent,
                        assessment_verdict, user_answer, question, official_answer,
                        conversation_json, user_satisfaction, grade_revised,
                        related_cards_count
                    FROM tutor_conversations
                    WHERE conversation_length > 0
                """)

                rows = cursor.fetchall()

            # Process data outside of lock for better concurrency
            output_path = Path(__file__).parent / output_file
            training_examples = []

            for row in rows:
                (card_id, deck_id, score, percent, verdict, user_answer,
                 question, official_answer, conv_json, satisfaction, revised,
                 related_cards) = row

                conversation = json.loads(conv_json)

                # Build context for each exchange
                for i, exchange in enumerate(conversation):
                    # Build prompt with assessment context + conversation history
                    context_parts = [
                        f"ASSESSMENT: Score {score}/5 ({percent}%)",
                        f"Verdict: {verdict}",
                        f"Question: {question[:200]}...",
                        f"Student Answer: {user_answer[:200]}...",
                        f"Official Answer: {official_answer[:200]}..."
                    ]

                    # Add previous conversation for context
                    if i > 0:
                        context_parts.append("\nPREVIOUS CONVERSATION:")
                        for j in range(max(0, i-3), i):  # Last 3 exchanges
                            context_parts.append(f"Student: {conversation[j]['user']}")
                            context_parts.append(f"Tutor: {conversation[j]['tutor']}")

                    context_parts.append(f"\nSTUDENT QUESTION: {exchange['user']}")

                    prompt = "\n".join(context_parts)
                    completion = exchange['tutor']

                    training_example = {
                        "prompt": prompt,
                        "completion": completion,
                        "metadata": {
                            "card_id": card_id,
                            "deck_id": deck_id,
                            "assessment_score": score,
                            "conversation_position": i,
                            "user_satisfaction": satisfaction,
                            "grade_revised": bool(revised),
                            "related_cards_used": related_cards
                        }
                    }

                    training_examples.append(training_example)

            # Write to JSONL
            with open(output_path, 'w') as f:
                for example in training_examples:
                    f.write(json.dumps(example) + '\n')

            print(f"[TutorAnalytics] Exported {len(training_examples)} training examples to {output_path}")
            return True

        except Exception as e:
            print(f"[TutorAnalytics] Error exporting training data: {e}")
            import traceback
            traceback.print_exc()
            return False
    
    def get_card_tutor_history(self, card_id: int, limit: int = 5) -> List[Dict[str, Any]]:
        """
        Get past tutor conversations for a specific card with thread-safe access

        Args:
            card_id: Card ID to get history for
            limit: Max number of conversations to return

        Returns:
            List of conversation summaries
        """
        # SECURITY FIX #7: Use thread-safe connection manager
        try:
            with get_tutor_db_connection(self.db_path) as conn:
                cursor = conn.cursor()

                cursor.execute("""
                    SELECT
                        id, timestamp, conversation_length, user_satisfaction,
                        assessment_score, grade_revised, revised_score
                    FROM tutor_conversations
                    WHERE card_id = ?
                    ORDER BY timestamp DESC
                    LIMIT ?
                """, (card_id, limit))

                history = []
                for row in cursor.fetchall():
                    conv_id, timestamp, length, satisfaction, score, revised, new_score = row
                    history.append({
                        'conversation_id': conv_id,
                        'timestamp': timestamp,
                        'exchanges': length,
                        'satisfaction': satisfaction,
                        'original_score': score,
                        'grade_revised': bool(revised),
                        'revised_score': new_score
                    })

                return history

        except Exception as e:
            print(f"[TutorAnalytics] Error getting card history: {e}")
            return []


# SECURITY FIX #7: Add cleanup handler for tutor database connection
def cleanup_tutor_db_connection():
    """Clean up tutor database connection on exit"""
    global _tutor_db_connection
    if _tutor_db_connection:
        try:
            _tutor_db_connection.close()
        except Exception:
            pass

# Register cleanup handler
atexit.register(cleanup_tutor_db_connection)
