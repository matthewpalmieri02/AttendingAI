"""
Grade Revision Module for AttendingAI
Handles grade revisions when tutor identifies grading errors
"""

import sqlite3
from datetime import datetime
from pathlib import Path
from aqt import mw

from .analytics import get_user_data_dir

# Database path (same as analytics - stored in user data directory)
DB_PATH = get_user_data_dir() / "analytics.db"

def init_revision_columns():
    """Add revision columns to assessments table if they don't exist"""
    try:
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()

        # Check if columns exist
        cursor.execute("PRAGMA table_info(assessments)")
        columns = [row[1] for row in cursor.fetchall()]

        if 'revised_score' not in columns:
            cursor.execute("ALTER TABLE assessments ADD COLUMN revised_score INTEGER")
            print("[GradeRevision] Added revised_score column")

        if 'revision_reason' not in columns:
            cursor.execute("ALTER TABLE assessments ADD COLUMN revision_reason TEXT")
            print("[GradeRevision] Added revision_reason column")

        if 'revision_date' not in columns:
            cursor.execute("ALTER TABLE assessments ADD COLUMN revision_date TEXT")
            print("[GradeRevision] Added revision_date column")

        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"[GradeRevision] Error initializing revision columns: {e}")
        return False

def revise_grade(card, new_score, reasoning, conversation_id=None):
    """
    Revise a card's grade and update tags

    Args:
        card: Anki card object
        new_score: New score (0-5)
        reasoning: Reason for revision
        conversation_id: Optional tutor conversation ID

    Returns:
        tuple: (success: bool, message: str)
    """
    try:
        init_revision_columns()

        # Get the most recent assessment for this card
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()

        cursor.execute("""
            SELECT id, score, revised_score
            FROM assessments
            WHERE card_id = ?
            ORDER BY timestamp DESC
            LIMIT 1
        """, (card.id,))

        result = cursor.fetchone()
        if not result:
            conn.close()
            return False, "No previous assessment found for this card"

        assessment_id, original_score, current_revised_score = result

        # Determine the original score (if already revised, use the original)
        if current_revised_score is not None:
            original_score = cursor.execute(
                "SELECT score FROM assessments WHERE id = ?", (assessment_id,)
            ).fetchone()[0]

        # Update the assessment with revision
        cursor.execute("""
            UPDATE assessments
            SET revised_score = ?,
                revision_reason = ?,
                revision_date = ?
            WHERE id = ?
        """, (new_score, reasoning, datetime.now().isoformat(), assessment_id))

        conn.commit()
        conn.close()

        # Update auto-tags based on new score
        from .auto_tagging import auto_tag_card
        success, new_tag = auto_tag_card(card, new_score)

        # Log to tutor memory
        try:
            from .tutor_memory import log_correction, classify_correction_type

            # Get deck ID
            deck_id = card.did

            # Classify correction type
            correction_type = classify_correction_type(original_score, new_score, reasoning)

            # Log to memory
            log_correction(
                deck_id=deck_id,
                card_id=card.id,
                correction_type=correction_type,
                original_score=original_score,
                revised_score=new_score,
                reasoning=reasoning,
                context=""
            )
        except Exception as e:
            print(f"[GradeRevision] Warning: Could not log to tutor memory: {e}")

        if success:
            print(f"[GradeRevision] Revised grade from {original_score}/5 to {new_score}/5")
            print(f"[GradeRevision] Updated tag to: {new_tag}")
            return True, f"Grade revised to {new_score}/5 and tags updated"
        else:
            return True, f"Grade revised to {new_score}/5 (tag update failed)"

    except Exception as e:
        print(f"[GradeRevision] Error revising grade: {e}")
        import traceback
        traceback.print_exc()
        return False, f"Error: {str(e)}"

def get_revision_history(card_id):
    """
    Get revision history for a card

    Args:
        card_id: Anki card ID

    Returns:
        list of dicts with revision info
    """
    try:
        init_revision_columns()

        conn = sqlite3.connect(str(DB_PATH))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()

        cursor.execute("""
            SELECT score, revised_score, revision_reason, revision_date, timestamp
            FROM assessments
            WHERE card_id = ? AND revised_score IS NOT NULL
            ORDER BY timestamp DESC
        """, (card_id,))

        revisions = [dict(row) for row in cursor.fetchall()]
        conn.close()

        return revisions

    except Exception as e:
        print(f"[GradeRevision] Error getting revision history: {e}")
        return []

def has_been_revised(card_id):
    """
    Check if a card's most recent assessment has been revised

    Args:
        card_id: Anki card ID

    Returns:
        tuple: (has_revision: bool, original_score: int, revised_score: int)
    """
    try:
        init_revision_columns()

        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()

        cursor.execute("""
            SELECT score, revised_score
            FROM assessments
            WHERE card_id = ?
            ORDER BY timestamp DESC
            LIMIT 1
        """, (card_id,))

        result = cursor.fetchone()
        conn.close()

        if result and result[1] is not None:
            return True, result[0], result[1]
        else:
            return False, result[0] if result else 0, 0

    except Exception as e:
        print(f"[GradeRevision] Error checking revision status: {e}")
        return False, 0, 0

def update_tutor_conversation_with_revision(conversation_id, original_score, revised_score, revision_reason):
    """
    Update tutor conversation record with grade revision info

    Args:
        conversation_id: Tutor conversation ID
        original_score: Original score
        revised_score: New revised score
        revision_reason: Reason for revision

    Returns:
        bool: Success status
    """
    try:
        from .tutor_analytics import log_grade_revision
        return log_grade_revision(
            conversation_id,
            original_score,
            revised_score,
            revision_reason
        )
    except Exception as e:
        print(f"[GradeRevision] Error updating tutor conversation: {e}")
        return False

# Initialize revision columns on import
init_revision_columns()
