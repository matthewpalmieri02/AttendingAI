"""
Custom Keyboard Shortcuts for AttendingAI
Allows users to configure their own shortcuts for common actions
"""

import json
from pathlib import Path
from aqt import mw
from aqt.qt import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, 
                    QTableWidget, QTableWidgetItem, QHeaderView, QLineEdit,
                    QMessageBox)
from aqt.utils import showInfo, tooltip
from .compat import register_reviewer_shortcut

SHORTCUTS_FILE = Path(__file__).parent / "keyboard_shortcuts.json"
_SHORTCUTS_INITIALIZED = False

# Default shortcuts - REMOVED quick_excellent and quick_good
DEFAULT_SHORTCUTS = {
    "assess_answer": {
        "key": "w",
        "description": "Open assessment dialog",
        "action": "assess",
        "enabled": True
    },
    "close_assessment": {
        "key": "shift+w",
        "description": "Close Assessment (UI)",
        "action": "close_assessment",
        "enabled": True
    },
    "view_statistics": {
        "key": "ctrl+shift+s",
        "description": "View statistics dashboard",
        "action": "stats",
        "enabled": False
    }
}

def load_shortcuts():
    """Load keyboard shortcuts from file"""
    shortcuts = DEFAULT_SHORTCUTS.copy()
    
    if SHORTCUTS_FILE.exists():
        try:
            with open(SHORTCUTS_FILE, 'r') as f:
                saved = json.load(f)
                # Merge saved with defaults (preserves new shortcuts)
                for key in shortcuts:
                    if key in saved:
                        shortcuts[key].update(saved[key])
        except Exception as e:
            print(f"[Shortcuts] Error loading shortcuts: {e}")
    
    return shortcuts

def save_shortcuts(shortcuts):
    """Save keyboard shortcuts to file"""
    try:
        with open(SHORTCUTS_FILE, 'w') as f:
            json.dump(shortcuts, f, indent=2)
        return True
    except Exception as e:
        print(f"[Shortcuts] Error saving shortcuts: {e}")
        return False

def get_shortcut_key(action_name):
    """Get the key for a specific action"""
    shortcuts = load_shortcuts()
    for shortcut_id, config in shortcuts.items():
        if config.get('action') == action_name and config.get('enabled', True):
            return config.get('key')
    return None

def setup_custom_shortcuts(shortcuts_list, reviewer):
    """
    Register custom shortcuts with Anki
    Called by the compatibility layer during reviewer initialization
    """
    shortcuts = load_shortcuts()
    
    for shortcut_id, config in shortcuts.items():
        if not config.get('enabled', True):
            continue
        
        key = config.get('key')
        action = config.get('action')
        
        if not key or not action:
            continue
        
        # Map actions to functions
        if action == 'assess':
            from .ui import show_assess_dialog
            shortcuts_list.append((key, lambda r=reviewer: show_assess_dialog(r)))
        elif action == 'stats':
            from .dashboard import show_statistics_dashboard
            shortcuts_list.append((key, lambda: show_statistics_dashboard()))
        
        elif action == 'close_assessment':
            from .assessment_ui_registry import close_active_assessment_ui
            shortcuts_list.append((key, lambda: close_active_assessment_ui(reviewer)))
        
        elif action == 'quick_5':
            shortcuts_list.append((key, lambda r=reviewer: quick_grade(r, 5)))
        
        elif action == 'quick_4':
            shortcuts_list.append((key, lambda r=reviewer: quick_grade(r, 4)))

def quick_grade(reviewer, score):
    """
    Quick grade function - assigns a score without opening dialog
    Useful for cards you know cold
    """
    try:
        card = reviewer.card
        if not card:
            return
        
        from .auto_tagging import auto_tag_card
        from .analytics import log_assessment
        from .feature_toggles import is_enabled
        
        # Create a minimal result
        result = {
            'score': score,
            'percent': score * 20,
            'verdict': f'Quick graded as {score}/5',
            'omissions': [],
            'teaching_points': [],
            'flags': [],
            'matching_los': [],
            'lo_explanation': ''
        }
        
        # Auto-tag if enabled
        if is_enabled('auto_tagging'):
            auto_tag_card(card, score)
        
        # Log if enabled
        if is_enabled('analytics'):
            log_assessment(card, card.did, result, f"[Quick grade: {score}/5]")
        
        tooltip(f"Quick graded: {score}/5", parent=reviewer.mw)
        
    except Exception as e:
        print(f"[Shortcuts] Error in quick grade: {e}")


