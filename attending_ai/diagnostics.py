"""
Diagnostics and troubleshooting utilities for AttendingAI
Enhanced version with comprehensive feature coverage

Updated: Covers all core and advanced features
"""

import os
import json
from pathlib import Path
from aqt import mw
from aqt.utils import showInfo, tooltip
from aqt.qt import QDialog, QVBoxLayout, QLabel, QTextEdit, QPushButton, QHBoxLayout


# ============================================================================
# CORE SYSTEM TESTS
# ============================================================================

def test_llm_connection():
    """
    Test LLM connectivity and basic functionality
    
    Returns:
        (success: bool, details: str)
    """
    try:
        from .config import load_config
        from .grader import call_llm
        
        config = load_config()
        
        # Verify config
        if not config.get("llm_url") or not config.get("llm_model"):
            return False, "Configuration incomplete: missing LLM_URL or LLM_MODEL"
        
        # Test message
        test_messages = [
            {"role": "system", "content": "You are a test assistant. Respond with exactly: TEST_SUCCESS"},
            {"role": "user", "content": "Respond with exactly: TEST_SUCCESS"}
        ]
        
        # Make request
        response = call_llm(test_messages)
        
        # Check response
        if "TEST_SUCCESS" in response or "success" in response.lower():
            return True, f"✓ Connection successful\nModel: {config['llm_model']}\nEndpoint: {config['llm_url']}\nResponse: {response[:100]}"
        else:
            return True, f"✓ Connection OK (unexpected response)\nModel: {config['llm_model']}\nResponse: {response[:100]}"
            
    except Exception as e:
        error_details = str(e)
        
        if "timeout" in error_details.lower():
            return False, f"✗ Timeout: LLM server not responding. Check if your LLM service is running."
        elif "connection" in error_details.lower():
            return False, f"✗ Connection refused: Cannot reach {config.get('llm_url', 'unknown')}. Is your LLM server running?"
        elif "401" in error_details or "403" in error_details:
            return False, f"✗ Authentication failed: Invalid API key or insufficient permissions"
        else:
            return False, f"✗ Error: {error_details}"


def test_image_support():
    """
    Test multimodal image support
    
    Returns:
        (success: bool, details: str)
    """
    try:
        from .multimodal_grader import check_multimodal_support
        supported, message = check_multimodal_support()
        
        if supported:
            return True, f"✓ Image support available: {message}"
        else:
            return False, f"✗ Image support not available: {message}"
            
    except ImportError:
        return False, "✗ Multimodal grader module not found"
    except Exception as e:
        return False, f"✗ Error checking image support: {str(e)}"


def test_deck_settings():
    """
    Test deck settings system
    
    Returns:
        (success: bool, details: str)
    """
    try:
        from .deck_config import get_deck_config, get_default_deck_config
        
        # Get current deck (fallback to Default)
        try:
            deck_id = mw.col.decks.current()['id']
        except:
            deck_id = mw.col.decks.id("Default")
        
        config = get_deck_config(deck_id)
        
        if config:
            has_los = len(config.get("learning_objectives", [])) > 0
            has_rubric = len(config.get("rubric_context", "")) > 0
            
            return True, f"✓ Deck settings OK\nLearning objectives configured: {has_los}\nCustom rubric: {has_rubric}\nAccess via: Tools → AttendingAI Settings → Deck Settings"
        else:
            return False, "✗ Could not load deck config"
            
    except ImportError:
        return False, "✗ Deck settings module not available"
    except Exception as e:
        return False, f"✗ Deck settings error: {str(e)}"


def test_tone_system():
    """
    Test tone/voice system
    
    Returns:
        (success: bool, details: str)
    """
    try:
        from .tones import load_tone_preference, get_tone_names
        
        current_tone = load_tone_preference()
        tone_names = get_tone_names()
        
        tone_list = ", ".join(tone_names.values())
        return True, f"✓ Tone system OK\nCurrent tone: {tone_names.get(current_tone, 'unknown')}\nAvailable: {tone_list}"
        
    except Exception as e:
        return False, f"✗ Tone system error: {str(e)}"


