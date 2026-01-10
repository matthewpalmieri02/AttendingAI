"""
AttendingAI - AI-Powered Answer Assessment for Anki
REORGANIZED: Cleaner menu structure with Assessment Modes submenu
"""

import sys
import os

# Add vendor directory to Python path for bundled dependencies
vendor_dir = os.path.join(os.path.dirname(__file__), 'vendor')
if vendor_dir not in sys.path:
    sys.path.insert(0, vendor_dir)

# Patch sys.stderr and sys.stdout for compatibility with ML libraries
# (Some libraries like transformers expect flush() method)
if not hasattr(sys.stderr, 'flush'):
    sys.stderr.flush = lambda: None
if not hasattr(sys.stdout, 'flush'):
    sys.stdout.flush = lambda: None

# Initialize logging and performance optimizations
try:
    from .logging_config import init_logging
    from .performance_optimizer import optimize_performance
    init_logging()  # Initialize with default settings
    # optimize_performance() is called on import in performance_optimizer.py
except Exception as e:
    print(f"[AttendingAI] Warning: Could not initialize logging/performance: {e}")

from aqt import mw, gui_hooks
from aqt.qt import QAction, qconnect, QMenu
from aqt.reviewer import Reviewer
from .ui import show_assess_dialog
from .config import init_config_menu
from .compat import register_reviewer_shortcut

def on_context_menu(reviewer: Reviewer, menu):
    """Add 'Assess Answer' to right-click context menu"""
    act = QAction("Assess Answer", menu)
    qconnect(act.triggered, lambda: show_assess_dialog(reviewer))
    menu.addAction(act)

def setup_shortcuts(cuts, reviewer: Reviewer):
    """Bind 'W' key to open assessment dialog"""
    cuts.append(("w", lambda: show_assess_dialog(reviewer)))

# Initialize field configuration system
try:
    from .field_configuration import initialize_default_config
    initialize_default_config()
    print("[AttendingAI] Field configuration initialized")
except Exception as e:
    print(f"[AttendingAI] Warning: Could not initialize field configuration: {e}")

# Register hooks
gui_hooks.reviewer_will_show_context_menu.append(on_context_menu)

# Register shortcuts using compatibility layer
if not register_reviewer_shortcut(setup_shortcuts):
    print("[AttendingAI] Could not register keyboard shortcut. Use right-click menu instead.")

# Initialize config menu (kept for backwards compatibility)
try:
    from .config import init_config_menu
    print("[AttendingAI] Configuration module loaded (integrated into settings hub)")
except Exception as e:
    print(f"[AttendingAI] Warning: Could not load config module: {e}")

# ============================================================================
# MAIN MENU: AttendingAI Settings
# ============================================================================

# Initialize centralized settings hub
try:
    from .settings_hub import add_settings_hub_menu
    add_settings_hub_menu()
    print("[AttendingAI] AttendingAI Settings added to Tools menu")
except Exception as e:
    print(f"[AttendingAI] Warning: Could not add settings hub: {e}")
    import traceback
    traceback.print_exc()

# ============================================================================
# Weak Concept Review Deck (direct menu item)
try:
    from .weak_concept_deck import show_weak_concept_deck_dialog
    weak_deck_action = QAction("Create Weak Concept Review Deck...", mw)
    qconnect(weak_deck_action.triggered, lambda _: show_weak_concept_deck_dialog(mw))
    mw.form.menuTools.addAction(weak_deck_action)
    print("[AttendingAI] Weak Concept Review Deck added to Tools menu")
except Exception as e:
    print(f"[AttendingAI] Warning: Could not add Weak Concept Review Deck menu: {e}")
    import traceback
    traceback.print_exc()

# ============================================================================
# LEGACY SUPPORT & BACKWARDS COMPATIBILITY
# ============================================================================

# Initialize deck settings manager (standalone dialog with materials upload)
try:
    from .deck_settings_manager import add_deck_settings_menu
    add_deck_settings_menu()  # Activate menu item: Tools → AttendingAI Deck Settings
    print("[AttendingAI] Deck settings manager menu added (includes materials upload)")
except Exception as e:
    print(f"[AttendingAI] Warning: Deck settings manager not available: {e}")

# Initialize diagnostics menu (now integrated into settings hub)
try:
    from .diagnostics import add_diagnostics_menu
    print("[AttendingAI] Diagnostics available (integrated in settings hub)")
except Exception as e:
    print(f"[AttendingAI] Warning: Could not add diagnostics: {e}")

# Initialize custom keyboard shortcuts (now in settings hub, but still register shortcuts)
try:
    from .keyboard_shortcuts import initialize_shortcuts
    initialize_shortcuts()
    print("[AttendingAI] Custom keyboard shortcuts registered")
except Exception as e:
    print(f"[AttendingAI] Warning: Could not initialize custom shortcuts: {e}")

# Migrate old feature toggles to grouped format (one-time migration)
try:
    from .grouped_feature_toggles import load_grouped_toggles
    from pathlib import Path
    
    # Check if migration is needed
    old_toggles_file = Path(__file__).parent / "feature_toggles.json"
    if old_toggles_file.exists():
        load_grouped_toggles()
        print("[AttendingAI] Feature toggles migrated to grouped format")
except Exception as e:
    print(f"[AttendingAI] Warning: Could not migrate feature toggles: {e}")

print("[AttendingAI] Initialization complete")
print("[AttendingAI] Menu structure:")
print("  • Tools → AttendingAI Settings (main settings)")
print("  • Tools → Create Weak Concept Review Deck")
