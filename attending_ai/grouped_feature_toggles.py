"""
Reorganized Grouped Feature Toggles for AttendingAI
PRODUCTION VERSION - Clean, minimal logging
"""

import json
import copy
from pathlib import Path

TOGGLES_FILE = Path(__file__).parent / "feature_toggles.json"

# Simplified feature groups
FEATURE_GROUPS = {
    "grading_features": {
        "name": "Grading Features",
        "description": "Core features that enhance answer assessment",
        "features": {
            "learning_objectives": {
                "name": "Learning Objectives",
                "description": "Match and display relevant learning objectives for each card",
                "enabled": True,
                "dependencies": []
            },
            "custom_rubrics": {
                "name": "Custom Rubrics",
                "description": "Use deck-specific grading rubrics and priorities",
                "enabled": True,
                "dependencies": []
            },
            "lo_confidence": {
                "name": "LO Confidence Scoring",
                "description": "Show confidence scores for learning objective alignment",
                "enabled": True,
                "dependencies": ["learning_objectives"]
            },
            "tutor_mode": {
                "name": "Tutor Mode",
                "description": "Enable post-assessment conversations with AI tutor for grade explanations and concept clarification",
                "enabled": True,
                "dependencies": []
            },
            "tutor_auto_revision": {
                "name": "Tutor Auto Grade Revisions",
                "description": "Automatically apply tutor-detected grade revisions with guardrails (upward, small delta, strong justification)",
                "enabled": False,
                "dependencies": ["tutor_mode"]
            }
        }
    },
    
    "tracking_analytics": {
        "name": "Tracking Analytics",
        "description": "Track your progress and identify weak areas",
        "features": {
            "analytics": {
                "name": "Assessment Analytics",
                "description": "Track assessments, scores, and performance trends over time",
                "enabled": True,
                "dependencies": []
            },
            "feedback_history": {
                "name": "Assessment History",
                "description": "View past assessments for any card",
                "enabled": True,
                "dependencies": ["analytics"]
            },
            "auto_tagging": {
                "name": "Auto-Tagging",
                "description": "Automatically tag cards based on performance (ai_excellent, ai_good, ai_review, ai_weak)",
                "enabled": True,
                "dependencies": []
            }
        }
    },
    
    "ui_enhancements": {
        "name": "UI Enhancements",
        "description": "Interface improvements and customization options",
        "features": {
            "tone_selection": {
                "name": "Feedback Tones",
                "description": "Choose different feedback styles (Board Exam, Clinical Attending, Supportive, Scorn Mode)",
                "enabled": True,
                "dependencies": []
            }
        }
    },

    "image_multimodal": {
        "name": "Image / Multimodal",
        "description": "Image interpretation and vision-capable LLM support",
        "features": {
            "enable_image_understanding": {
                "name": "Enable Image Understanding",
                "description": "Master toggle for all image processing features (OCR, Vision LLMs, captions). Turn this off to disable all image analysis.",
                "enabled": True,
                "dependencies": []
            },
            "use_vision_llm": {
                "name": "Vision LLM Mode",
                "description": "Send images to vision-capable LLMs (GPT-4o, Claude 3.5, Gemini 1.5, Llava). Best for: complex image interpretation, diagrams, charts. Can be combined with OCR below.",
                "enabled": False,
                "dependencies": ["enable_image_understanding"]
            },
            "use_image_ocr": {
                "name": "OCR Mode (Tesseract)",
                "description": "Extract text from images using Tesseract OCR. Best for: labeled diagrams, masked-label cards, text-heavy images. Can be combined with Vision LLM above.",
                "enabled": True,
                "dependencies": ["enable_image_understanding"]
            }
        }
    }
}

def load_grouped_toggles():
    """Load feature toggles organized by group - with complete overwrite logic"""
    # Start with defaults
    groups = copy.deepcopy(FEATURE_GROUPS)
    
    if TOGGLES_FILE.exists():
        try:
            with open(TOGGLES_FILE, 'r') as f:
                saved = json.load(f)
            
            # Apply saved state to ALL features that exist in defaults
            # This ensures every save is a complete overwrite
            for group_id, group_data in groups.items():
                for feature_id, feature_data in group_data['features'].items():
                    if feature_id in saved:
                        # Use saved value
                        feature_data['enabled'] = saved[feature_id].get('enabled', feature_data['enabled'])
                    # If NOT in saved file, keep the default from FEATURE_GROUPS
                    # This handles new features added in updates
        except Exception as e:
            print(f"[AttendingAI] Error loading feature toggles: {e}")
            # On error, return defaults
            return groups
    
    return groups