# ============================================================================
# ADVANCED FEATURE TESTS
# ============================================================================

def test_auto_tagging():
    """
    Test auto-tagging system
    
    Returns:
        (success: bool, details: str)
    """
    try:
        from .auto_tagging import get_tag_stats, tag_card_by_score
        
        stats = get_tag_stats()
        total_tagged = sum(stats.values())
        
        if total_tagged > 0:
            tag_breakdown = ", ".join([f"{tag}: {count}" for tag, count in stats.items()])
            return True, f"✓ Auto-tagging OK\n{total_tagged} cards tagged\n{tag_breakdown}"
        else:
            return True, f"✓ Auto-tagging system functional\nNo cards tagged yet\nTags will be applied after assessments"
            
    except ImportError:
        return False, "✗ Auto-tagging module not found"
    except Exception as e:
        return False, f"✗ Auto-tagging error: {str(e)}"



def test_analytics_database():
    """
    Test analytics database and logging system
    
    Returns:
        (success: bool, details: str)
    """
    try:
        from .analytics import get_recent_assessments, get_statistics, DB_PATH
        
        # Check database exists
        db_exists = DB_PATH.exists()
        
        # Try to query recent assessments
        recent = get_recent_assessments(limit=5)
        
        # Get basic stats
        stats = get_statistics(days=30)
        total = stats.get('total_assessments', 0)
        avg_score = stats.get('average_score', 0)
        
        return True, f"✓ Analytics system OK\nDatabase exists: {db_exists}\nTotal assessments (30d): {total}\nAverage score: {avg_score:.2f}/5\nRecent assessments retrieved: {len(recent)}"
        
    except ImportError:
        return False, "✗ Analytics module not found"
    except Exception as e:
        return False, f"✗ Analytics error: {str(e)}"


def test_field_configuration():
    """
    Test custom field mapping system
    
    Returns:
        (success: bool, details: str)
    """
    try:
        from .config import load_config
        
        config = load_config()
        feedback_field = config.get("feedback_field", "Back")
        
        return True, f"✓ Field configuration OK\nFeedback target field: '{feedback_field}'\nConfigure via: Tools → AttendingAI Settings → Field Mapping"
        
    except Exception as e:
        return False, f"✗ Field configuration error: {str(e)}"


def test_feature_toggles():
    """
    Test feature toggle system
    
    Returns:
        (success: bool, details: str)
    """
    try:
        # Try grouped toggles first (new system)
        try:
            from .grouped_feature_toggles import load_grouped_toggles
            groups = load_grouped_toggles()
            
            # Count enabled features across all groups
            enabled_count = 0
            total_count = 0
            for group_id, group_data in groups.items():
                for feature_id, feature_data in group_data['features'].items():
                    total_count += 1
                    if feature_data.get('enabled', False):
                        enabled_count += 1
            
            return True, f"✓ Feature toggles OK (grouped system)\n{enabled_count}/{total_count} features enabled\nConfigure via: Tools → AttendingAI Settings → Features"
        
        except ImportError:
            # Fall back to legacy toggle system
            from .feature_toggles import load_toggles
            toggles = load_toggles()
            enabled = sum(1 for t in toggles.values() if t.get('enabled', False))
            total = len(toggles)
            
            return True, f"✓ Feature toggles OK (legacy system)\n{enabled}/{total} features enabled\nConsider migrating to grouped system"
    
    except Exception as e:
        return False, f"✗ Feature toggles error: {str(e)}"


def test_keyboard_shortcuts():
    """
    Test keyboard shortcut system
    
    Returns:
        (success: bool, details: str)
    """
    try:
        from .keyboard_shortcuts import load_shortcuts
        
        shortcuts = load_shortcuts()
        
        if shortcuts:
            shortcut_list = "\n".join([f"  {action}: {key}" for action, key in shortcuts.items()])
            return True, f"✓ Keyboard shortcuts OK\n{len(shortcuts)} shortcuts configured:\n{shortcut_list}\nConfigure via: Tools → AttendingAI Settings"
        else:
            return True, f"✓ Keyboard shortcuts system functional\nUsing default shortcuts\nConfigure via: Tools → AttendingAI Settings"
            
    except ImportError:
        return False, "✗ Keyboard shortcuts module not found"
    except Exception as e:
        return False, f"✗ Keyboard shortcuts error: {str(e)}"


