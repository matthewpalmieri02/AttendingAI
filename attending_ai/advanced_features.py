"""
Advanced Features for Freeform Answer Grader
Optional enhancements: weak-area tagging, logging, custom rubrics

To enable these features, uncomment the relevant sections in __init__.py
"""

import json
import sqlite3
from datetime import datetime
from pathlib import Path
from aqt import mw
from aqt.utils import tooltip

from .analytics import get_user_data_dir

# Database for tracking weak areas (stored in user data directory)
DB_PATH = get_user_data_dir() / "grading_log.db"

def init_database():
    """Initialize SQLite database for logging assessments"""
    conn = sqlite3.connect(str(DB_PATH))
    cursor = conn.cursor()
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS assessments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            note_id INTEGER,
            card_id INTEGER,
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
        CREATE TABLE IF NOT EXISTS weak_areas (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            note_id INTEGER,
            topic TEXT,
            error_count INTEGER DEFAULT 1,
            last_seen TEXT,
            UNIQUE(note_id, topic)
        )
    """)
    
    conn.commit()
    conn.close()

def log_assessment(card, result, user_answer):
    """
    Log assessment to database for later analysis
    
    Args:
        card: Anki card object
        result: Grading result dict
        user_answer: User's typed answer
    """
    try:
        init_database()
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()
        
        cursor.execute("""
            INSERT INTO assessments 
            (note_id, card_id, timestamp, score, percent, verdict, omissions, 
             teaching_points, flags, user_answer)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            card.note().id,
            card.id,
            datetime.now().isoformat(),
            result.get('score', 0),
            result.get('percent', 0),
            result.get('verdict', ''),
            json.dumps(result.get('omissions', [])),
            json.dumps(result.get('teaching_points', [])),
            json.dumps(result.get('flags', [])),
            user_answer[:500]  # Truncate to save space
        ))
        
        conn.commit()
        conn.close()
        return True
    except Exception as e:
        print(f"Error logging assessment: {e}")
        return False

def auto_tag_weak_cards(card, score):
    """
    Automatically tag cards based on performance
    
    Args:
        card: Anki card object
        score: Score 0-5
    """
    note = card.note()
    
    # Remove old AI tags
    tags_to_remove = ['ai_excellent', 'ai_good', 'ai_review', 'ai_weak']
    for tag in tags_to_remove:
        if note.has_tag(tag):
            note.remove_tag(tag)
    
    # Add new tag based on score
    if score >= 5:
        note.add_tag('ai_excellent')
    elif score >= 4:
        note.add_tag('ai_good')
    elif score >= 2:
        note.add_tag('ai_review')
    else:
        note.add_tag('ai_weak')
    
    # Save changes
    mw.col.update_note(note)

def track_weak_area(card, omissions):
    """
    Track weak areas by topic for focused review
    
    Args:
        card: Anki card object
        omissions: List of omissions/errors from grading
    """
    if not omissions:
        return
    
    try:
        init_database()
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()
        
        note_id = card.note().id
        timestamp = datetime.now().isoformat()
        
        for omission in omissions:
            # Extract topic from omission (first 100 chars)
            topic = omission[:100]
            
            cursor.execute("""
                INSERT INTO weak_areas (note_id, topic, last_seen, error_count)
                VALUES (?, ?, ?, 1)
                ON CONFLICT(note_id, topic) DO UPDATE SET
                    error_count = error_count + 1,
                    last_seen = ?
            """, (note_id, topic, timestamp, timestamp))
        
        conn.commit()
        conn.close()
    except Exception as e:
        print(f"Error tracking weak area: {e}")

def get_weak_areas(limit=10):
    """
    Get most common weak areas across all cards
    
    Returns:
        List of (topic, count) tuples
    """
    try:
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT topic, SUM(error_count) as total_errors
            FROM weak_areas
            GROUP BY topic
            ORDER BY total_errors DESC
            LIMIT ?
        """, (limit,))
        
        results = cursor.fetchall()
        conn.close()
        return results
    except Exception:
        return []

def create_weak_area_filtered_deck():
    """
    Create a filtered deck for cards tagged as weak
    
    Returns:
        bool: Success status
    """
    try:
        from aqt import mw
        from aqt.utils import tooltip
        
        # Create filtered deck with weak cards
        deck_name = "AI Grader - Weak Areas"
        search_query = "tag:ai_weak OR tag:ai_review"
        
        # Check if deck already exists
        deck_id = mw.col.decks.id(deck_name, create=True)
        deck = mw.col.decks.get(deck_id)
        
        # Make it a filtered deck - FIXED: Added resched field
        deck['dyn'] = True
        deck['resched'] = False  # Don't reschedule cards
        deck['terms'] = [[search_query, 50, 0]]  # 50 cards, oldest first
        
        mw.col.decks.save(deck)
        mw.col.sched.rebuild_filtered_deck(deck_id)
        
        # Count cards
        card_count = mw.col.decks.card_count(deck_id, include_subdecks=False)
        
        tooltip(f"Created filtered deck: {deck_name} ({card_count} cards)")
        print(f"[AdvancedFeatures] Created filtered deck: {deck_name}")
        
        return True
        
    except Exception as e:
        import traceback
        print(f"[AdvancedFeatures] Error creating filtered deck: {e}")
        print(traceback.format_exc())
        return False

def get_assessment_history(note_id, limit=5):
    """
    Get assessment history for a specific note
    
    Args:
        note_id: Anki note ID
        limit: Number of recent assessments to retrieve
        
    Returns:
        List of assessment dicts
    """
    try:
        conn = sqlite3.connect(str(DB_PATH))
        conn.row_factory = sqlite3.Row
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT timestamp, score, percent, verdict
            FROM assessments
            WHERE note_id = ?
            ORDER BY timestamp DESC
            LIMIT ?
        """, (note_id, limit))
        
        results = [dict(row) for row in cursor.fetchall()]
        conn.close()
        return results
    except Exception:
        return []

