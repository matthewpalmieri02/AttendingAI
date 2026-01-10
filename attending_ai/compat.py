"""
Compatibility layer for different Anki versions
Handles API changes between Anki 2.1.x versions
"""

from aqt import mw
import logging

logger = logging.getLogger("AttendingAI.Compat")

# Detect Anki version
def get_anki_version():
    """Get Anki version as a tuple (major, minor, patch)"""
    try:
        from anki import version as anki_version
        # Parse version string like "2.1.66" or "24.11" or "25.02.6"
        version_str = anki_version
        parts = version_str.split('.')
        # Handle both old (2.1.x) and new (YY.MM.x) formats
        if len(parts) >= 2:
            return tuple(int(p) for p in parts[:3] if p.isdigit())
        return (2, 1, 50)  # Default fallback
    except (ImportError, AttributeError, ValueError) as e:
        logger.warning(f"Unable to detect Anki version: {e}, using fallback")
        return (2, 1, 50)
    except Exception as e:
        logger.error(f"Unexpected error getting Anki version: {e}", exc_info=True)
        return (2, 1, 50)

ANKI_VERSION = get_anki_version()

# Qt compatibility
def get_qt_modality():
    """Get the correct Qt.WindowModal constant for current Qt version"""
    try:
        from aqt.qt import Qt
        # Try PyQt6 style first (Anki 2.1.50+)
        try:
            return Qt.WindowModality.WindowModal
        except AttributeError:
            # Fall back to PyQt5 style
            return Qt.WindowModal
    except ImportError as e:
        logger.warning(f"Qt import failed: {e}, using enum value fallback")
        return 1  # WindowModal enum value
    except Exception as e:
        logger.error(f"Unexpected error getting Qt modality: {e}")
        return 1  # WindowModal enum value

def get_echo_mode():
    """Get the correct QLineEdit.Password constant"""
    try:
        from aqt.qt import QLineEdit
        try:
            # PyQt6 style (Anki 2.1.50+, 23.x+)
            return QLineEdit.EchoMode.Password
        except AttributeError:
            # PyQt5 style (older Anki)
            return QLineEdit.Password
    except ImportError as e:
        logger.warning(f"QLineEdit import failed: {e}, using enum value fallback")
        return 2  # Password enum value
    except Exception as e:
        logger.error(f"Unexpected error getting echo mode: {e}")
        return 2  # Password enum value

# Hook compatibility
def register_reviewer_shortcut(func):
    """
    Register a reviewer keyboard shortcut in a version-compatible way
    
    Args:
        func: Function that takes (shortcuts_list, reviewer) and appends shortcuts
    """
    from aqt import gui_hooks
    
    # Try new hook name (Anki 23.10+)
    if hasattr(gui_hooks, 'reviewer_did_init_shortcuts'):
        gui_hooks.reviewer_did_init_shortcuts.append(func)
        return True
    
    # Try old hook name (Anki 2.1.50-23.09)
    elif hasattr(gui_hooks, 'reviewer_will_init_shortcuts'):
        gui_hooks.reviewer_will_init_shortcuts.append(func)
        return True
    
    # Even older versions - try state_shortcuts_will_change
    elif hasattr(gui_hooks, 'state_shortcuts_will_change'):
        def wrapper(state, shortcuts):
            if state == "review":
                # Get reviewer from mw
                reviewer = mw.reviewer if hasattr(mw, 'reviewer') else None
                if reviewer:
                    func(shortcuts, reviewer)
        gui_hooks.state_shortcuts_will_change.append(wrapper)
        return True
    
    return False

# Collection compatibility
def update_note_compat(note):
    """Update a note in a version-compatible way"""
    try:
        # New way (Anki 2.1.50+)
        mw.col.update_note(note)
    except AttributeError:
        # Old way
        note.flush()

def get_note_tags_compat(note):
    """Get note tags in a compatible way"""
    try:
        return note.tags
    except AttributeError as e:
        logger.warning(f"Note tags not accessible: {e}")
        return []
    except Exception as e:
        logger.error(f"Unexpected error getting note tags: {e}")
        return []

def add_note_tag_compat(note, tag):
    """Add a tag to a note"""
    try:
        note.add_tag(tag)
    except AttributeError:
        # Older versions
        if tag not in note.tags:
            note.tags.append(tag)

def remove_note_tag_compat(note, tag):
    """Remove a tag from a note"""
    try:
        note.remove_tag(tag)
    except AttributeError:
        # Older versions
        if tag in note.tags:
            note.tags.remove(tag)

def has_note_tag_compat(note, tag):
    """Check if note has a tag"""
    try:
        return note.has_tag(tag)
    except AttributeError:
        return tag in get_note_tags_compat(note)

# Card/Note access compatibility
def get_card_question(card):
    """Get card question text"""
    try:
        return card.question()
    except:
        # Fallback
        return card.q()

def get_card_answer(card):
    """Get card answer text"""
    try:
        return card.answer()
    except:
        # Fallback
        return card.a()

# Progress dialog compatibility - SIMPLIFIED VERSION
def create_progress_dialog(message, parent=None):
    """Create a simple progress dialog that stays responsive during long operations"""
    from aqt.qt import QDialog, QVBoxLayout, QLabel
    
    # Create a simple dialog instead of QProgressDialog
    dialog = QDialog(parent)
    dialog.setWindowTitle("AttendingAI")
    dialog.setMinimumWidth(300)
    dialog.setMinimumHeight(100)
    
    layout = QVBoxLayout(dialog)
    label = QLabel(message)
    label.setStyleSheet("font-size: 11pt; padding: 20px;")
    layout.addWidget(label)
    
    # Set modality to block interaction with parent
    try:
        from aqt.qt import Qt
        try:
            dialog.setWindowModality(Qt.WindowModality.WindowModal)
        except AttributeError:
            dialog.setWindowModality(Qt.WindowModal)
    except:
        pass
    
    return dialog

# Deck/Collection operations
def get_deck_name(did):
    """Get deck name from deck ID"""
    try:
        return mw.col.decks.name(did)
    except:
        try:
            return mw.col.decks.get(did)['name']
        except:
            return "Unknown"

# Utility functions
def is_new_anki():
    """Check if running Anki 23.10 or newer (new calendar versioning)"""
    return ANKI_VERSION[0] >= 23

def is_very_new_anki():
    """Check if running Anki 24.x or newer"""
    return ANKI_VERSION[0] >= 24

def show_info_compat(message, parent=None, title="Info"):
    """Show info message in compatible way"""
    from aqt.utils import showInfo
    try:
        showInfo(message, parent=parent, title=title)
    except TypeError:
        # Older version doesn't support title
        showInfo(message, parent=parent)

# For debugging
def print_version_info():
    """Print version information for debugging"""
    print(f"Anki Version: {ANKI_VERSION}")
    print(f"New Anki: {is_new_anki()}")
    print(f"Very New Anki: {is_very_new_anki()}")
    
    from aqt import gui_hooks
    print(f"Has reviewer_did_init_shortcuts: {hasattr(gui_hooks, 'reviewer_did_init_shortcuts')}")
    print(f"Has reviewer_will_init_shortcuts: {hasattr(gui_hooks, 'reviewer_will_init_shortcuts')}")