"""
Analytics and statistics for AttendingAI
Tracks performance metrics and generates insights
"""

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from aqt import mw
import threading
from contextlib import contextmanager
import atexit

# Store database in Anki user data directory to persist across add-on updates
# Uses Anki's profile base directory + attending_ai subdirectory
def get_user_data_dir():
    """Get AttendingAI user data directory in Anki's profile folder"""
    if mw and mw.pm:
        user_dir = Path(mw.pm.base) / "attending_ai"
    else:
        # Fallback to add-on directory if mw not available (should not happen in normal use)
        user_dir = Path(__file__).parent / "user_data"
    user_dir.mkdir(parents=True, exist_ok=True)
    return user_dir

DB_PATH = get_user_data_dir() / "analytics.db"

# SECURITY FIX #7: Global database lock for thread-safe access
_db_lock = threading.Lock()
_db_connection = None
_db_initialized = False

@contextmanager
def get_db_connection():
    """
    Context manager for thread-safe database access.

    Acquires lock, provides connection, releases lock on exit.
    Enables WAL mode for better concurrency.
    """
    global _db_connection, _db_initialized

    _db_lock.acquire()
    try:
        # Create persistent connection if needed
        if _db_connection is None:
            _db_connection = sqlite3.connect(
                str(DB_PATH),
                timeout=30.0,  # Increased timeout
                check_same_thread=False
            )

            # Enable WAL mode for better concurrency
            if not _db_initialized:
                _db_connection.execute("PRAGMA journal_mode=WAL")
                _db_connection.execute("PRAGMA busy_timeout=30000")
                _db_initialized = True

        yield _db_connection
        _db_connection.commit()

    except Exception as e:
        if _db_connection:
            _db_connection.rollback()
        raise e
    finally:
        _db_lock.release()

def init_database():
    """Initialize analytics database with thread-safe access"""
    # SECURITY FIX #7: Use thread-safe connection manager
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS assessments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    note_id INTEGER,
                    card_id INTEGER,
                    deck_id INTEGER,
                    timestamp TEXT,
                    score INTEGER,
                    percent INTEGER,
                    verdict TEXT,
                    omissions TEXT,
                    teaching_points TEXT,
                    flags TEXT,
                    user_answer TEXT
                )
            """)

            cursor.execute("""
                CREATE TABLE IF NOT EXISTS concepts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    deck_id INTEGER,
                    concept TEXT,
                    error_count INTEGER DEFAULT 1,
                    last_seen TEXT,
                    UNIQUE(deck_id, concept)
                )
            """)
            # Commit is handled by context manager
    except Exception as e:
        print(f"[Analytics] Error initializing database: {e}")

def log_assessment(card, deck_id, result, user_answer):
    """Log an assessment to the database with thread-safe access"""
    # SECURITY FIX #7: Use thread-safe connection manager
    try:
        init_database()

        import json
        with get_db_connection() as conn:
            cursor = conn.cursor()

            cursor.execute("""
                INSERT INTO assessments
                (note_id, card_id, deck_id, timestamp, score, percent, verdict, omissions,
                 teaching_points, flags, user_answer)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                card.note().id,
                card.id,
                deck_id,
                datetime.now().isoformat(),
                result.get('score', 0),
                result.get('percent', 0),
                result.get('verdict', ''),
                json.dumps(result.get('omissions', [])),
                json.dumps(result.get('teaching_points', [])),
                json.dumps(result.get('flags', [])),
                user_answer[:500]
            ))

            # Track concepts from omissions
            omissions = result.get('omissions', [])
            for omission in omissions:
                concept = omission[:100]
                cursor.execute("""
                    INSERT INTO concepts (deck_id, concept, last_seen, error_count)
                    VALUES (?, ?, ?, 1)
                    ON CONFLICT(deck_id, concept) DO UPDATE SET
                        error_count = error_count + 1,
                        last_seen = ?
                """, (deck_id, concept, datetime.now().isoformat(), datetime.now().isoformat()))

            # Commit is handled by context manager
            return True
    except Exception as e:
        print(f"[Analytics] Error logging assessment: {e}")
        return False