def calculate_progress_stats():
    """
    Calculate overall progress statistics
    
    Returns:
        Dict with stats: average_score, total_assessments, improvement_rate
    """
    try:
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()
        
        # Overall stats
        cursor.execute("""
            SELECT 
                AVG(score) as avg_score,
                COUNT(*) as total,
                AVG(CASE WHEN score >= 4 THEN 1 ELSE 0 END) * 100 as pass_rate
            FROM assessments
        """)
        
        row = cursor.fetchone()
        
        # Recent trend (last 20 vs previous 20)
        cursor.execute("""
            SELECT AVG(score) as recent_avg
            FROM (
                SELECT score FROM assessments 
                ORDER BY timestamp DESC 
                LIMIT 20
            )
        """)
        recent_avg = cursor.fetchone()[0] or 0
        
        cursor.execute("""
            SELECT AVG(score) as previous_avg
            FROM (
                SELECT score FROM assessments 
                ORDER BY timestamp DESC 
                LIMIT 40
                OFFSET 20
            )
        """)
        previous_avg = cursor.fetchone()[0] or recent_avg
        
        improvement = ((recent_avg - previous_avg) / previous_avg * 100) if previous_avg > 0 else 0
        
        conn.close()
        
        return {
            'average_score': round(row[0] or 0, 2),
            'total_assessments': row[1] or 0,
            'pass_rate': round(row[2] or 0, 1),
            'recent_average': round(recent_avg, 2),
            'improvement': round(improvement, 1)
        }
    except Exception as e:
        print(f"Error calculating stats: {e}")
        return {
            'average_score': 0,
            'total_assessments': 0,
            'pass_rate': 0,
            'recent_average': 0,
            'improvement': 0
        }

# Custom rubric modes (switch based on card tags or deck)
RUBRIC_MODES = {
    'recall': """Grade for FACTUAL RECALL.
Priority: accuracy of facts, completeness of list, exact terminology.
De-emphasize: clinical reasoning, prioritization.""",
    
    'clinical': """Grade for CLINICAL APPLICATION.
Priority: patient safety, correct diagnosis/management steps, proper prioritization.
De-emphasize: mechanism details.""",
    
    'mechanism': """Grade for MECHANISM UNDERSTANDING.
Priority: cause-effect chains, pathway steps, biochemical accuracy.
De-emphasize: clinical pearls, memorized lists."""
}

def get_rubric_for_card(card):
    """
    Select appropriate rubric based on card tags
    
    Args:
        card: Anki card object
        
    Returns:
        Rubric string
    """
    note = card.note()
    
    # Check for mode tags
    if note.has_tag('mode_recall'):
        return RUBRIC_MODES['recall']
    elif note.has_tag('mode_clinical'):
        return RUBRIC_MODES['clinical']
    elif note.has_tag('mode_mechanism'):
        return RUBRIC_MODES['mechanism']
    
    # Default rubric
    return None  # Will use default from grader.py

# Export statistics to CSV
def export_stats_to_csv(filepath=None):
    """Export all assessment data to CSV for analysis"""
    import csv
    
    if filepath is None:
        from aqt.qt import QFileDialog
        filepath, _ = QFileDialog.getSaveFileName(
            mw,
            "Export Assessment Data",
            "anki_grading_stats.csv",
            "CSV Files (*.csv)"
        )
    
    if not filepath:
        return False
    
    try:
        conn = sqlite3.connect(str(DB_PATH))
        cursor = conn.cursor()
        
        cursor.execute("""
            SELECT note_id, timestamp, score, percent, verdict, omissions
            FROM assessments
            ORDER BY timestamp DESC
        """)
        
        with open(filepath, 'w', newline='', encoding='utf-8') as f:
            writer = csv.writer(f)
            writer.writerow(['Note ID', 'Timestamp', 'Score', 'Percent', 'Verdict', 'Omissions'])
            writer.writerows(cursor.fetchall())
        
        conn.close()
        tooltip(f"Exported to {filepath}")
        return True
    except Exception as e:
        print(f"Error exporting: {e}")
        return False