def test_learning_objectives():
    """
    Test learning objectives matching system
    
    Returns:
        (success: bool, details: str)
    """
    try:
        from .deck_config import get_deck_config
        
        # Get current deck
        try:
            deck_id = mw.col.decks.current()['id']
        except:
            deck_id = mw.col.decks.id("Default")
        
        config = get_deck_config(deck_id)
        los = config.get("learning_objectives", [])
        
        if los:
            return True, f"✓ Learning objectives OK\n{len(los)} objectives configured for current deck\nLO matching will occur during assessments"
        else:
            return True, f"✓ Learning objectives system functional\nNo objectives configured for current deck\nAdd via: Tools → AttendingAI Settings → Deck Settings"
            
    except Exception as e:
        return False, f"✗ Learning objectives error: {str(e)}"


def test_weak_concept_review():
    """
    Test weak concept review deck creation
    
    Returns:
        (success: bool, details: str)
    """
    try:
        from .weak_concept_deck import create_weak_concept_deck
        
        # Just check that the module and function exist
        return True, f"✓ Weak concept review OK\nFiltered deck creation available\nCreate via: Tools → Assessment Modes → Create Weak Concept Review Deck\nRequires: Auto-tagging enabled and cards assessed"
        
    except ImportError:
        return False, "✗ Weak concept deck module not found"
    except Exception as e:
        return False, f"✗ Weak concept review error: {str(e)}"


def test_progress_messages():
    """
    Test progress message system
    
    Returns:
        (success: bool, details: str)
    """
    try:
        from .progress_messages import get_random_message
        
        # Try to get a random message
        message = get_random_message()
        
        if message:
            return True, f"✓ Progress messages OK\nSample message: '{message[:50]}...'\nMessages display during LLM calls"
        else:
            return False, "✗ Progress messages returning empty strings"
            
    except ImportError:
        return False, "✗ Progress messages module not found"
    except Exception as e:
        return False, f"✗ Progress messages error: {str(e)}"


# ============================================================================
# SYSTEM INFORMATION
# ============================================================================

def get_system_info():
    """
    Get system and Anki information
    
    Returns:
        dict with system info
    """
    try:
        from .compat import ANKI_VERSION, is_new_anki, is_very_new_anki
        from .config import load_config
        
        config = load_config()
        
        return {
            "anki_version": ".".join(str(v) for v in ANKI_VERSION),
            "is_new_anki": is_new_anki(),
            "is_very_new_anki": is_very_new_anki(),
            "profile": mw.pm.profileName() if mw.pm else "Unknown",
            "media_folder": str(mw.col.media.dir()) if mw.col else "Unknown",
            "llm_model": config.get("llm_model", "Not configured"),
            "llm_url": config.get("llm_url", "Not configured"),
            "has_api_key": bool(config.get("api_key")),
            "feedback_field": config.get("feedback_field", "Back"),
        }
    except Exception as e:
        return {"error": str(e)}


# ============================================================================
# REPORT GENERATION
# ============================================================================

