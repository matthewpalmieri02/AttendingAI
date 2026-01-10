"""
Export/Import Deck Configuration for AttendingAI
Allows sharing deck settings (LOs and rubric context) between users or backups
"""

import json
from pathlib import Path
from datetime import datetime
from aqt import mw
from aqt.utils import showInfo, tooltip
from aqt.qt import QFileDialog, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox, QTextEdit

def export_deck_config(deck_id, filepath=None):
    """
    Export deck configuration to JSON file
    
    Args:
        deck_id: Deck ID to export
        filepath: Optional custom filepath
    
    Returns:
        tuple: (success: bool, message: str)
    """
    try:
        from .deck_config import get_deck_config
        
        # Get deck info
        deck = mw.col.decks.get(deck_id)
        if not deck:
            return False, "Deck not found"
        
        deck_name = deck['name']
        config = get_deck_config(deck_id)
        
        # Build export data
        export_data = {
            "attending_ai_version": "1.0",
            "export_date": datetime.now().isoformat(),
            "deck_name": deck_name,
            "deck_id": deck_id,
            "learning_objectives": config.get("learning_objectives", []),
            "rubric_context": config.get("rubric_context", "")
        }
        
        # If no filepath provided, prompt user
        if filepath is None:
            safe_deck_name = deck_name.replace('/', '_').replace('\\', '_')
            default_filename = f"attending_ai_{safe_deck_name}_{datetime.now().strftime('%Y%m%d')}.json"
            
            filepath, _ = QFileDialog.getSaveFileName(
                mw,
                "Export Deck Configuration",
                str(Path.home() / default_filename),
                "JSON Files (*.json)"
            )
        
        if not filepath:
            return False, "Export cancelled"
        
        # Write to file
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, indent=2, ensure_ascii=False)
        
        los_count = len(export_data['learning_objectives'])
        has_rubric = bool(export_data['rubric_context'])
        
        message = (
            f"Exported configuration for: {deck_name}\n\n"
            f"Learning Objectives: {los_count}\n"
            f"Custom Rubric: {'Yes' if has_rubric else 'No'}\n\n"
            f"Saved to: {filepath}"
        )
        
        return True, message
        
    except Exception as e:
        return False, f"Export failed: {str(e)}"


def import_deck_config(filepath=None, target_deck_id=None, merge=False):
    """
    Import deck configuration from JSON file
    
    Args:
        filepath: Path to JSON file (prompts if None)
        target_deck_id: Deck to import into (prompts if None)
        merge: If True, merge with existing config; if False, replace
    
    Returns:
        tuple: (success: bool, message: str)
    """
    try:
        from .deck_config import get_deck_config, set_learning_objectives, set_rubric_context
        
        # Prompt for file if not provided
        if filepath is None:
            filepath, _ = QFileDialog.getOpenFileName(
                mw,
                "Import Deck Configuration",
                str(Path.home()),
                "JSON Files (*.json)"
            )
        
        if not filepath:
            return False, "Import cancelled"
        
        # Read file
        with open(filepath, 'r', encoding='utf-8') as f:
            import_data = json.load(f)
        
        # Validate format
        if "attending_ai_version" not in import_data:
            return False, "Invalid file format: not an AttendingAI config file"
        
        source_deck_name = import_data.get("deck_name", "Unknown")
        imported_los = import_data.get("learning_objectives", [])
        imported_rubric = import_data.get("rubric_context", "")
        
        # Prompt for target deck if not provided
        if target_deck_id is None:
            # Show deck selection dialog
            dialog = ImportTargetDialog(mw, source_deck_name, imported_los, imported_rubric)
            if dialog.exec():
                target_deck_id = dialog.selected_deck_id
                merge = dialog.merge_mode
            else:
                return False, "Import cancelled"
        
        # Get target deck
        target_deck = mw.col.decks.get(target_deck_id)
        if not target_deck:
            return False, "Target deck not found"
        
        target_deck_name = target_deck['name']
        
        # Handle merge or replace
        if merge:
            # Merge: add new LOs, keep existing, append rubric
            existing_config = get_deck_config(target_deck_id)
            existing_los = existing_config.get("learning_objectives", [])
            existing_rubric = existing_config.get("rubric_context", "")
            
            # Combine LOs (avoiding duplicates)
            combined_los = list(existing_los)
            for lo in imported_los:
                if lo not in combined_los:
                    combined_los.append(lo)
            
            # Combine rubrics
            if existing_rubric and imported_rubric:
                combined_rubric = f"{existing_rubric}\n\n--- IMPORTED ---\n{imported_rubric}"
            else:
                combined_rubric = existing_rubric or imported_rubric
            
            set_learning_objectives(target_deck_id, combined_los)
            set_rubric_context(target_deck_id, combined_rubric)
            
            message = (
                f"Merged configuration into: {target_deck_name}\n\n"
                f"From source: {source_deck_name}\n"
                f"Learning Objectives: {len(combined_los)} total ({len(imported_los)} imported)\n"
                f"Rubric: {'Merged' if existing_rubric and imported_rubric else 'Imported'}"
            )
        else:
            # Replace: overwrite existing config
            set_learning_objectives(target_deck_id, imported_los)
            set_rubric_context(target_deck_id, imported_rubric)
            
            message = (
                f"Imported configuration to: {target_deck_name}\n\n"
                f"From source: {source_deck_name}\n"
                f"Learning Objectives: {len(imported_los)}\n"
                f"Custom Rubric: {'Yes' if imported_rubric else 'No'}\n\n"
                f"Previous configuration was replaced."
            )
        
        return True, message
        
    except json.JSONDecodeError:
        return False, "Invalid JSON file"
    except Exception as e:
        return False, f"Import failed: {str(e)}"


