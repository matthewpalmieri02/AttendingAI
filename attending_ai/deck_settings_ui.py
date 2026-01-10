"""
UI for deck-specific AttendingAI settings
Hooks into Anki's deck settings dialog
"""

from aqt.qt import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPlainTextEdit,
                    QPushButton, QGroupBox, QListWidget, QListWidgetItem, QFileDialog,
                    QMessageBox, QDialog, QTextBrowser)
from aqt.utils import tooltip, showInfo
from .deck_config import (get_learning_objectives, get_rubric_context,
                          set_learning_objectives, set_rubric_context,
                          reset_deck_config)
from .materials_manager import (get_deck_materials, delete_material, add_material)
from .material_parser import parse_material, get_preview_text

def create_attending_ai_tab(deck_id):
    """Create the AttendingAI tab for deck settings"""
    
    print(f"[AttendingAI] Creating deck settings tab for deck {deck_id}")
    
    tab = QWidget()
    layout = QVBoxLayout(tab)
    layout.setSpacing(12)
    layout.setContentsMargins(12, 12, 12, 12)
    
    # Title
    title = QLabel("AttendingAI Deck Settings")
    title.setStyleSheet("font-weight: bold; font-size: 12pt;")
    layout.addWidget(title)
    
    # Learning Objectives section
    lo_group = QGroupBox("Learning Objectives (Optional)")
    lo_layout = QVBoxLayout(lo_group)
    
    lo_desc = QLabel(
        "Enter one learning objective per line. These will guide how AttendingAI "
        "interprets your answers and tailors feedback to your course material.\n\n"
        "Example: Describe the mechanisms that regulate resting membrane potential"
    )
    lo_desc.setWordWrap(True)
    lo_desc.setStyleSheet("color: #666; font-size: 10pt;")
    lo_layout.addWidget(lo_desc)
    
    lo_input = QPlainTextEdit()
    lo_input.setPlaceholderText(
        "Type or paste your learning objectives here… (one per line)\n\n"
        "Example:\n"
        "Describe the mechanisms that regulate resting membrane potential\n"
        "Differentiate between sympathetic and parasympathetic control"
    )
    lo_input.setMinimumHeight(120)
    
    # Load existing LOs
    existing_los = get_learning_objectives(deck_id)
    if existing_los:
        lo_input.setPlainText("\n".join(existing_los))
        print(f"[AttendingAI] Loaded {len(existing_los)} learning objectives")
    
    lo_layout.addWidget(lo_input)
    layout.addWidget(lo_group)
    
    # Custom Rubric Context section
    rubric_group = QGroupBox("Custom Rubric Context (Optional)")
    rubric_layout = QVBoxLayout(rubric_group)
    
    rubric_desc = QLabel(
        "Define how AttendingAI should evaluate answers for this deck. "
        "Describe your grading priorities or expectations.\n\n"
        "Example: This deck emphasizes mechanism over memorization. "
        "Prioritize explanation of 'why' over 'what.' Patient safety is paramount."
    )
    rubric_desc.setWordWrap(True)
    rubric_desc.setStyleSheet("color: #666; font-size: 10pt;")
    rubric_layout.addWidget(rubric_desc)
    
    rubric_input = QPlainTextEdit()
    rubric_input.setPlaceholderText(
        "Define custom grading context for this deck…\n\n"
        "Example:\n"
        "Focus on clinical prioritization over memorization.\n"
        "Patient safety concerns should be flagged immediately.\n"
        "Emphasize mechanism of action over facts."
    )
    rubric_input.setMinimumHeight(100)
    
    # Load existing rubric context
    existing_rubric = get_rubric_context(deck_id)
    if existing_rubric:
        rubric_input.setPlainText(existing_rubric)
        print(f"[AttendingAI] Loaded custom rubric context")
    
    rubric_layout.addWidget(rubric_input)
    layout.addWidget(rubric_group)

    # Materials section
    materials_group = QGroupBox("Learning Materials (Optional)")
    materials_layout = QVBoxLayout(materials_group)

    materials_desc = QLabel(
        "Upload lecture notes (PDF/DOCX) to provide context for grading and tutoring. "
        "Materials are used by the AI tutor when answering questions."
    )
    materials_desc.setWordWrap(True)
    materials_desc.setStyleSheet("color: #666; font-size: 10pt;")
    materials_layout.addWidget(materials_desc)

    # Materials count label
    materials_count_label = QLabel()
    materials_count_label.setStyleSheet("font-weight: bold; color: #2c3e50; margin: 8px 0;")
    materials_layout.addWidget(materials_count_label)

    # Materials list widget
    materials_list = QListWidget()
    materials_list.setMaximumHeight(150)
    materials_list.setStyleSheet("""
        QListWidget {
            border: 1px solid #bdc3c7;
            border-radius: 4px;
            background-color: #f8f9fa;
        }
        QListWidget::item {
            padding: 8px;
            border-bottom: 1px solid #ecf0f1;
        }
        QListWidget::item:selected {
            background-color: #3498db;
            color: white;
        }
    """)
    materials_layout.addWidget(materials_list)

    # Materials buttons
    materials_btn_layout = QHBoxLayout()

    upload_btn = QPushButton("Upload PDF/DOCX")
    upload_btn.setStyleSheet("""
        QPushButton {
            background-color: #27ae60;
            color: white;
            border: none;
            padding: 6px 12px;
        }
        QPushButton:hover {
            background-color: #229954;
        }
    """)

    preview_btn = QPushButton("Preview")
    preview_btn.setEnabled(False)
    preview_btn.setStyleSheet("""
        QPushButton {
            background-color: #3498db;
            color: white;
            border: none;
            padding: 6px 12px;
        }
        QPushButton:hover {
            background-color: #2980b9;
        }
        QPushButton:disabled {
            background-color: #bdc3c7;
        }
    """)

    delete_btn = QPushButton("Delete")
    delete_btn.setEnabled(False)
    delete_btn.setStyleSheet("""
        QPushButton {
            background-color: #e74c3c;
            color: white;
            border: none;
            padding: 6px 12px;
        }
        QPushButton:hover {
            background-color: #c0392b;
        }
        QPushButton:disabled {
            background-color: #bdc3c7;
        }
    """)

    def load_materials():
        """Load and display materials for this deck"""
        materials_list.clear()
        materials = get_deck_materials(deck_id, include_content=False)

        for mat in materials:
            # Format: "filename.pdf (100 KB, 50 pages, uploaded 2025-01-01)"
            size_kb = mat['file_size'] / 1024
            item_text = f"{mat['original_filename']} ({size_kb:.1f} KB"

            if mat['page_count']:
                item_text += f", {mat['page_count']} pages"
            if mat['word_count']:
                item_text += f", {mat['word_count']} words"

            upload_date = mat['upload_date'][:10]  # Just the date part
            item_text += f", uploaded {upload_date})"

            item = QListWidgetItem(item_text)
            item.setData(256, mat['id'])  # Store material ID in UserRole
            materials_list.addItem(item)

        # Update count label
        if materials:
            materials_count_label.setText(f"📄 {len(materials)} material{'s' if len(materials) != 1 else ''} uploaded")
        else:
            materials_count_label.setText("No materials uploaded yet")

    def upload_material():
        """Handle material upload"""
        file_path, _ = QFileDialog.getOpenFileName(
            tab,
            "Select Learning Material",
            "",
            "PDF and DOCX Files (*.pdf *.docx);;PDF Files (*.pdf);;DOCX Files (*.docx)"
        )

        if not file_path:
            return  # User cancelled

        # Show progress
        tooltip("Parsing file, please wait...")

        # Parse the file
        success, content, metadata = parse_material(file_path)

        if not success:
            QMessageBox.critical(tab, "Upload Failed", f"Failed to parse file:\n\n{content}")
            return

        # Add to database
        success, result = add_material(deck_id, file_path, content, metadata)

        if success:
            tooltip(f"Material uploaded successfully!")
            load_materials()  # Refresh list
        else:
            QMessageBox.warning(tab, "Upload Failed", f"Failed to add material:\n\n{result}")

    def preview_material():
        """Show preview of selected material"""
        current_item = materials_list.currentItem()
        if not current_item:
            return

        material_id = current_item.data(256)
        from .materials_manager import get_material_by_id
        material = get_material_by_id(material_id)

        if not material:
            QMessageBox.warning(tab, "Error", "Material not found")
            return

        # Create preview dialog
        dialog = QDialog(tab)
        dialog.setWindowTitle(f"Preview: {material['original_filename']}")
        dialog.resize(600, 400)

        layout = QVBoxLayout(dialog)

        # Info label
        info_text = f"Type: {material['file_type'].upper()} | "
        if material['page_count']:
            info_text += f"Pages: {material['page_count']} | "
        if material['word_count']:
            info_text += f"Words: {material['word_count']}"

        info_label = QLabel(info_text)
        info_label.setStyleSheet("font-weight: bold; color: #666; padding: 8px;")
        layout.addWidget(info_label)

        # Text browser for content
        browser = QTextBrowser()
        preview_content = get_preview_text(material.get('content_text', ''), 2000)
        browser.setPlainText(preview_content)
        layout.addWidget(browser)

        # Close button
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(dialog.accept)
        layout.addWidget(close_btn)

        dialog.exec()

    def delete_selected_material():
        """Delete the selected material"""
        current_item = materials_list.currentItem()
        if not current_item:
            return

        material_id = current_item.data(256)
        filename = current_item.text().split(' (')[0]  # Extract filename

        # Confirm deletion
        reply = QMessageBox.question(
            tab,
            "Confirm Deletion",
            f"Are you sure you want to delete:\n\n{filename}\n\nThis cannot be undone.",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )

        if reply == QMessageBox.StandardButton.Yes:
            success, error = delete_material(material_id)
            if success:
                tooltip("Material deleted")
                load_materials()  # Refresh list
            else:
                QMessageBox.critical(tab, "Deletion Failed", f"Error: {error}")

    def on_selection_changed():
        """Enable/disable buttons based on selection"""
        has_selection = materials_list.currentItem() is not None
        preview_btn.setEnabled(has_selection)
        delete_btn.setEnabled(has_selection)

    # Connect signals
    upload_btn.clicked.connect(upload_material)
    preview_btn.clicked.connect(preview_material)
    delete_btn.clicked.connect(delete_selected_material)
    materials_list.itemSelectionChanged.connect(on_selection_changed)
    materials_list.itemDoubleClicked.connect(preview_material)

    materials_btn_layout.addWidget(upload_btn)
    materials_btn_layout.addWidget(preview_btn)
    materials_btn_layout.addWidget(delete_btn)
    materials_btn_layout.addStretch()
    materials_layout.addLayout(materials_btn_layout)

    layout.addWidget(materials_group)

    # Load materials on tab creation
    load_materials()

    # Button row
    btn_layout = QHBoxLayout()
    
    save_btn = QPushButton("Save Deck Settings")
    save_btn.setStyleSheet("""
        QPushButton {
            background-color: #3498db;
            color: white;
            border: none;
            padding: 6px 16px;
            font-weight: bold;
        }
        QPushButton:hover {
            background-color: #2980b9;
        }
    """)
    save_btn.setToolTip("Saves learning objectives and rubric context to this deck")
    
    def save_settings():
        # Parse LOs (one per line, skip empty lines)
        lo_text = lo_input.toPlainText()
        los = [line.strip() for line in lo_text.split("\n") if line.strip()]
        
        rubric_text = rubric_input.toPlainText().strip()
        
        success = set_learning_objectives(deck_id, los)
        success = set_rubric_context(deck_id, rubric_text) and success
        
        if success:
            tooltip("Deck settings saved!")
            print(f"[AttendingAI] Saved {len(los)} LOs and rubric for deck {deck_id}")
        else:
            tooltip("Warning: Could not save all settings")
            print(f"[AttendingAI] Warning: Failed to save settings for deck {deck_id}")
    
    save_btn.clicked.connect(save_settings)
    btn_layout.addWidget(save_btn)
    
    reset_btn = QPushButton("Restore Defaults")
    reset_btn.setStyleSheet("""
        QPushButton {
            background-color: #95a5a6;
            color: white;
            border: none;
            padding: 6px 16px;
        }
        QPushButton:hover {
            background-color: #7f8c8d;
        }
    """)
    reset_btn.setToolTip("Resets AttendingAI feedback to its default rubric")
    
    def restore_defaults():
        reset_deck_config(deck_id)
        lo_input.clear()
        rubric_input.clear()
        tooltip("Deck settings reset to defaults")
        print(f"[AttendingAI] Reset deck settings for deck {deck_id}")
    
    reset_btn.clicked.connect(restore_defaults)
    btn_layout.addWidget(reset_btn)
    
    btn_layout.addStretch()
    layout.addLayout(btn_layout)
    
    # Spacer
    layout.addStretch()
    
    print(f"[AttendingAI] Deck settings tab created successfully")
    
    return tab