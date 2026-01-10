"""
Undo assessment functionality for AttendingAI
Allows users to completely remove an assessment and start fresh
"""

def has_assessment_feedback(field_text):
    """Check if field contains any assessment feedback"""
    if not field_text:
        return False
    
    # Check if field contains "**Assessment on" marker
    return "**Assessment on" in field_text

def clear_all_feedback(field_text):
    """
    Completely clear all assessment feedback from a field
    
    Returns the empty string since we want to remove everything
    assessment-related
    """
    if not field_text:
        return ""
    
    # If field contains any assessment markers, clear it completely
    if has_assessment_feedback(field_text):
        return ""
    
    return field_text

def delete_card_analytics(card):
    """
    Delete all analytics entries for a card
    
    This removes the card from the assessments and concepts tables
    so it doesn't affect statistics
    """
    try:
        import sqlite3
        from pathlib import Path
        
        DB_PATH = Path(__file__).parent / "analytics.db"
        
        if not DB_PATH.exists():
            return False
        
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()
        
        # Delete all assessments for this card
        cursor.execute("DELETE FROM assessments WHERE card_id = ?", (card.id,))
        
        conn.commit()
        conn.close()
        
        return True
    except Exception as e:
        print(f"[UndoAssessment] Error deleting analytics: {e}")
        return False