def format_diagnostics_report():
    """
    Generate a comprehensive diagnostics report
    
    Returns:
        Formatted string with all diagnostics
    """
    report = []
    report.append("="*70)
    report.append("AttendingAI - Comprehensive Diagnostics Report")
    report.append("="*70)
    
    # System info
    report.append("\n[SYSTEM INFORMATION]")
    info = get_system_info()
    for key, value in info.items():
        if key != "error":
            report.append(f"  {key}: {value}")
    
    # Core Features
    report.append("\n" + "="*70)
    report.append("[CORE FEATURES]")
    report.append("="*70)
    
    tests = [
        ("LLM Connection", test_llm_connection),
        ("Image Support", test_image_support),
        ("Deck Settings", test_deck_settings),
        ("Tone System", test_tone_system),
    ]
    
    for test_name, test_func in tests:
        report.append(f"\n[{test_name.upper()}]")
        success, details = test_func()
        report.append(f"  {details}")
    
    # Advanced Features
    report.append("\n" + "="*70)
    report.append("[ADVANCED FEATURES]")
    report.append("="*70)
    
    advanced_tests = [
        ("Auto-Tagging", test_auto_tagging),
        ("Analytics Database", test_analytics_database),
        ("Field Configuration", test_field_configuration),
        ("Feature Toggles", test_feature_toggles),
        ("Keyboard Shortcuts", test_keyboard_shortcuts),
        ("Learning Objectives", test_learning_objectives),
        ("Weak Concept Review", test_weak_concept_review),
        ("Progress Messages", test_progress_messages),
        ("UI Mode System", test_ui_mode_system),
        ("UI Implementations", test_ui_implementations),
        ("Grading Improvements", test_grading_improvements),
        ("Tutor Mode", test_tutor_mode),
    ]
    
    for test_name, test_func in advanced_tests:
        report.append(f"\n[{test_name.upper()}]")
        success, details = test_func()
        report.append(f"  {details}")
    
    # Environment variables
    report.append("\n" + "="*70)
    report.append("[ENVIRONMENT VARIABLES]")
    report.append("="*70)
    env_vars = {
        "LLM_URL": os.environ.get("LLM_URL"),
        "LLM_MODEL": os.environ.get("LLM_MODEL"),
        "LLM_API_KEY": "SET" if os.environ.get("LLM_API_KEY") else "NOT SET"
    }
    for key, value in env_vars.items():
        report.append(f"  {key}: {value if value else '(not set)'}")
    
    # Config file
    report.append("\n[CONFIG FILE]")
    try:
        from .config import CONFIG_FILE
        if CONFIG_FILE.exists():
            report.append(f"  Location: {CONFIG_FILE}")
            report.append(f"  Exists: Yes")
            
            # Try to read config
            try:
                with open(CONFIG_FILE, 'r') as f:
                    config_data = json.load(f)
                report.append(f"  Valid JSON: Yes")
                report.append(f"  Keys configured: {len(config_data)}")
            except:
                report.append(f"  Valid JSON: No (corrupted)")
        else:
            report.append(f"  Location: {CONFIG_FILE}")
            report.append(f"  Exists: No (will use defaults)")
    except Exception as e:
        report.append(f"  Error: {str(e)}")
    
    report.append("\n" + "="*70)
    report.append("End of Diagnostics Report")
    report.append("="*70)
    
    return "\n".join(report)


# ============================================================================
# UI COMPONENTS
# ============================================================================

def show_diagnostics_dialog():
    """Show diagnostics report in a dialog"""
    report = format_diagnostics_report()
    
    dlg = QDialog(mw)
    dlg.setWindowTitle("AttendingAI - Diagnostics Report")
    dlg.setMinimumWidth(750)
    dlg.setMinimumHeight(700)
    
    layout = QVBoxLayout(dlg)
    
    # Title
    title = QLabel("Comprehensive Diagnostics Report")
    title.setStyleSheet("font-weight: bold; font-size: 12pt; color: white;")
    layout.addWidget(title)
    
    # Subtitle
    subtitle = QLabel("Tests all core and advanced AttendingAI features")
    subtitle.setStyleSheet("color: #aaa; font-size: 9pt;")
    layout.addWidget(subtitle)
    
    # Report text
    text_display = QTextEdit()
    text_display.setPlainText(report)
    text_display.setReadOnly(True)
    text_display.setStyleSheet("""
        QTextEdit {
            font-family: 'Courier New', Courier, monospace;
            font-size: 9pt;
            background-color: #2b2b2b;
            color: #e0e0e0;
            border: 1px solid #555;
            padding: 10px;
        }
    """)
    layout.addWidget(text_display)
    
    # Buttons
    btn_layout = QHBoxLayout()
    
    copy_btn = QPushButton("📋 Copy to Clipboard")
    copy_btn.setStyleSheet("""
        QPushButton {
            background-color: #3498db;
            color: white;
            border: none;
            padding: 8px 16px;
            border-radius: 4px;
            font-weight: bold;
        }
        QPushButton:hover {
            background-color: #2980b9;
        }
    """)
    
    close_btn = QPushButton("Close")
    close_btn.setStyleSheet("""
        QPushButton {
            background-color: #555;
            color: white;
            border: none;
            padding: 8px 16px;
            border-radius: 4px;
        }
        QPushButton:hover {
            background-color: #666;
        }
    """)
    
    def copy_report():
        from aqt.qt import QApplication
        clipboard = QApplication.clipboard()
        clipboard.setText(report)
        tooltip("📋 Diagnostics report copied to clipboard!")
    
    copy_btn.clicked.connect(copy_report)
    close_btn.clicked.connect(dlg.close)
    
    btn_layout.addStretch()
    btn_layout.addWidget(copy_btn)
    btn_layout.addWidget(close_btn)
    layout.addLayout(btn_layout)
    
    dlg.exec()