def export_all_deck_configs(filepath=None):
    """
    Export configurations for ALL decks to a single file
    
    Args:
        filepath: Optional custom filepath
    
    Returns:
        tuple: (success: bool, message: str)
    """
    try:
        from .deck_config import get_deck_config
        
        all_configs = []
        
        # Get all decks
        for deck in mw.col.decks.all():
            deck_id = deck['id']
            deck_name = deck['name']
            config = get_deck_config(deck_id)
            
            # Only include decks with configuration
            if config.get("learning_objectives") or config.get("rubric_context"):
                all_configs.append({
                    "deck_name": deck_name,
                    "deck_id": deck_id,
                    "learning_objectives": config.get("learning_objectives", []),
                    "rubric_context": config.get("rubric_context", "")
                })
        
        if not all_configs:
            return False, "No deck configurations found to export"
        
        # Build export data
        export_data = {
            "attending_ai_version": "1.0",
            "export_date": datetime.now().isoformat(),
            "export_type": "all_decks",
            "deck_count": len(all_configs),
            "decks": all_configs
        }
        
        # Prompt for filepath
        if filepath is None:
            default_filename = f"attending_ai_all_decks_{datetime.now().strftime('%Y%m%d')}.json"
            
            filepath, _ = QFileDialog.getSaveFileName(
                mw,
                "Export All Deck Configurations",
                str(Path.home() / default_filename),
                "JSON Files (*.json)"
            )
        
        if not filepath:
            return False, "Export cancelled"
        
        # Write to file
        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(export_data, f, indent=2, ensure_ascii=False)
        
        message = (
            f"Exported configurations for {len(all_configs)} decks\n\n"
            f"Saved to: {filepath}"
        )
        
        return True, message
        
    except Exception as e:
        return False, f"Export failed: {str(e)}"


