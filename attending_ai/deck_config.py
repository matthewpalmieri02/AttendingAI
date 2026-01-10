"""
Deck-specific configuration for AttendingAI
Stores learning objectives and custom rubric context per deck
"""

from aqt import mw

ATTENDING_AI_CONFIG_KEY = "attending_ai"

def get_deck_config(deck_id):
    """Get AttendingAI config for a specific deck"""
    try:
        deck = mw.col.decks.get(deck_id)
        if not deck:
            return get_default_deck_config()
        
        # Get or create AttendingAI config in deck
        config = deck.get(ATTENDING_AI_CONFIG_KEY, {})
        
        # Ensure all required fields exist
        config.setdefault("learning_objectives", [])
        config.setdefault("rubric_context", "")
        
        return config
    except Exception as e:
        print(f"Error loading deck config: {e}")
        return get_default_deck_config()

def save_deck_config(deck_id, config):
    """Save AttendingAI config for a specific deck"""
    try:
        deck = mw.col.decks.get(deck_id)
        if not deck:
            return False
        
        deck[ATTENDING_AI_CONFIG_KEY] = config
        mw.col.decks.save(deck)
        return True
    except Exception as e:
        print(f"Error saving deck config: {e}")
        return False

def get_default_deck_config():
    """Get default (empty) config"""
    return {
        "learning_objectives": [],
        "rubric_context": ""
    }

def set_learning_objectives(deck_id, objectives):
    """Set learning objectives for a deck (list of strings)"""
    config = get_deck_config(deck_id)
    # Clean up: remove empty lines, strip whitespace
    config["learning_objectives"] = [obj.strip() for obj in objectives if obj.strip()]
    return save_deck_config(deck_id, config)

def set_rubric_context(deck_id, context):
    """Set custom rubric context for a deck"""
    config = get_deck_config(deck_id)
    config["rubric_context"] = context.strip()
    return save_deck_config(deck_id, config)

def get_learning_objectives(deck_id):
    """Get learning objectives for a deck"""
    config = get_deck_config(deck_id)
    return config.get("learning_objectives", [])

def get_rubric_context(deck_id):
    """Get custom rubric context for a deck"""
    config = get_deck_config(deck_id)
    return config.get("rubric_context", "")

def has_custom_config(deck_id):
    """Check if deck has custom LOs or rubric context"""
    config = get_deck_config(deck_id)
    los = config.get("learning_objectives", [])
    rubric = config.get("rubric_context", "")
    return bool(los or rubric)

def reset_deck_config(deck_id):
    """Reset deck config to defaults"""
    return save_deck_config(deck_id, get_default_deck_config())
