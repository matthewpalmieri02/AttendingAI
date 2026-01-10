"""
Registry for tracking active assessment UI instances
Allows closing assessment UI from keyboard shortcuts
"""

from aqt.qt import QDialog, QWidget
from aqt import mw

# Global registry for active assessment UI instances
_active_dialogs = []
_active_widgets = []

def register_dialog(dialog):
    """Register an active assessment dialog"""
    if dialog not in _active_dialogs:
        _active_dialogs.append(dialog)
        # Auto-unregister when dialog is closed
        dialog.finished.connect(lambda: unregister_dialog(dialog))

def register_widget(widget):
    """Register an active assessment widget"""
    if widget not in _active_widgets:
        _active_widgets.append(widget)

def unregister_dialog(dialog):
    """Unregister a dialog (called automatically on close)"""
    if dialog in _active_dialogs:
        _active_dialogs.remove(dialog)

def unregister_widget(widget):
    """Unregister a widget"""
    if widget in _active_widgets:
        _active_widgets.remove(widget)

def close_active_assessment_ui(reviewer=None):
    """Close all active assessment UIs"""
    closed_count = 0
    
    # Close all registered dialogs
    dialogs_to_close = list(_active_dialogs)
    for dialog in dialogs_to_close:
        if dialog.isVisible():
            dialog.close()
            closed_count += 1
    
    # Hide all registered widgets
    widgets_to_hide = list(_active_widgets)
    for widget in widgets_to_hide:
        if widget.isVisible():
            widget.hide()
            closed_count += 1
    
    # Also try to find and close assessment dialogs by searching for them
    # This is a fallback in case they weren't registered
    if mw:
        # Search for dialogs with "Assess" in the title
        for widget in mw.findChildren(QDialog):
            title = widget.windowTitle()
            if widget.isVisible() and ("Assess" in title or "AttendingAI" in title):
                # Make sure it's not the settings hub or other dialogs
                if "Settings" not in title and "Statistics" not in title:
                    widget.close()
                    closed_count += 1
        
        # Search for integrated widgets in the reviewer
        if reviewer and hasattr(reviewer, 'web'):
            parent = reviewer.web.parent()
            if parent:
                # Find widgets that might be assessment widgets
                for widget in parent.findChildren(QWidget):
                    if widget.isVisible():
                        # Check if it looks like an assessment widget
                        obj_name = widget.objectName()
                        if obj_name and ('assessment' in obj_name.lower() or 'AttendingAI' in obj_name):
                            widget.hide()
                            closed_count += 1
    
    return closed_count > 0