def test_ui_mode_system():
    """
    Test UI mode configuration system
    
    Returns:
        (success: bool, details: str)
    """
    try:
        from .ui_modes import (load_ui_mode, save_ui_mode, load_auto_flip_setting, 
                              save_auto_flip_setting, get_ui_mode_descriptions, 
                              validate_ui_mode)
        
        # Test loading current mode
        current_mode = load_ui_mode()
        if not validate_ui_mode(current_mode):
            return False, f"✗ Invalid UI mode loaded: {current_mode}"
        
        # Test mode descriptions
        descriptions = get_ui_mode_descriptions()
        if len(descriptions) != 3:
            return False, f"✗ Expected 3 UI modes, got {len(descriptions)}"
        
        # Test auto-flip setting
        auto_flip = load_auto_flip_setting()
        if not isinstance(auto_flip, bool):
            return False, f"✗ Auto-flip setting should be boolean, got {type(auto_flip)}"
        
        # Test saving (temporary)
        original_mode = current_mode
        test_mode = "simplified" if current_mode != "simplified" else "traditional"
        
        if save_ui_mode(test_mode):
            # Verify it was saved
            if load_ui_mode() == test_mode:
                # Restore original
                save_ui_mode(original_mode)
                return True, f"✓ UI mode system OK\nCurrent mode: {current_mode}\nAuto-flip: {auto_flip}\nAll modes: {', '.join(descriptions.keys())}"
            else:
                return False, "✗ UI mode save/load cycle failed"
        else:
            return False, "✗ Could not save UI mode"
            
    except ImportError:
        return False, "✗ UI mode system module not found"
    except Exception as e:
        return False, f"✗ UI mode system error: {str(e)}"


def test_ui_implementations():
    """
    Test UI implementation modules
    
    Returns:
        (success: bool, details: str)
    """
    try:
        # Test simplified UI
        try:
            from .ui_simplified import show_assess_dialog_simplified
            simplified_ok = True
        except ImportError:
            simplified_ok = False
        
        # Test integrated UI
        try:
            from .ui_integrated import show_assess_dialog_integrated
            integrated_ok = True
        except ImportError:
            integrated_ok = False
        
        # Test traditional UI (should always exist)
        try:
            from .ui import show_assess_dialog_traditional
            traditional_ok = True
        except ImportError:
            traditional_ok = False
        
        if not traditional_ok:
            return False, "✗ Traditional UI implementation missing"
        
        status_parts = []
        if traditional_ok:
            status_parts.append("Traditional: ✓")
        if simplified_ok:
            status_parts.append("Simplified: ✓")
        if integrated_ok:
            status_parts.append("Integrated: ✓")
        
        return True, f"✓ UI implementations OK\n{', '.join(status_parts)}"
        
    except Exception as e:
        return False, f"✗ UI implementation test error: {str(e)}"


