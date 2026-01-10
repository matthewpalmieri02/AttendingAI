"""
Custom field configuration for AttendingAI
Allows users to specify which note fields receive feedback
"""

import json
from pathlib import Path
from aqt import mw

CONFIG_FILE = Path(__file__).parent / "field_configuration.json"

# Default field mapping - will be auto-populated for first-time users
DEFAULT_MAPPING = {
    "default": "Extra"  # Changed from AI_Feedback to Extra as fallback
}

def load_field_config():
    """Load field configuration from file"""
    config = DEFAULT_MAPPING.copy()
    
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, 'r') as f:
                saved = json.load(f)
                config.update(saved)
        except Exception as e:
            print(f"[FieldConfig] Error loading config: {e}")
    
    return config

def save_field_config(config):
    """Save field configuration to file"""
    try:
        with open(CONFIG_FILE, 'w') as f:
            json.dump(config, f, indent=2)
        return True
    except Exception as e:
        print(f"[FieldConfig] Error saving config: {e}")
        return False

def get_all_note_types():
    """Get all note type names and their fields"""
    note_types = {}
    
    try:
        if not mw or not mw.col or not getattr(mw.col, "models", None):
            return {}
        for model in mw.col.models.all():
            model_name = model['name']
            fields = [field['name'] for field in model['flds']]
            note_types[model_name] = fields
    except Exception as e:
        print(f"[FieldConfig] Error getting note types: {e}")
    
    return note_types

def get_feedback_field(note_type_name):
    """Get the configured feedback field for a note type"""
    config = load_field_config()
    
    # Check if note type has specific mapping
    if note_type_name in config:
        field = config[note_type_name]
        
        # Verify the field actually exists in this note type
        note_types = get_all_note_types()
        if note_type_name in note_types:
            available_fields = note_types[note_type_name]
            if field in available_fields:
                return field
            else:
                # Field doesn't exist, fall back to last field
                print(f"[FieldConfig] Configured field '{field}' not found in {note_type_name}, using last field")
                if available_fields:
                    return available_fields[-1]
    
    # Check if it's a list (multiple fields)
    if note_type_name in config and isinstance(config[note_type_name], list):
        return config[note_type_name]
    
    # Fall back to trying to find a good field automatically
    note_types = get_all_note_types()
    if note_type_name in note_types:
        available_fields = note_types[note_type_name]
        
        # Priority order for field names
        priority_names = [
            "AI_Feedback", "AI Feedback", "AIFeedback",
            "Feedback", "Assessment", "Clinical Assessment",
            "Notes", "Answer Notes", "Explanation",
            "Comments", "Comments/Notes", "Extra"
        ]
        
        for priority_field in priority_names:
            if priority_field in available_fields:
                return priority_field
        
        # If no priority field found, use last field
        if available_fields:
            return available_fields[-1]
    
    # Ultimate fallback
    return config.get("default", "Extra")

def set_feedback_field(note_type_name, field_name):
    """Set the feedback field for a note type (single field)"""
    config = load_field_config()
    config[note_type_name] = field_name
    return save_field_config(config)

def set_feedback_fields(note_type_name, field_names):
    """Set multiple feedback fields for a note type"""
    if isinstance(field_names, str):
        field_names = [field_names]
    
    config = load_field_config()
    config[note_type_name] = field_names
    return save_field_config(config)

def get_field_for_note(note):
    """Get the feedback field for a specific note"""
    try:
        note_type_name = note.note_type()['name']
        return get_feedback_field(note_type_name)
    except Exception as e:
        print(f"[FieldConfig] Error getting field for note: {e}")
        return "Extra"

def validate_field_exists(note_type_name, field_name):
    """Check if a field exists in a note type"""
    note_types = get_all_note_types()
    
    if note_type_name not in note_types:
        return False
    
    return field_name in note_types[note_type_name]

def get_available_fields(note_type_name):
    """Get all available fields for a note type"""
    note_types = get_all_note_types()
    return note_types.get(note_type_name, [])

def reset_to_defaults():
    """Reset field configuration to defaults"""
    return save_field_config(DEFAULT_MAPPING.copy())

def initialize_default_config():
    """Initialize default config on first run"""
    config = load_field_config()
    
    # Auto-discover fields for common note types
    note_types = get_all_note_types()
    
    for note_type_name, fields in note_types.items():
        # Skip if already configured
        if note_type_name in config and note_type_name != "default":
            # But verify the configured field still exists
            configured_field = config[note_type_name]
            if isinstance(configured_field, str) and configured_field not in fields:
                print(f"[FieldConfig] Field '{configured_field}' no longer exists in {note_type_name}, reconfiguring")
                # Continue to reconfigure
            else:
                continue
        
        # Try to find a suitable feedback field
        feedback_field = None
        
        # Priority order for field names
        priority_names = [
            "AI_Feedback", "AI Feedback", "AIFeedback",
            "Feedback", "Assessment", "Clinical Assessment",
            "Notes", "Answer Notes", "Explanation",
            "Comments", "Comments/Notes", "Extra"
        ]
        
        for priority_field in priority_names:
            if priority_field in fields:
                feedback_field = priority_field
                break
        
        # If no priority field found, use last field (typically "Extra" or similar)
        if not feedback_field and fields:
            feedback_field = fields[-1]
        
        # Set the field if found
        if feedback_field:
            config[note_type_name] = feedback_field
            print(f"[FieldConfig] Auto-configured {note_type_name} → {feedback_field}")
    
    save_field_config(config)
    return config
