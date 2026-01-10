"""
Feature logging and status tracking for AttendingAI
Tracks which features are enabled or disabled at startup
"""

import sys
from pathlib import Path

class FeatureLogger:
    """Logs and tracks enabled/disabled features"""
    
    def __init__(self):
        self.features = {}
        self.errors = []
    
    def check_feature(self, name, check_func, description=""):
        """
        Check if a feature is available
        
        Args:
            name: Feature name (e.g., "multimodal_grading")
            check_func: Function that returns (is_available, message)
            description: Optional human-readable description
        """
        try:
            is_available, message = check_func()
            self.features[name] = {
                "available": is_available,
                "message": message,
                "description": description
            }
            return is_available
        except Exception as e:
            error_msg = f"Error checking {name}: {str(e)}"
            self.features[name] = {
                "available": False,
                "message": error_msg,
                "description": description
            }
            self.errors.append(error_msg)
            return False
    
    def log_startup(self):
        """Log all feature statuses at startup"""
        print("\n" + "="*70)
        print("AttendingAI - Feature Status Report")
        print("="*70)
        
        enabled_count = 0
        disabled_count = 0
        
        for feature_name, info in self.features.items():
            status_icon = "✓" if info["available"] else "✗"
            status_text = "ENABLED" if info["available"] else "DISABLED"
            
            print(f"\n[{status_icon}] {feature_name.upper()} - {status_text}")
            
            if info["description"]:
                print(f"    Description: {info['description']}")
            
            print(f"    {info['message']}")
            
            if info["available"]:
                enabled_count += 1
            else:
                disabled_count += 1
        
        print("\n" + "-"*70)
        print(f"Summary: {enabled_count} enabled, {disabled_count} disabled")
        
        if self.errors:
            print(f"\n⚠️  {len(self.errors)} error(s) encountered:")
            for error in self.errors:
                print(f"  - {error}")
        
        print("="*70 + "\n")
    
    def get_feature_status(self, name):
        """Get status of a specific feature"""
        return self.features.get(name, {})
    
    def is_enabled(self, name):
        """Check if a feature is enabled"""
        return self.features.get(name, {}).get("available", False)


def check_multimodal_support():
    """Check if multimodal grading is available"""
    try:
        from .multimodal_grader import check_multimodal_support
        return check_multimodal_support()
    except ImportError:
        return False, "multimodal_grader module not found"
    except Exception as e:
        return False, f"Error: {str(e)}"


def check_deck_settings_support():
    """Check if deck-specific settings are available"""
    try:
        from .deck_settings_hook import init_deck_settings
        return True, "Deck settings system available"
    except ImportError:
        return False, "deck_settings_hook module not found"
    except Exception as e:
        return False, f"Error: {str(e)}"


def check_advanced_features():
    """Check if advanced features (logging, tagging) are available"""
    try:
        from .advanced_features import init_database
        init_database()
        return True, "Advanced features initialized (logging, tagging, stats)"
    except ImportError:
        return False, "advanced_features module not available (optional)"
    except Exception as e:
        return False, f"Could not initialize advanced features: {str(e)}"


def check_config_system():
    """Check if configuration system is working"""
    try:
        from .config import load_config, save_config
        config = load_config()
        
        # Verify essential config keys
        required_keys = ["llm_url", "llm_model"]
        missing = [k for k in required_keys if k not in config]
        
        if missing:
            return False, f"Missing config keys: {', '.join(missing)}"
        
        return True, f"Config system OK (model: {config.get('llm_model', 'unknown')})"
    except Exception as e:
        return False, f"Config system error: {str(e)}"


def check_tone_system():
    """Check if tone/voice system is working"""
    try:
        from .tones import load_tone_preference, get_tone_names
        current_tone = load_tone_preference()
        tone_names = get_tone_names()
        
        if current_tone not in tone_names:
            return False, f"Invalid tone preference: {current_tone}"
        
        num_tones = len(tone_names)
        return True, f"Tone system OK ({num_tones} tones available, current: {tone_names.get(current_tone, 'unknown')})"
    except Exception as e:
        return False, f"Tone system error: {str(e)}"


def check_compatibility_layer():
    """Check if Anki compatibility layer is working"""
    try:
        from .compat import ANKI_VERSION, is_new_anki, is_very_new_anki
        
        version_str = ".".join(str(v) for v in ANKI_VERSION)
        is_new = is_new_anki()
        is_very_new = is_very_new_anki()
        
        version_info = f"Anki {version_str}"
        if is_very_new:
            version_info += " (Anki 24.x+)"
        elif is_new:
            version_info += " (Anki 23.10+)"
        else:
            version_info += " (Anki 2.1.x)"
        
        return True, f"Compatibility layer OK - {version_info}"
    except Exception as e:
        return False, f"Compatibility layer error: {str(e)}"


def check_grader_system():
    """Check if core grading system is working"""
    try:
        from .grader import grade_freeform, get_config, call_llm
        config = get_config()
        
        if not config.get("llm_url") or not config.get("llm_model"):
            return False, "LLM configuration incomplete"
        
        return True, f"Grading system OK (endpoint: {config['llm_url']})"
    except Exception as e:
        return False, f"Grader system error: {str(e)}"


# Main initialization function
def initialize_feature_logging():
    """Initialize and log all feature statuses"""
    logger = FeatureLogger()
    
    # Check all features
    logger.check_feature(
        "compatibility_layer",
        check_compatibility_layer,
        "Handles differences between Anki versions"
    )
    
    logger.check_feature(
        "grader_system",
        check_grader_system,
        "Core LLM grading functionality"
    )
    
    logger.check_feature(
        "config_system",
        check_config_system,
        "Configuration management and persistence"
    )
    
    logger.check_feature(
        "tone_system",
        check_tone_system,
        "Multiple feedback tone/voice options"
    )
    
    logger.check_feature(
        "deck_settings",
        check_deck_settings_support,
        "Per-deck learning objectives and rubric customization"
    )
    
    logger.check_feature(
        "multimodal_grading",
        check_multimodal_support,
        "Image and diagram interpretation (requires GPT-4 Vision or Claude 3)"
    )
    
    logger.check_feature(
        "advanced_features",
        check_advanced_features,
        "Assessment logging, weak-area tracking, and statistics (optional)"
    )
    
    # Log the report
    logger.log_startup()
    
    return logger