def test_grading_improvements():
    """
    Test grading prompt improvements
    
    Returns:
        (success: bool, details: str)
    """
    try:
        from .grader import get_rubric, validate_and_sanitize_result
        
        # Test rubric includes corrections field
        rubric = get_rubric()
        if '"corrections"' not in rubric:
            return False, "✗ Rubric missing corrections field"
        
        if '"omissions"' not in rubric:
            return False, "✗ Rubric missing omissions field"
        
        # Test validation handles corrections
        test_result = {
            "score": 3,
            "percent": 60,
            "verdict": "Test verdict",
            "omissions": ["Missing concept"],
            "corrections": ["Wrong statement"],
            "teaching_points": ["Learning point"],
            "flags": []
        }
        
        validated = validate_and_sanitize_result(test_result)
        if "corrections" not in validated:
            return False, "✗ Validation missing corrections field"
        
        if len(validated["corrections"]) != 1:
            return False, f"✗ Validation corrupted corrections field: {validated['corrections']}"
        
        return True, "✓ Grading improvements OK\nRubric includes omissions/corrections distinction\nValidation handles corrections field"
        
    except Exception as e:
        return False, f"✗ Grading improvements test error: {str(e)}"


def test_tutor_mode():
    """
    Test tutor mode system
    
    Returns:
        (success: bool, details: str)
    """
    try:
        from .ui_modes import (load_tutor_mode_setting, save_tutor_mode_setting)
        from .tutor_mode import TutorModeDialog
        
        # Test loading tutor mode setting
        tutor_enabled = load_tutor_mode_setting()
        if not isinstance(tutor_enabled, bool):
            return False, f"✗ Tutor mode setting should be boolean, got {type(tutor_enabled)}"
        
        # Test saving tutor mode setting
        original_setting = tutor_enabled
        test_setting = not original_setting
        
        if save_tutor_mode_setting(test_setting):
            # Verify it was saved
            if load_tutor_mode_setting() == test_setting:
                # Restore original
                save_tutor_mode_setting(original_setting)
                return True, f"✓ Tutor mode system OK\nCurrent setting: {tutor_enabled}\nSave/load cycle works"
            else:
                return False, "✗ Tutor mode save/load cycle failed"
        else:
            return False, "✗ Could not save tutor mode setting"
            
    except ImportError:
        return False, "✗ Tutor mode system module not found"
    except Exception as e:
        return False, f"✗ Tutor mode system error: {str(e)}"


def add_diagnostics_menu():
    """Add diagnostics option to Tools menu"""
    from aqt.qt import QAction, qconnect
    
    action = QAction("AttendingAI Diagnostics", mw)
    qconnect(action.triggered, show_diagnostics_dialog)
    mw.form.menuTools.addAction(action)


# ============================================================================
# QUICK TEST (Console Debugging)
# ============================================================================

def quick_test():
    """
    Quick test - useful for debugging in Anki console
    Run with: from attending_ai import diagnostics; diagnostics.quick_test()
    """
    print("\n" + "="*70)
    print("AttendingAI - Quick Diagnostics Test")
    print("="*70)
    
    all_tests = [
        ("LLM Connection", test_llm_connection),
        ("Image Support", test_image_support),
        ("Deck Settings", test_deck_settings),
        ("Tone System", test_tone_system),
        ("Auto-Tagging", test_auto_tagging),
        ("Analytics", test_analytics_database),
        ("Field Config", test_field_configuration),
        ("Feature Toggles", test_feature_toggles),
        ("UI Mode System", test_ui_mode_system),
        ("UI Implementations", test_ui_implementations),
        ("Grading Improvements", test_grading_improvements),
        ("Tutor Mode", test_tutor_mode),
    ]
    
    passed = 0
    failed = 0
    
    for test_name, test_func in all_tests:
        success, details = test_func()
        status = "✓ PASS" if success else "✗ FAIL"
        print(f"\n[{status}] {test_name}")
        # Print only first line of details for quick view
        first_line = details.split('\n')[0]
        print(f"  {first_line}")
        
        if success:
            passed += 1
        else:
            failed += 1
    
    print("\n" + "="*70)
    print(f"Results: {passed} passed, {failed} failed")
    print("="*70 + "\n")
    
    if failed > 0:
        print("⚠️  Some tests failed. Run show_diagnostics_dialog() for full details.")
    else:
        print("✓ All systems operational!")