class KeyCaptureLineEdit(QLineEdit):
    """Line edit that captures key combinations"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setPlaceholderText("Press a key combination...")
        self.setReadOnly(True)
    
    def keyPressEvent(self, event):
        """Capture key press and format as shortcut string"""
        from aqt.qt import Qt
        
        # Get modifiers - Qt6 compatible
        try:
            # Qt6 style
            modifiers = []
            if event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                modifiers.append("ctrl")
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                modifiers.append("shift")
            if event.modifiers() & Qt.KeyboardModifier.AltModifier:
                modifiers.append("alt")
        except AttributeError:
            # Qt5 fallback
            modifiers = []
            if event.modifiers() & Qt.ControlModifier:
                modifiers.append("ctrl")
            if event.modifiers() & Qt.ShiftModifier:
                modifiers.append("shift")
            if event.modifiers() & Qt.AltModifier:
                modifiers.append("alt")
        
        # Get key
        key = event.key()
        
        # Skip modifier-only presses - Qt6 compatible
        try:
            # Qt6 style
            modifier_keys = (Qt.Key.Key_Control, Qt.Key.Key_Shift, Qt.Key.Key_Alt, Qt.Key.Key_Meta)
        except AttributeError:
            # Qt5 fallback
            modifier_keys = (Qt.Key_Control, Qt.Key_Shift, Qt.Key_Alt, Qt.Key_Meta)
        
        if key in modifier_keys:
            return
        
        # Convert key to string
        key_text = event.text().lower()
        
        # Handle special keys - Qt6 compatible
        try:
            # Qt6 style
            key_map = {
                Qt.Key.Key_Space: "space",
                Qt.Key.Key_Return: "return",
                Qt.Key.Key_Enter: "enter",
                Qt.Key.Key_Escape: "esc",
                Qt.Key.Key_Tab: "tab",
                Qt.Key.Key_Backspace: "backspace",
                Qt.Key.Key_Delete: "delete",
                Qt.Key.Key_Home: "home",
                Qt.Key.Key_End: "end",
                Qt.Key.Key_PageUp: "pgup",
                Qt.Key.Key_PageDown: "pgdown",
            }
        except AttributeError:
            # Qt5 fallback
            key_map = {
                Qt.Key_Space: "space",
                Qt.Key_Return: "return",
                Qt.Key_Enter: "enter",
                Qt.Key_Escape: "esc",
                Qt.Key_Tab: "tab",
                Qt.Key_Backspace: "backspace",
                Qt.Key_Delete: "delete",
                Qt.Key_Home: "home",
                Qt.Key_End: "end",
                Qt.Key_PageUp: "pgup",
                Qt.Key_PageDown: "pgdown",
            }
        
        if key in key_map:
            key_text = key_map[key]
        elif not key_text:
            # Function keys - Qt6 compatible
            try:
                # Qt6 style
                if Qt.Key.Key_F1 <= key <= Qt.Key.Key_F12:
                    key_text = f"f{key - Qt.Key.Key_F1 + 1}"
                else:
                    return
            except AttributeError:
                # Qt5 fallback
                if Qt.Key_F1 <= key <= Qt.Key_F12:
                    key_text = f"f{key - Qt.Key_F1 + 1}"
                else:
                    return
        
        # Build shortcut string
        if modifiers:
            shortcut = "+".join(modifiers) + "+" + key_text
        else:
            shortcut = key_text
        
        self.setText(shortcut)


class KeyboardShortcutsDialog(QDialog):
    """Dialog for configuring keyboard shortcuts"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Configure Keyboard Shortcuts")
        self.setMinimumWidth(700)
        self.setMinimumHeight(500)
        
        self.shortcuts = load_shortcuts()
        self.modified = False
        
        layout = QVBoxLayout(self)
        
        # Title
        title = QLabel("Keyboard Shortcuts")
        title.setStyleSheet("font-weight: bold; font-size: 12pt;")
        layout.addWidget(title)
        
        desc = QLabel(
            "Configure keyboard shortcuts for AttendingAI actions.\n"
            "Click on a shortcut to change it. Changes require restarting Anki."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #666; padding: 10px 0;")
        layout.addWidget(desc)
        
        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(4)
        self.table.setHorizontalHeaderLabels(["Action", "Description", "Shortcut", "Enabled"])
        
        # Set column widths
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
        
        self.populate_table()
        layout.addWidget(self.table)
        
        # Warning label
        self.warning_label = QLabel("")
        self.warning_label.setStyleSheet("color: #e74c3c; font-weight: bold;")
        self.warning_label.setWordWrap(True)
        layout.addWidget(self.warning_label)
        
        # Buttons
        btn_layout = QHBoxLayout()
        
        reset_btn = QPushButton("Reset to Defaults")
        reset_btn.clicked.connect(self.reset_defaults)
        btn_layout.addWidget(reset_btn)
        
        btn_layout.addStretch()
        
        save_btn = QPushButton("Save")
        save_btn.setStyleSheet("""
            QPushButton {
                background-color: #27ae60;
                color: white;
                border: none;
                padding: 8px 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #229954;
            }
        """)
        save_btn.clicked.connect(self.save_changes)
        btn_layout.addWidget(save_btn)
        
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        
        layout.addLayout(btn_layout)
    
    def populate_table(self):
        """Populate the shortcuts table"""
        self.table.setRowCount(len(self.shortcuts))
        
        # Qt6 compatibility: Import ItemFlag
        from aqt.qt import Qt
        try:
            # Qt6 style
            ItemIsEditable = Qt.ItemFlag.ItemIsEditable
        except AttributeError:
            # Qt5 style
            ItemIsEditable = Qt.ItemIsEditable
        
        row = 0
        for shortcut_id, config in sorted(self.shortcuts.items()):
            # Action name (read-only)
            action_item = QTableWidgetItem(shortcut_id.replace('_', ' ').title())
            # Qt6 compatible way to remove editable flag
            flags = action_item.flags()
            action_item.setFlags(flags & ~ItemIsEditable)
            self.table.setItem(row, 0, action_item)
            
            # Description (read-only)
            desc_item = QTableWidgetItem(config.get('description', ''))
            flags = desc_item.flags()
            desc_item.setFlags(flags & ~ItemIsEditable)
            self.table.setItem(row, 1, desc_item)
            
            # Shortcut key (editable via custom widget)
            key_widget = KeyCaptureLineEdit()
            key_widget.setText(config.get('key', ''))
            key_widget.textChanged.connect(lambda text, sid=shortcut_id: self.on_shortcut_changed(sid, text))
            self.table.setCellWidget(row, 2, key_widget)
            
            # Enabled checkbox
            from aqt.qt import QCheckBox, QWidget, Qt
            checkbox = QCheckBox()
            checkbox.setChecked(config.get('enabled', True))
            checkbox.stateChanged.connect(lambda state, sid=shortcut_id: self.on_enabled_changed(sid, state))
            
            # Center the checkbox
            checkbox_widget = QWidget()
            checkbox_layout = QHBoxLayout(checkbox_widget)
            checkbox_layout.addWidget(checkbox)
            # Qt6 compatible alignment
            try:
                checkbox_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
            except AttributeError:
                checkbox_layout.setAlignment(Qt.AlignCenter)
            checkbox_layout.setContentsMargins(0, 0, 0, 0)
            
            self.table.setCellWidget(row, 3, checkbox_widget)
            
            row += 1
        
        self.table.resizeRowsToContents()
    
    def on_shortcut_changed(self, shortcut_id, new_key):
        """Handle shortcut key change"""
        if new_key:
            self.shortcuts[shortcut_id]['key'] = new_key
            self.modified = True
            self.check_conflicts()
    
    def on_enabled_changed(self, shortcut_id, state):
        """Handle enabled checkbox change"""
        from aqt.qt import Qt
        # Qt6 compatible checkbox state checking
        try:
            is_checked = (state == Qt.CheckState.Checked)
        except AttributeError:
            # Qt5 fallback
            is_checked = (state == Qt.Checked or state == 2)
        
        self.shortcuts[shortcut_id]['enabled'] = is_checked
        self.modified = True
        self.check_conflicts()
    
    def check_conflicts(self):
        """Check for conflicting shortcuts"""
        enabled_shortcuts = {}
        conflicts = []
        
        for shortcut_id, config in self.shortcuts.items():
            if config.get('enabled', True):
                key = config.get('key', '')
                if key:
                    if key in enabled_shortcuts:
                        conflicts.append(f"'{key}' used by both {shortcut_id} and {enabled_shortcuts[key]}")
                    else:
                        enabled_shortcuts[key] = shortcut_id
        
        if conflicts:
            self.warning_label.setText("⚠️ Conflicts detected:\n" + "\n".join(conflicts))
        else:
            self.warning_label.setText("")
    
    def reset_defaults(self):
        """Reset all shortcuts to defaults"""
        from aqt.qt import Qt
        
        # Qt6 compatible message box
        try:
            reply = QMessageBox.question(
                self,
                "Reset to Defaults",
                "Reset all shortcuts to default values?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            yes_button = QMessageBox.StandardButton.Yes
        except AttributeError:
            # Qt5 fallback
            reply = QMessageBox.question(
                self,
                "Reset to Defaults",
                "Reset all shortcuts to default values?",
                QMessageBox.Yes | QMessageBox.No
            )
            yes_button = QMessageBox.Yes
        
        if reply == yes_button:
            self.shortcuts = DEFAULT_SHORTCUTS.copy()
            self.modified = True
            self.table.clearContents()
            self.populate_table()
            self.check_conflicts()
    
    def save_changes(self):
        """Save changes and close"""
        if self.modified:
            # Check for conflicts
            self.check_conflicts()
            if self.warning_label.text():
                # Qt6 compatible message box
                try:
                    reply = QMessageBox.question(
                        self,
                        "Conflicts Detected",
                        "There are conflicting shortcuts. Save anyway?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                    )
                    yes_button = QMessageBox.StandardButton.Yes
                except AttributeError:
                    # Qt5 fallback
                    reply = QMessageBox.question(
                        self,
                        "Conflicts Detected",
                        "There are conflicting shortcuts. Save anyway?",
                        QMessageBox.Yes | QMessageBox.No
                    )
                    yes_button = QMessageBox.Yes
                
                if reply != yes_button:
                    return
            
            # Save
            if save_shortcuts(self.shortcuts):
                # Qt6 compatible info box
                try:
                    QMessageBox.information(
                        self,
                        "Shortcuts Saved",
                        "Keyboard shortcuts have been saved.\n\n"
                        "Please restart Anki for changes to take effect."
                    )
                except:
                    QMessageBox.information(
                        self,
                        "Shortcuts Saved",
                        "Keyboard shortcuts have been saved.\n\n"
                        "Please restart Anki for changes to take effect."
                    )
                self.accept()
            else:
                QMessageBox.warning(self, "Error", "Failed to save shortcuts")
        else:
            self.reject()


def show_shortcuts_dialog(parent=None):
    """Show the keyboard shortcuts dialog"""
    # Handle case where parent might be a boolean from Qt signal
    if not isinstance(parent, (type(None), object)) or parent is True or parent is False:
        parent = None
    dialog = KeyboardShortcutsDialog(parent)
    dialog.exec()


def add_shortcuts_menu():
    """Add menu item for keyboard shortcuts"""
    from aqt.qt import QAction, qconnect
    
    action = QAction("Keyboard Shortcuts...", mw)
    qconnect(action.triggered, lambda: show_shortcuts_dialog())
    mw.form.menuTools.addAction(action)


def initialize_shortcuts():
    """Initialize keyboard shortcuts system"""
    global _SHORTCUTS_INITIALIZED
    if '_SHORTCUTS_INITIALIZED' in globals() and _SHORTCUTS_INITIALIZED:
        return
    _SHORTCUTS_INITIALIZED = True
    # Register with Anki
    if not register_reviewer_shortcut(setup_custom_shortcuts):
        print("[AttendingAI] Could not register custom keyboard shortcuts")
    else:
        print("[AttendingAI] Custom keyboard shortcuts registered")
