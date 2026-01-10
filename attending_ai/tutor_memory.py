"""
Tutor Memory System for AttendingAI
Tracks and remembers tutor corrections for improved future grading
"""

import sqlite3
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any

# Database path (same as tutor conversations)
DB_PATH = Path(__file__).parent / "tutor_conversations.db"

def init_memory_table():
    """Initialize tutor memory table"""
    try:
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()

        cursor.execute("""
            CREATE TABLE IF NOT EXISTS tutor_memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                deck_id INTEGER NOT NULL,
                card_id INTEGER,
                correction_type TEXT NOT NULL,
                original_score INTEGER,
                revised_score INTEGER,
                reasoning TEXT,
                context TEXT,
                timestamp TEXT NOT NULL
            )
        """)

        # Create index for faster lookups
        cursor.execute("""
            CREATE INDEX IF NOT EXISTS idx_deck_memory
            ON tutor_memory(deck_id, timestamp DESC)
        """)

        conn.commit()
        conn.close()
        print("[TutorMemory] Memory table initialized")
        return True

    except Exception as e:
        print(f"[TutorMemory] Error initializing memory table: {e}")
        return False

def log_correction(deck_id, card_id, correction_type, original_score, revised_score, reasoning, context=""):
    """
    Log a tutor correction to memory

    Args:
        deck_id: Deck ID
        card_id: Card ID (optional)
        correction_type: Type of correction (e.g., "grade_too_low", "grade_too_high", "missed_concept")
        original_score: Original score given
        revised_score: Revised score
        reasoning: Reason for revision
        context: Additional context (e.g., topic, concept)

    Returns:
        bool: Success status
    """
    try:
        init_memory_table()

        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()

        cursor.execute("""
            INSERT INTO tutor_memory
            (deck_id, card_id, correction_type, original_score, revised_score,
             reasoning, context, timestamp)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            deck_id,
            card_id,
            correction_type,
            original_score,
            revised_score,
            reasoning,
            context,
            datetime.now().isoformat()
        ))

        conn.commit()
        conn.close()

        print(f"[TutorMemory] Logged correction: {correction_type} for deck {deck_id}")
        return True

    except Exception as e:
        print(f"[TutorMemory] Error logging correction: {e}")
        return False

def get_deck_memory(deck_id, limit=10):
    """
    Get recent corrections for a deck

    Args:
        deck_id: Deck ID
        limit: Maximum number of corrections to return

    Returns:
        list of dicts with correction info
    """
    try:
        init_memory_table()

        conn = sqlite3.connect(str(DB_PATH))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute("""
            SELECT *
            FROM tutor_memory
            WHERE deck_id = ?
            ORDER BY timestamp DESC
            LIMIT ?
        """, (deck_id, limit))

        corrections = [dict(row) for row in cursor.fetchall()]
        conn.close()

        return corrections

    except Exception as e:
        print(f"[TutorMemory] Error getting deck memory: {e}")
        return []

def get_all_deck_memory(deck_id):
    """Get all corrections for a deck (for display)"""
    return get_deck_memory(deck_id, limit=1000)

def analyze_correction_patterns(deck_id):
    """
    Analyze correction patterns for a deck

    Returns:
        dict with statistics about corrections
    """
    try:
        init_memory_table()

        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()

        # Get correction counts by type
        cursor.execute("""
            SELECT correction_type, COUNT(*) as count
            FROM tutor_memory
            WHERE deck_id = ?
            GROUP BY correction_type
        """, (deck_id,))

        correction_types = dict(cursor.fetchall())

        # Get average score change
        cursor.execute("""
            SELECT AVG(revised_score - original_score) as avg_change
            FROM tutor_memory
            WHERE deck_id = ? AND original_score IS NOT NULL AND revised_score IS NOT NULL
        """, (deck_id,))

        avg_change = cursor.fetchone()[0] or 0

        # Get total corrections
        cursor.execute("""
            SELECT COUNT(*) FROM tutor_memory WHERE deck_id = ?
        """, (deck_id,))

        total = cursor.fetchone()[0]

        conn.close()

        return {
            "total_corrections": total,
            "correction_types": correction_types,
            "avg_score_change": round(avg_change, 2)
        }

    except Exception as e:
        print(f"[TutorMemory] Error analyzing patterns: {e}")
        return {
            "total_corrections": 0,
            "correction_types": {},
            "avg_score_change": 0
        }

def format_memory_for_display(deck_id, limit=5):
    """
    Format memory for display in UI

    Returns:
        str: Formatted string for display
    """
    corrections = get_deck_memory(deck_id, limit)

    if not corrections:
        return "No corrections learned yet"

    lines = []
    for i, corr in enumerate(corrections, 1):
        score_change = f"{corr['original_score']}/5 → {corr['revised_score']}/5"
        date = corr['timestamp'][:10]  # Just the date
        reasoning = corr['reasoning'][:100] + "..." if len(corr['reasoning']) > 100 else corr['reasoning']

        lines.append(f"{i}. {date}: {score_change} - {reasoning}")

    return "\n".join(lines)

def classify_correction_type(original_score, revised_score, reasoning):
    """
    Classify the type of correction based on scores and reasoning

    Returns:
        str: Correction type
    """
    if revised_score > original_score:
        if "too harsh" in reasoning.lower() or "over-penalized" in reasoning.lower():
            return "grade_too_low"
        elif "correct" in reasoning.lower() or "right" in reasoning.lower():
            return "student_was_correct"
        else:
            return "grade_increased"
    elif revised_score < original_score:
        return "grade_too_high"
    else:
        return "clarification"

# Initialize table on import
init_memory_table()