def save_grouped_toggles(groups):
    """Save feature toggles to file - complete overwrite"""
    try:
        # Flatten to simple dict with EVERY feature's state
        to_save = {}
        for group_id, group_data in groups.items():
            for feature_id, feature_data in group_data['features'].items():
                to_save[feature_id] = {"enabled": feature_data['enabled']}
        
        # Write with atomic replace pattern for safety
        temp_file = TOGGLES_FILE.with_suffix('.json.tmp')
        
        # Write to temp file first
        with open(temp_file, 'w') as f:
            json.dump(to_save, f, indent=2)
        
        # Atomic replace
        temp_file.replace(TOGGLES_FILE)
        
        return True
    except Exception as e:
        print(f"[AttendingAI] Error saving feature toggles: {e}")
        # Clean up temp file if it exists
        try:
            temp_file = TOGGLES_FILE.with_suffix('.json.tmp')
            if temp_file.exists():
                temp_file.unlink()
        except:
            pass
        return False

def is_enabled(feature_id):
    """Check if a feature is enabled"""
    groups = load_grouped_toggles()
    
    for group_id, group_data in groups.items():
        if feature_id in group_data['features']:
            feature = group_data['features'][feature_id]
            
            # Check if feature is enabled
            if not feature['enabled']:
                return False
            
            # Check dependencies
            dependencies = feature.get('dependencies', [])
            for dep in dependencies:
                if not is_enabled(dep):
                    return False
            
            return True
    
    return False

def set_enabled(feature_id, enabled):
    """Enable or disable a feature"""
    groups = load_grouped_toggles()
    
    for group_id, group_data in groups.items():
        if feature_id in group_data['features']:
            groups[group_id]['features'][feature_id]['enabled'] = enabled
            return save_grouped_toggles(groups)
    
    return False

def get_feature_dependencies(feature_id):
    """Get list of features that depend on this feature"""
    groups = load_grouped_toggles()
    dependents = []
    
    for group_id, group_data in groups.items():
        for fid, feature_data in group_data['features'].items():
            if feature_id in feature_data.get('dependencies', []):
                dependents.append(fid)
    
    return dependents

def can_disable_feature(feature_id):
    """Check if a feature can be disabled (no enabled features depend on it)"""
    groups = load_grouped_toggles()
    dependents = get_feature_dependencies(feature_id)
    
    for dep in dependents:
        if is_enabled(dep):
            return False, f"Required by: {dep}"
    
    return True, ""

def enable_with_dependencies(feature_id):
    """Enable a feature and all its dependencies"""
    groups = load_grouped_toggles()
    
    # Find the feature
    target_feature = None
    for group_id, group_data in groups.items():
        if feature_id in group_data['features']:
            target_feature = group_data['features'][feature_id]
            break
    
    if not target_feature:
        return False
    
    # Enable all dependencies first
    dependencies = target_feature.get('dependencies', [])
    for dep in dependencies:
        enable_with_dependencies(dep)
    
    # Enable this feature
    set_enabled(feature_id, True)
    return True

# Backward compatibility functions
def get_all_toggles():
    """Get all toggles in flat format (for backward compatibility)"""
    groups = load_grouped_toggles()
    flat = {}
    
    for group_id, group_data in groups.items():
        for feature_id, feature_data in group_data['features'].items():
            flat[feature_id] = feature_data.copy()
    
    return flat

def get_feature_name(feature_id):
    """Get display name for a feature"""
    groups = load_grouped_toggles()
    for group_id, group_data in groups.items():
        if feature_id in group_data['features']:
            return group_data['features'][feature_id]['name']
    return feature_id

def get_feature_description(feature_id):
    """Get description for a feature"""
    groups = load_grouped_toggles()
    for group_id, group_data in groups.items():
        if feature_id in group_data['features']:
            return group_data['features'][feature_id]['description']
    return ''

def reset_to_defaults():
    """Reset all toggles to defaults"""
    groups = copy.deepcopy(FEATURE_GROUPS)
    return save_grouped_toggles(groups)

# ============================================================================
# DEPENDENCY CHECKING FOR CONDITIONAL VISIBILITY (Task 5)
# ============================================================================