class ImportTargetDialog(QDialog):
    """Dialog for selecting import target and mode"""
    
    def __init__(self, parent, source_name, los, rubric):
        super().__init__(parent)
        self.setWindowTitle("Import Deck Configuration")
        self.setMinimumWidth(500)
        
        self.selected_deck_id = None
        self.merge_mode = False
        
        layout = QVBoxLayout(self)
        
        # Title
        title = QLabel("Import Deck Configuration")
        title.setStyleSheet("font-weight: bold; font-size: 12pt;")
        layout.addWidget(title)
        
        # Source info
        info = QLabel(f"Importing from: {source_name}")
        info.setStyleSheet("color: #666; padding: 5px 0;")
        layout.addWidget(info)
        
        preview = QLabel(
            f"• {len(los)} Learning Objectives\n"
            f"• Custom Rubric: {'Yes' if rubric else 'No'}"
        )
        preview.setStyleSheet("padding: 10px; background-color: #f0f0f0; border-radius: 5px;")
        layout.addWidget(preview)
        
        # Target deck selector
        layout.addWidget(QLabel("Import into deck:"))
        
        self.deck_combo = QComboBox()
        for deck in mw.col.decks.all():
            self.deck_combo.addItem(deck['name'], deck['id'])
        
        layout.addWidget(self.deck_combo)
        
        # Import mode
        layout.addWidget(QLabel("Import mode:"))
        
        from aqt.qt import QRadioButton, QButtonGroup
        
        mode_group = QButtonGroup(self)
        
        self.replace_radio = QRadioButton("Replace existing configuration")
        self.replace_radio.setChecked(True)
        mode_group.addButton(self.replace_radio, 0)
        layout.addWidget(self.replace_radio)
        
        self.merge_radio = QRadioButton("Merge with existing configuration")
        mode_group.addButton(self.merge_radio, 1)
        layout.addWidget(self.merge_radio)
        
        # Buttons
        btn_layout = QHBoxLayout()
        
        import_btn = QPushButton("Import")
        import_btn.setStyleSheet("""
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
        import_btn.clicked.connect(self.do_import)
        btn_layout.addWidget(import_btn)
        
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        
        layout.addLayout(btn_layout)
    
    def do_import(self):
        """Execute the import"""
        self.selected_deck_id = self.deck_combo.currentData()
        self.merge_mode = self.merge_radio.isChecked()
        self.accept()


class ExportImportDialog(QDialog):
    """Main dialog for export/import operations"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Export/Import Deck Configuration")
        self.setMinimumWidth(600)
        
        layout = QVBoxLayout(self)
        
        # Title
        title = QLabel("Export/Import Deck Configuration")
        title.setStyleSheet("font-weight: bold; font-size: 12pt;")
        layout.addWidget(title)
        
        desc = QLabel(
            "Share deck configurations (learning objectives and rubric context) "
            "between Anki profiles or with other users."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #666; padding: 10px 0;")
        layout.addWidget(desc)
        
        # Export section
        export_label = QLabel("Export:")
        export_label.setStyleSheet("font-weight: bold; font-size: 11pt; margin-top: 10px;")
        layout.addWidget(export_label)
        
        export_deck_layout = QHBoxLayout()
        export_deck_layout.addWidget(QLabel("Deck:"))
        
        self.export_deck_combo = QComboBox()
        for deck in mw.col.decks.all():
            self.export_deck_combo.addItem(deck['name'], deck['id'])
        export_deck_layout.addWidget(self.export_deck_combo)
        
        export_btn = QPushButton("Export This Deck")
        export_btn.clicked.connect(self.export_single)
        export_deck_layout.addWidget(export_btn)
        
        layout.addLayout(export_deck_layout)
        
        export_all_btn = QPushButton("Export All Decks")
        export_all_btn.clicked.connect(self.export_all)
        layout.addWidget(export_all_btn)
        
        # Import section
        import_label = QLabel("Import:")
        import_label.setStyleSheet("font-weight: bold; font-size: 11pt; margin-top: 20px;")
        layout.addWidget(import_label)
        
        import_btn = QPushButton("Import from File...")
        import_btn.clicked.connect(self.import_config)
        layout.addWidget(import_btn)
        
        # Close button
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.close)
        layout.addWidget(close_btn)
    
    def export_single(self):
        """Export single deck"""
        deck_id = self.export_deck_combo.currentData()
        success, message = export_deck_config(deck_id)
        showInfo(message)
    
    def export_all(self):
        """Export all decks"""
        success, message = export_all_deck_configs()
        showInfo(message)
    
    def import_config(self):
        """Import configuration"""
        success, message = import_deck_config()
        showInfo(message)


def show_export_import_dialog(parent=None):
    """Show the export/import dialog"""
    # Handle case where parent might be a boolean from Qt signal
    if not isinstance(parent, (type(None), object)) or parent is True or parent is False:
        parent = None
    dialog = ExportImportDialog(parent)
    dialog.exec()


def add_export_import_menu():
    """Add menu item for export/import"""
    from aqt.qt import QAction, qconnect
    
    action = QAction("Export/Import Deck Settings...", mw)
    qconnect(action.triggered, lambda: show_export_import_dialog())
    mw.form.menuTools.addAction(action)