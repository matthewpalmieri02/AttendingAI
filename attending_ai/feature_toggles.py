"""
Feature toggle system for AttendingAI
Allows users to enable/disable features individually
"""

import json
from pathlib import Path

TOGGLES_FILE = Path(__file__).parent / "feature_toggles.json"

# Default feature toggles
DEFAULT_TOGGLES = {
    "analytics": {
        "name": "Assessment Analytics",
        "description": "Track assessments, scores, and weak areas over time",
        "enabled": True
    },
    "feedback_history": {
        "name": "Assessment History",
        "description": "View past assessments for the current card",
        "enabled": True
    },
    "learning_objectives": {
        "name": "Learning Objectives",
        "description": "Match and display relevant learning objectives",
        "enabled": True
    },
    "custom_rubrics": {
        "name": "Custom Rubrics",
        "description": "Use deck-specific grading rubrics",
        "enabled": True
    },
    "tone_selection": {
        "name": "Feedback Tones",
        "description": "Choose different feedback styles",
        "enabled": True
    },
    "multimodal_grading": {
        "name": "Image Grading",
        "description": "Grade answers with image interpretation",
        "enabled": False
    },
    "auto_tagging": {
        "name": "Auto-Tagging",
        "description": "Automatically tag cards based on performance (ai_excellent, ai_good, ai_review, ai_weak)",
        "enabled": True
    },
    "lo_confidence": {
        "name": "LO Confidence Scoring",
        "description": "Show confidence scores for learning objective alignment",
        "enabled": True
    }
}

def load_toggles():
    """Load feature toggles from file"""
    toggles = DEFAULT_TOGGLES.copy()
    
    if TOGGLES_FILE.exists():
        try:
            with open(TOGGLES_FILE, 'r') as f:
                saved = json.load(f)
                # Merge saved toggles with defaults (preserves new features)
                for key in toggles:
                    if key in saved:
                        toggles[key]['enabled'] = saved[key].get('enabled', toggles[key]['enabled'])
        except Exception as e:
            print(f"[FeatureToggles] Error loading toggles: {e}")
    
    return toggles

def save_toggles(toggles):
    """Save feature toggles to file"""
    try:
        # Only save the enabled state, not the full objects
        to_save = {key: {"enabled": val['enabled']} for key, val in toggles.items()}
        with open(TOGGLES_FILE, 'w') as f:
            json.dump(to_save, f, indent=2)
        return True
    except Exception as e:
        print(f"[FeatureToggles] Error saving toggles: {e}")
        return False

def is_enabled(feature_key):
    """Check if a feature is enabled"""
    toggles = load_toggles()
    return toggles.get(feature_key, {}).get('enabled', False)

def set_enabled(feature_key, enabled):
    """Enable or disable a feature"""
    toggles = load_toggles()
    if feature_key in toggles:
        toggles[feature_key]['enabled'] = enabled
        return save_toggles(toggles)
    return False

def get_feature_name(feature_key):
    """Get display name for a feature"""
    toggles = load_toggles()
    return toggles.get(feature_key, {}).get('name', feature_key)

def get_feature_description(feature_key):
    """Get description for a feature"""
    toggles = load_toggles()
    return toggles.get(feature_key, {}).get('description', '')

def get_all_toggles():
    """Get all feature toggles"""
    return load_toggles()

def reset_to_defaults():
    """Reset all toggles to defaults"""
    return save_toggles(DEFAULT_TOGGLES.copy())