def check_multimodal_dependencies():
    """
    Check if multimodal dependencies are installed

    Returns:
        dict: {
            'tesseract': bool,  # Tesseract OCR available
            'pil': bool,        # PIL/Pillow available
            'pytesseract': bool # pytesseract wrapper available
        }
    """
    deps = {
        'tesseract': False,
        'pil': False,
        'pytesseract': False
    }

    # Check PIL/Pillow
    try:
        from PIL import Image
        deps['pil'] = True
    except ImportError:
        pass

    # Check pytesseract
    try:
        import pytesseract
        deps['pytesseract'] = True
    except ImportError:
        pass

    # Check Tesseract binary
    # M4 FIX: Check user-configured path first, then fall back to system PATH
    if deps['pytesseract']:
        try:
            import pytesseract
            from pathlib import Path

            # First, check if user has configured a custom Tesseract path
            try:
                from .config import load_config
                cfg = load_config()
                tesseract_path = cfg.get("tesseract_path", "")

                if tesseract_path and Path(tesseract_path).exists():
                    # Use the configured path
                    pytesseract.pytesseract.tesseract_cmd = tesseract_path
                    deps['tesseract'] = True
                    print(f"[Multimodal] Using configured Tesseract path: {tesseract_path}")
                else:
                    # Fall back to checking default/system PATH
                    pytesseract.get_tesseract_version()
                    deps['tesseract'] = True
            except ImportError:
                # config module not available, try default path
                pytesseract.get_tesseract_version()
                deps['tesseract'] = True

        except Exception:
            # Tesseract binary not found or not in PATH
            deps['tesseract'] = False

    return deps

def get_feature_availability(feature_id):
    """
    Check if a feature is available based on dependencies

    Returns:
        tuple: (available: bool, reason: str)
    """
    # Check multimodal features
    if feature_id in ['use_image_ocr']:
        deps = check_multimodal_dependencies()
        if not deps['tesseract']:
            return False, "Tesseract OCR not installed. See INSTALLATION.md for setup instructions."
        if not deps['pil']:
            return False, "PIL/Pillow not installed. Run: pip install Pillow"
        if not deps['pytesseract']:
            return False, "pytesseract not installed. Run: pip install pytesseract"

    elif feature_id in ['use_vision_llm', 'enable_image_understanding']:
        deps = check_multimodal_dependencies()
        # Vision LLM only requires PIL (images can be sent without OCR)
        if not deps['pil']:
            return False, "PIL/Pillow not installed. Run: pip install Pillow"

    return True, ""

def get_multimodal_setup_status():
    """
    Get comprehensive multimodal setup status for display

    Returns:
        dict: {
            'ready': bool,
            'pil_installed': bool,
            'tesseract_installed': bool,
            'pytesseract_installed': bool,
            'missing_components': list[str],
            'setup_instructions': str
        }
    """
    deps = check_multimodal_dependencies()
    missing = []

    if not deps['pil']:
        missing.append("PIL/Pillow (pip install Pillow)")
    if not deps['pytesseract']:
        missing.append("pytesseract (pip install pytesseract)")
    if not deps['tesseract']:
        missing.append("Tesseract OCR binary (see INSTALLATION.md)")

    ready = len(missing) == 0

    instructions = ""
    if not ready:
        instructions = (
            "Some multimodal components are missing:\n\n"
            + "\n".join(f"  • {comp}" for comp in missing)
            + "\n\nSee docs/INSTALLATION.md and docs/multimodal_support_setup.md for setup instructions."
        )

    return {
        'ready': ready,
        'pil_installed': deps['pil'],
        'tesseract_installed': deps['tesseract'],
        'pytesseract_installed': deps['pytesseract'],
        'missing_components': missing,
        'setup_instructions': instructions
    }


def migrate_multimodal_settings_from_config():
    """
    M3: One-time migration of multimodal settings from config.json to feature_toggles.json
    This ensures users upgrading from pre-M3 versions don't lose their settings.

    Called once when Settings Hub opens.
    """
    from .config import load_config

    config = load_config()
    toggles = load_grouped_toggles()

    # Check if migration needed (config.json has settings, feature_toggles.json doesn't)
    needs_migration = False
    for key in ["enable_image_understanding", "use_vision_llm", "use_image_ocr"]:
        if key in config and key not in toggles:
            needs_migration = True
            break

    if not needs_migration:
        return  # Already migrated or fresh install

    # Perform migration
    migrated_keys = []
    for key in ["enable_image_understanding", "use_vision_llm", "use_image_ocr"]:
        if key in config:
            # Copy to feature_toggles.json
            toggles[key] = {"enabled": bool(config[key])}
            migrated_keys.append(key)

    # Save updated toggles
    save_grouped_toggles(toggles)

    print(f"[Config] M3: Migrated {len(migrated_keys)} multimodal settings to Features Tab: {migrated_keys}", flush=True)
    print("[Config] M3: Please verify your settings in Features Tab → Image/Multimodal section", flush=True)
