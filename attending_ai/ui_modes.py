"""
UI Mode Configuration System for AttendingAI
Manages three different UI modes: Traditional, Simplified, and Integrated
"""

import json
from pathlib import Path
from aqt.utils import tooltip

# Configuration file for UI mode preferences
UI_MODE_CONFIG_FILE = Path(__file__).parent / "ui_mode_config.json"

# Default configuration
DEFAULT_UI_MODE_CONFIG = {
    "ui_mode": "traditional",  # traditional, simplified, integrated
    "auto_flip_on_feedback": False,
    "tutor_mode_enabled": False
}

def load_ui_mode():
    """Load the current UI mode preference"""
    try:
        if UI_MODE_CONFIG_FILE.exists():
            with open(UI_MODE_CONFIG_FILE, 'r') as f:
                config = json.load(f)
                return config.get("ui_mode", "traditional")
        return "traditional"
    except Exception as e:
        print(f"[AttendingAI] Error loading UI mode config: {e}")
        return "traditional"

def save_ui_mode(mode):
    """Save the UI mode preference"""
    try:
        # Load existing config or use default
        config = DEFAULT_UI_MODE_CONFIG.copy()
        if UI_MODE_CONFIG_FILE.exists():
            with open(UI_MODE_CONFIG_FILE, 'r') as f:
                config.update(json.load(f))
        
        # Update UI mode
        config["ui_mode"] = mode
        
        # Save back to file
        with open(UI_MODE_CONFIG_FILE, 'w') as f:
            json.dump(config, f, indent=2)
        
        print(f"[AttendingAI] UI mode saved: {mode}")
        return True
    except Exception as e:
        print(f"[AttendingAI] Error saving UI mode config: {e}")
        return False

def load_auto_flip_setting():
    """Load the auto-flip setting"""
    try:
        if UI_MODE_CONFIG_FILE.exists():
            with open(UI_MODE_CONFIG_FILE, 'r') as f:
                config = json.load(f)
                return config.get("auto_flip_on_feedback", False)
        return False
    except Exception as e:
        print(f"[AttendingAI] Error loading auto-flip config: {e}")
        return False

def save_auto_flip_setting(enabled):
    """Save the auto-flip setting"""
    try:
        # Load existing config or use default
        config = DEFAULT_UI_MODE_CONFIG.copy()
        if UI_MODE_CONFIG_FILE.exists():
            with open(UI_MODE_CONFIG_FILE, 'r') as f:
                config.update(json.load(f))
        
        # Update auto-flip setting
        config["auto_flip_on_feedback"] = enabled
        
        # Save back to file
        with open(UI_MODE_CONFIG_FILE, 'w') as f:
            json.dump(config, f, indent=2)
        
        print(f"[AttendingAI] Auto-flip setting saved: {enabled}")
        return True
    except Exception as e:
        print(f"[AttendingAI] Error saving auto-flip config: {e}")
        return False

def get_ui_mode_descriptions():
    """Get descriptions of all available UI modes"""
    return {
        "traditional": {
            "name": "Traditional",
            "description": "Classic popup dialog with input and output visible simultaneously",
            "details": "The original AttendingAI interface. Shows text input box and AI feedback in the same dialog. Good for comparing your answer with feedback side-by-side.",
            "example": "Input box at top, buttons in middle, feedback display at bottom - all visible at once."
        },
        "simplified": {
            "name": "Simplified", 
            "description": "Single-screen flow: Input → Hide → Processing → Output only",
            "details": "Streamlined interface that focuses on one thing at a time. Input box disappears after assessment, showing only AI feedback. Cleaner, less cluttered experience.",
            "example": "Type answer → Click Assess → Input hides → See feedback only → Click 'New Assessment' to start over."
        },
        "integrated": {
            "name": "Integrated",
            "description": "Embedded pane directly in Anki's reviewer interface",
            "details": "Attempts to integrate AttendingAI directly into Anki's native interface. May show as a side panel or bottom pane. Keeps you in the review flow.",
            "example": "Assessment panel appears below the card. Answer input and feedback display within Anki's interface. May auto-flip card to show answer."
        }
    }

def get_ui_mode_names():
    """Get a simple mapping of mode keys to display names"""
    descriptions = get_ui_mode_descriptions()
    return {key: desc["name"] for key, desc in descriptions.items()}

def validate_ui_mode(mode):
    """Validate that a UI mode is supported"""
    valid_modes = ["traditional", "simplified", "integrated"]
    return mode in valid_modes

def load_tutor_mode_setting():
    """Load the tutor mode setting"""
    try:
        if UI_MODE_CONFIG_FILE.exists():
            with open(UI_MODE_CONFIG_FILE, 'r') as f:
                config = json.load(f)
                return config.get("tutor_mode_enabled", False)
        return False
    except Exception as e:
        print(f"[AttendingAI] Error loading tutor mode config: {e}")
        return False

def save_tutor_mode_setting(enabled):
    """Save the tutor mode setting"""
    try:
        # Load existing config or use default
        config = DEFAULT_UI_MODE_CONFIG.copy()
        if UI_MODE_CONFIG_FILE.exists():
            with open(UI_MODE_CONFIG_FILE, 'r') as f:
                config.update(json.load(f))
        
        # Update tutor mode setting
        config["tutor_mode_enabled"] = enabled
        
        # Save back to file
        with open(UI_MODE_CONFIG_FILE, 'w') as f:
            json.dump(config, f, indent=2)
        
        print(f"[AttendingAI] Tutor mode setting saved: {enabled}")
        return True
    except Exception as e:
        print(f"[AttendingAI] Error saving tutor mode config: {e}")
        return False

def reset_ui_mode_config():
    """Reset UI mode configuration to defaults"""
    try:
        with open(UI_MODE_CONFIG_FILE, 'w') as f:
            json.dump(DEFAULT_UI_MODE_CONFIG, f, indent=2)
        print("[AttendingAI] UI mode config reset to defaults")
        return True
    except Exception as e:
        print(f"[AttendingAI] Error resetting UI mode config: {e}")
        return False