def get_statistics(deck_id=None, days=30):
    """
    Get statistics for a deck or all decks with thread-safe access

    Returns:
        dict with stats
    """
    # SECURITY FIX #7: Use thread-safe connection manager
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()

            cutoff = (datetime.now() - timedelta(days=days)).isoformat()

            if deck_id:
                where_clause = "WHERE deck_id = ? AND timestamp > ?"
                params = (deck_id, cutoff)
            else:
                where_clause = "WHERE timestamp > ?"
                params = (cutoff,)

            # Overall stats
            cursor.execute(f"""
                SELECT
                    COUNT(*) as total,
                    AVG(score) as avg_score,
                    MAX(score) as best_score,
                    MIN(score) as worst_score,
                    SUM(CASE WHEN score >= 4 THEN 1 ELSE 0 END) as excellent_count
                FROM assessments
                {where_clause}
            """, params)

            row = cursor.fetchone()

            stats = {
                'total_assessments': row[0] or 0,
                'average_score': round(row[1] or 0, 2),
                'best_score': row[2] or 0,
                'worst_score': row[3] or 0,
                'excellent_count': row[4] or 0,
                'success_rate': round((row[4] or 0) / (row[0] or 1) * 100, 1) if row[0] else 0,
            }

            # Trend (comparing last 7 days to previous 7)
            recent_cutoff = (datetime.now() - timedelta(days=7)).isoformat()
            older_cutoff = (datetime.now() - timedelta(days=14)).isoformat()

            cursor.execute(f"""
                SELECT AVG(score) FROM assessments
                WHERE timestamp > ? {f'AND deck_id = ?' if deck_id else ''}
            """, [recent_cutoff] + ([deck_id] if deck_id else []))
            recent_avg = cursor.fetchone()[0] or 0

            cursor.execute(f"""
                SELECT AVG(score) FROM assessments
                WHERE timestamp > ? AND timestamp < ? {f'AND deck_id = ?' if deck_id else ''}
            """, [older_cutoff, recent_cutoff] + ([deck_id] if deck_id else []))
            older_avg = cursor.fetchone()[0] or 0

            # Calculate improvement trend with better error handling
            if older_avg > 0:
                improvement = ((recent_avg - older_avg) / older_avg * 100)
            elif recent_avg > 0 and older_avg == 0:
                improvement = 100  # New assessments, consider as improvement
            else:
                improvement = 0  # No data or no change

            stats['improvement_trend'] = round(improvement, 1)

            # Commit is handled by context manager
            return stats
    except Exception as e:
        print(f"[Analytics] Error getting statistics: {e}")
        return {}

def get_weak_concepts(deck_id, limit=10):
    """Get most problematic concepts for a deck with thread-safe access"""
    # SECURITY FIX #7: Use thread-safe connection manager
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()

            cursor.execute("""
                SELECT concept, error_count, last_seen
                FROM concepts
                WHERE deck_id = ?
                ORDER BY error_count DESC
                LIMIT ?
            """, (deck_id, limit))

            results = cursor.fetchall()
            return results
    except Exception as e:
        print(f"[Analytics] Error getting weak concepts: {e}")
        return []

def get_card_assessment_history(card_id, limit=5):
    """Get assessment history for a specific card with thread-safe access"""
    # SECURITY FIX #7: Use thread-safe connection manager
    try:
        with get_db_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            cursor.execute("""
                SELECT timestamp, score, percent, verdict, omissions, teaching_points
                FROM assessments
                WHERE card_id = ?
                ORDER BY timestamp DESC
                LIMIT ?
            """, (card_id, limit))

            results = [dict(row) for row in cursor.fetchall()]
            return results
    except Exception as e:
        print(f"[Analytics] Error getting card assessment history: {e}")
        return []

def get_recent_assessments(card_id=None, deck_id=None, limit=10):
    """Get recent assessment history with thread-safe access"""
    # SECURITY FIX #7: Use thread-safe connection manager
    try:
        with get_db_connection() as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()

            if card_id:
                # Get assessments for specific card
                cursor.execute("""
                    SELECT timestamp, score, percent, verdict, card_id
                    FROM assessments
                    WHERE card_id = ?
                    ORDER BY timestamp DESC
                    LIMIT ?
                """, (card_id, limit))
            elif deck_id:
                # Get assessments for specific deck
                cursor.execute("""
                    SELECT timestamp, score, percent, verdict, card_id
                    FROM assessments
                    WHERE deck_id = ?
                    ORDER BY timestamp DESC
                    LIMIT ?
                """, (deck_id, limit))
            else:
                # Get all recent assessments
                cursor.execute("""
                    SELECT timestamp, score, percent, verdict, card_id
                    FROM assessments
                    ORDER BY timestamp DESC
                    LIMIT ?
                """, (limit,))

            results = [dict(row) for row in cursor.fetchall()]
            return results
    except Exception as e:
        print(f"[Analytics] Error getting recent assessments: {e}")
        return []

def get_score_distribution(deck_id, days=30):
    """Get distribution of scores over time period with thread-safe access"""
    # SECURITY FIX #7: Use thread-safe connection manager
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()

            cutoff = (datetime.now() - timedelta(days=days)).isoformat()

            cursor.execute("""
                SELECT score, COUNT(*) as count
                FROM assessments
                WHERE deck_id = ? AND timestamp > ?
                GROUP BY score
                ORDER BY score
            """, (deck_id, cutoff))

            distribution = {i: 0 for i in range(6)}
            for score, count in cursor.fetchall():
                distribution[score] = count

            return distribution
    except Exception as e:
        print(f"[Analytics] Error getting score distribution: {e}")
        return {i: 0 for i in range(6)}

def clear_old_data(days=90):
    """Clean up assessments older than N days with thread-safe access"""
    # SECURITY FIX #7: Use thread-safe connection manager
    try:
        with get_db_connection() as conn:
            cursor = conn.cursor()

            cutoff = (datetime.now() - timedelta(days=days)).isoformat()

            cursor.execute("DELETE FROM assessments WHERE timestamp < ?", (cutoff,))
            rowcount = cursor.rowcount
            # Commit is handled by context manager
            return rowcount
    except Exception as e:
        print(f"[Analytics] Error clearing old data: {e}")
        return 0

def cleanup_db_connection():
    """Clean up database connection on exit"""
    global _db_connection
    if _db_connection:
        try:
            _db_connection.close()
        except Exception:
            pass

# Register cleanup handler
atexit.register(cleanup_db_connection)

# Ensure tables exist on import to avoid missing-table errors elsewhere
init_database()
