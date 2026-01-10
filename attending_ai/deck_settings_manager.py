"""
Standalone deck settings manager for AttendingAI
Accessible via Tools menu - allows configuration of learning objectives and custom rubrics
Now includes tree widget selector and Import/Export functionality from Settings Hub
"""

from aqt import mw
from aqt.qt import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
                    QPushButton, QPlainTextEdit, QGroupBox, QMessageBox,
                    QListWidget, QListWidgetItem, QFileDialog, QTextBrowser,
                    QTreeWidget, QTreeWidgetItem, QWidget, QSizePolicy)
from aqt.utils import tooltip, showWarning, showInfo
from .deck_config import (get_learning_objectives, get_rubric_context,
                          set_learning_objectives, set_rubric_context,
                          reset_deck_config)
from .materials_manager import (get_deck_materials, delete_material, add_material)
from .material_parser import parse_material, get_preview_text

def show_deck_settings_manager():
    """Show the standalone deck settings manager dialog"""
    
    dialog = QDialog(mw)
    dialog.setWindowTitle("AttendingAI - Deck Settings Manager")
    dialog.setMinimumWidth(700)
    dialog.setMinimumHeight(600)
    dialog.resize(800, 700)
    
    layout = QVBoxLayout(dialog)
    layout.setSpacing(12)
    layout.setContentsMargins(12, 12, 12, 12)
    
    # Title
    title = QLabel("Configure Learning Objectives & Rubrics")
    title.setStyleSheet("font-weight: bold; font-size: 13pt;")
    layout.addWidget(title)
    
    # COLLAPSIBLE DECK SELECTOR (from Settings Hub)
    deck_selector_widget = QWidget()
    deck_selector_layout = QVBoxLayout(deck_selector_widget)
    deck_selector_layout.setContentsMargins(0, 0, 0, 0)
    deck_selector_layout.setSpacing(8)
    
    # Header button for collapsing
    deck_header_btn = QPushButton("▼ Select Deck")
    try:
        from aqt.qt import Qt
        deck_header_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    except AttributeError:
        from aqt.qt import Qt
        deck_header_btn.setCursor(Qt.PointingHandCursor)
    
    deck_header_btn.setStyleSheet("""
        QPushButton {
            text-align: left;
            padding: 8px;
            background-color: #444444;
            border: 1px solid #bdc3c7;
            color: #3498db;
            font-weight: bold;
            font-size: 11pt;
        }
        QPushButton:hover {
            background-color: #555555;
        }
    """)
    deck_selector_layout.addWidget(deck_header_btn)
    
    # Content widget (collapsible)
    deck_content_widget = QWidget()
    deck_content_layout = QVBoxLayout(deck_content_widget)
    deck_content_layout.setContentsMargins(20, 6, 0, 6)
    deck_content_layout.setSpacing(8)
    
    # Add expand/collapse buttons at top of content
    tree_controls = QHBoxLayout()
    
    expand_all_btn = QPushButton("Expand All")
    expand_all_btn.setStyleSheet("""
        QPushButton {
            background-color: #3498db;
            color: white;
            border: none;
            padding: 4px 8px;
            font-size: 8pt;
            border-radius: 2px;
        }
        QPushButton:hover {
            background-color: #2980b9;
        }
    """)
    
    collapse_all_btn = QPushButton("Collapse All")
    collapse_all_btn.setStyleSheet("""
        QPushButton {
            background-color: #95a5a6;
            color: white;
            border: none;
            padding: 4px 8px;
            font-size: 8pt;
            border-radius: 2px;
        }
        QPushButton:hover {
            background-color: #7f8c8d;
        }
    """)
    
    tree_controls.addWidget(expand_all_btn)
    tree_controls.addWidget(collapse_all_btn)
    tree_controls.addStretch()
    
    deck_content_layout.addLayout(tree_controls)
    
    # Create tree widget for hierarchical deck display
    deck_tree = QTreeWidget()
    deck_tree.setStyleSheet("""
        QTreeWidget {
            background-color: #444444;
            color: white;
            border: 1px solid #bdc3c7;
            font-size: 10pt;
            selection-background-color: #3498db;
        }
        QTreeWidget::item {
            padding: 6px;
            border-bottom: 1px solid #555555;
        }
        QTreeWidget::item:selected {
            background-color: #3498db;
            color: white;
        }
        QTreeWidget::item:hover {
            background-color: #555555;
        }
    """)
    deck_tree.setHeaderLabel("Deck Hierarchy")
    # Set size policy: allow both horizontal and vertical resizing
    try:
        from aqt.qt import Qt
        deck_tree.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
    except AttributeError:
        deck_tree.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)

    # Set explicit scroll bar policy and static height constraints
    # Use static min/max instead of dynamic resizing to prevent scroll bar issues
    try:
        deck_tree.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        deck_tree.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
    except AttributeError:
        # Fallback for older Qt versions
        from aqt.qt import Qt
        deck_tree.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        deck_tree.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)

    # Set static height constraints (no dynamic resizing)
    MAX_DECK_TREE_HEIGHT = 500
    MIN_DECK_TREE_HEIGHT = 200
    deck_tree.setMinimumHeight(MIN_DECK_TREE_HEIGHT)
    deck_tree.setMaximumHeight(MAX_DECK_TREE_HEIGHT)

    # Build hierarchical deck structure
    all_decks = mw.col.decks.all()
    
    # Parse deck names to build hierarchy
    # Anki uses :: separator for subdecks (e.g., "Parent::Child::Grandchild")
    deck_by_name = {}
    for deck in all_decks:
        deck_by_name[deck['name']] = deck
    
    # Helper function to get display name (without parent path)
    def get_display_name(full_name):
        """Get just the deck name without parent path"""
        return full_name.split('::')[-1]
    
    # Helper function to get parent path
    def get_parent_path(full_name):
        """Get parent path if deck is a subdeck"""
        parts = full_name.split('::')
        return '::'.join(parts[:-1]) if len(parts) > 1 else None
    
    # Build parent-child relationship
    parent_children = {}
    root_decks = []
    
    for deck in all_decks:
        deck_name = deck['name']
        parent_path = get_parent_path(deck_name)
        
        if parent_path and parent_path in deck_by_name:
            # Has a parent deck
            parent_deck = deck_by_name[parent_path]
            if parent_deck['id'] not in parent_children:
                parent_children[parent_deck['id']] = []
            parent_children[parent_deck['id']].append(deck)
        else:
            # Root level deck
            root_decks.append(deck)
    
    # Create tree items
    def create_tree_item(deck, parent_item=None):
        display_name = get_display_name(deck['name'])
        item = QTreeWidgetItem(parent_item)
        item.setText(0, display_name)
        item.setData(0, 1, deck['id'])  # Store deck ID in data
        
        # Add children if any
        if deck['id'] in parent_children:
            for child_deck in sorted(parent_children[deck['id']], key=lambda x: get_display_name(x['name'])):
                create_tree_item(child_deck, item)
        
        return item
    
    # Add root decks to tree
    for root_deck in sorted(root_decks, key=lambda x: get_display_name(x['name'])):
        create_tree_item(root_deck, deck_tree)
    
    # Start with all items collapsed for better UX
    deck_tree.collapseAll()
    
    deck_content_layout.addWidget(deck_tree)
    
    # Select current deck if possible
    try:
        current_deck = mw.col.decks.current()
        current_deck_id = current_deck['id']
        
        # Find and select the current deck item
        def find_and_select_item(item, target_id):
            if item.data(0, 1) == target_id:
                deck_tree.setCurrentItem(item)
                # Expand to show selected item
                parent = item.parent()
                while parent:
                    parent.setExpanded(True)
                    parent = parent.parent()
                return True
            for i in range(item.childCount()):
                if find_and_select_item(item.child(i), target_id):
                    return True
            return False
        
        for i in range(deck_tree.topLevelItemCount()):
            if find_and_select_item(deck_tree.topLevelItem(i), current_deck_id):
                break
    except:
        pass

    # Connect expand/collapse buttons (no dynamic resizing - use static height)
    expand_all_btn.clicked.connect(deck_tree.expandAll)
    collapse_all_btn.clicked.connect(deck_tree.collapseAll)

    # Initially visible
    deck_content_widget.setVisible(True)
    deck_selector_layout.addWidget(deck_content_widget)
    
    # Toggle function for collapsing
    def toggle_deck_selector():
        is_visible = deck_content_widget.isVisible()
        deck_content_widget.setVisible(not is_visible)
        
        text = deck_header_btn.text()
        if text.startswith("▼ "):
            deck_header_btn.setText("▶ " + text[2:])
        else:
            deck_header_btn.setText("▼ " + text[2:])
    
    deck_header_btn.clicked.connect(toggle_deck_selector)
    
    layout.addWidget(deck_selector_widget)
    
    # Selected Deck Display
    selected_deck_label = QLabel("Selected: None")
    selected_deck_label.setStyleSheet("""
        color: #3498db;
        font-weight: bold;
        font-size: 10pt;
        padding: 8px;
        background-color: #444444;
        border: 1px solid #bdc3c7;
        border-radius: 3px;
    """)
    layout.addWidget(selected_deck_label)
    
    # Learning Objectives section (collapsible)
    lo_widget = QWidget()
    lo_widget_layout = QVBoxLayout(lo_widget)
    lo_widget_layout.setContentsMargins(0, 0, 0, 0)
    lo_widget_layout.setSpacing(8)
    
    # Header button for collapsing
    lo_header_btn = QPushButton("▶ Learning Objectives (Optional)")
    try:
        from aqt.qt import Qt
        lo_header_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    except AttributeError:
        from aqt.qt import Qt
        lo_header_btn.setCursor(Qt.PointingHandCursor)
    
    lo_header_btn.setStyleSheet("""
        QPushButton {
            text-align: left;
            padding: 8px;
            background-color: #444444;
            border: 1px solid #bdc3c7;
            color: #3498db;
            font-weight: bold;
            font-size: 11pt;
        }
        QPushButton:hover {
            background-color: #555555;
        }
    """)
    lo_widget_layout.addWidget(lo_header_btn)
    
    # Content widget (collapsible)
    lo_content_widget = QWidget()
    lo_content_layout = QVBoxLayout(lo_content_widget)
    lo_content_layout.setContentsMargins(20, 6, 0, 6)
    lo_content_layout.setSpacing(8)
    
    lo_desc = QLabel(
        "Enter one learning objective per line. These guide how AttendingAI "
        "interprets answers and tailors feedback to your course material."
    )
    lo_desc.setWordWrap(True)
    lo_desc.setStyleSheet("color: #666; font-size: 10pt;")
    lo_content_layout.addWidget(lo_desc)
    
    lo_input = QPlainTextEdit()
    lo_input.setPlaceholderText(
        "Enter learning objectives (one per line)…\n\n"
        "Example:\n"
        "Describe the mechanisms that regulate resting membrane potential\n"
        "Differentiate between sympathetic and parasympathetic control"
    )
    lo_input.setMinimumHeight(120)
    lo_content_layout.addWidget(lo_input)
    
    lo_content_widget.setVisible(False)
    lo_widget_layout.addWidget(lo_content_widget)
    
    # Toggle function for collapsing
    def toggle_lo_section():
        is_visible = lo_content_widget.isVisible()
        lo_content_widget.setVisible(not is_visible)
        
        text = lo_header_btn.text()
        if text.startswith("▼ "):
            lo_header_btn.setText("▶ " + text[2:])
        else:
            lo_header_btn.setText("▼ " + text[2:])
    
    lo_header_btn.clicked.connect(toggle_lo_section)
    layout.addWidget(lo_widget)
    
    # Custom Rubric Context section (collapsible)
    rubric_widget = QWidget()
    rubric_widget_layout = QVBoxLayout(rubric_widget)
    rubric_widget_layout.setContentsMargins(0, 0, 0, 0)
    rubric_widget_layout.setSpacing(8)
    
    # Header button for collapsing
    rubric_header_btn = QPushButton("▶ Custom Rubric Context (Optional)")
    try:
        from aqt.qt import Qt
        rubric_header_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    except AttributeError:
        from aqt.qt import Qt
        rubric_header_btn.setCursor(Qt.PointingHandCursor)
    
    rubric_header_btn.setStyleSheet("""
        QPushButton {
            text-align: left;
            padding: 8px;
            background-color: #444444;
            border: 1px solid #bdc3c7;
            color: #3498db;
            font-weight: bold;
            font-size: 11pt;
        }
        QPushButton:hover {
            background-color: #555555;
        }
    """)
    rubric_widget_layout.addWidget(rubric_header_btn)
    
    # Content widget (collapsible)
    rubric_content_widget = QWidget()
    rubric_content_layout = QVBoxLayout(rubric_content_widget)
    rubric_content_layout.setContentsMargins(20, 6, 0, 6)
    rubric_content_layout.setSpacing(8)
    
    rubric_desc = QLabel(
        "Define how AttendingAI should evaluate answers for this deck. "
        "Describe your grading priorities or expectations."
    )
    rubric_desc.setWordWrap(True)
    rubric_desc.setStyleSheet("color: #666; font-size: 10pt;")
    rubric_content_layout.addWidget(rubric_desc)
    
    rubric_input = QPlainTextEdit()
    rubric_input.setPlaceholderText(
        "Define custom grading context…\n\n"
        "Example:\n"
        "Focus on clinical prioritization over memorization.\n"
        "Patient safety concerns should be flagged immediately.\n"
        "Emphasize mechanism of action over facts."
    )
    rubric_input.setMinimumHeight(100)
    rubric_content_layout.addWidget(rubric_input)
    
    rubric_content_widget.setVisible(False)
    rubric_widget_layout.addWidget(rubric_content_widget)
    
    # Toggle function for collapsing
    def toggle_rubric_section():
        is_visible = rubric_content_widget.isVisible()
        rubric_content_widget.setVisible(not is_visible)
        
        text = rubric_header_btn.text()
        if text.startswith("▼ "):
            rubric_header_btn.setText("▶ " + text[2:])
        else:
            rubric_header_btn.setText("▼ " + text[2:])
    
    rubric_header_btn.clicked.connect(toggle_rubric_section)
    layout.addWidget(rubric_widget)

    # Materials section (collapsible)
    materials_widget = QWidget()
    materials_widget_layout = QVBoxLayout(materials_widget)
    materials_widget_layout.setContentsMargins(0, 0, 0, 0)
    materials_widget_layout.setSpacing(8)
    
    # Header button for collapsing
    materials_header_btn = QPushButton("▶ Learning Materials (Optional)")
    try:
        from aqt.qt import Qt
        materials_header_btn.setCursor(Qt.CursorShape.PointingHandCursor)
    except AttributeError:
        from aqt.qt import Qt
        materials_header_btn.setCursor(Qt.PointingHandCursor)
    
    materials_header_btn.setStyleSheet("""
        QPushButton {
            text-align: left;
            padding: 8px;
            background-color: #444444;
            border: 1px solid #bdc3c7;
            color: #3498db;
            font-weight: bold;
            font-size: 11pt;
        }
        QPushButton:hover {
            background-color: #555555;
        }
    """)
    materials_widget_layout.addWidget(materials_header_btn)
    
    # Content widget (collapsible)
    materials_content_widget = QWidget()
    materials_content_layout = QVBoxLayout(materials_content_widget)
    materials_content_layout.setContentsMargins(20, 6, 0, 6)
    materials_content_layout.setSpacing(8)

    materials_desc = QLabel(
        "Upload lecture notes (PDF/DOCX) to provide context for grading and tutoring."
    )
    materials_desc.setWordWrap(True)
    materials_desc.setStyleSheet("color: #666; font-size: 10pt;")
    materials_content_layout.addWidget(materials_desc)

    # Materials count label (brighter color)
    materials_count_label = QLabel()
    materials_count_label.setStyleSheet("font-weight: bold; color: #27ae60; margin: 2px 0;")
    materials_content_layout.addWidget(materials_count_label)

    # Materials list widget
    materials_list = QListWidget()
    materials_list.setMaximumHeight(120)
    materials_list.setStyleSheet("""
        QListWidget {
            border: 1px solid #bdc3c7;
            border-radius: 4px;
            background-color: #444444;
            color: white;
        }
        QListWidget::item {
            padding: 6px;
            border-bottom: 1px solid #555555;
        }
        QListWidget::item:selected {
            background-color: #3498db;
            color: white;
        }
    """)
    materials_content_layout.addWidget(materials_list)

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

    delete_mat_btn = QPushButton("Delete")
    delete_mat_btn.setEnabled(False)
    delete_mat_btn.setStyleSheet("""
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

    materials_btn_layout.addWidget(upload_btn)
    materials_btn_layout.addWidget(preview_btn)
    materials_btn_layout.addWidget(delete_mat_btn)
    materials_btn_layout.addStretch()
    materials_content_layout.addLayout(materials_btn_layout)

    # RAG status + compute embeddings row
    rag_status_label = QLabel()
    rag_status_label.setWordWrap(True)
    rag_status_label.setStyleSheet("color: #f1c40f; font-size: 9pt;")

    compute_embeddings_btn = QPushButton("Compute Embeddings (RAG)")
    compute_embeddings_btn.setStyleSheet("""
        QPushButton {
            background-color: #3498db;
            color: white;
            border: none;
            padding: 6px 12px;
            font-weight: bold;
        }
        QPushButton:hover {
            background-color: #2980b9;
        }
        QPushButton:disabled {
            background-color: #7f8c8d;
        }
    """)

    rag_layout = QHBoxLayout()
    rag_layout.addWidget(compute_embeddings_btn)
    rag_layout.addWidget(rag_status_label)
    rag_layout.addStretch()
    materials_content_layout.addLayout(rag_layout)
    
    materials_content_widget.setVisible(False)
    materials_widget_layout.addWidget(materials_content_widget)
    
    # Toggle function for collapsing
    def toggle_materials_section():
        is_visible = materials_content_widget.isVisible()
        materials_content_widget.setVisible(not is_visible)
        
        text = materials_header_btn.text()
        if text.startswith("▼ "):
            materials_header_btn.setText("▶ " + text[2:])
        else:
            materials_header_btn.setText("▼ " + text[2:])
    
    materials_header_btn.clicked.connect(toggle_materials_section)
    layout.addWidget(materials_widget)

    # Materials functions
    def load_materials():
        """Load and display materials for current deck"""
        materials_list.clear()
        current_item = deck_tree.currentItem()
        if not current_item:
            return
        
        deck_id = current_item.data(0, 1)
        if not deck_id:
            return

        materials = get_deck_materials(deck_id, include_content=False)

        for mat in materials:
            size_kb = mat['file_size'] / 1024
            item_text = f"{mat['original_filename']} ({size_kb:.1f} KB"

            if mat['page_count']:
                item_text += f", {mat['page_count']} pages"
            if mat['word_count']:
                item_text += f", {mat['word_count']} words"

            upload_date = mat['upload_date'][:10]
            item_text += f", uploaded {upload_date})"

            item = QListWidgetItem(item_text)
            item.setData(256, mat['id'])  # Store material ID
            materials_list.addItem(item)

        # Update count label
        if materials:
            materials_count_label.setText(f"📄 {len(materials)} material{'s' if len(materials) != 1 else ''} uploaded")
        else:
            materials_count_label.setText("No materials uploaded yet")

        refresh_rag_status()

    def upload_material():
        """Handle material upload"""
        current_item = deck_tree.currentItem()
        if not current_item:
            showWarning("Please select a deck")
            return
        
        deck_id = current_item.data(0, 1)
        if not deck_id:
            showWarning("Please select a deck")
            return

        file_path, _ = QFileDialog.getOpenFileName(
            dialog,
            "Select Learning Material",
            "",
            "PDF and DOCX Files (*.pdf *.docx);;PDF Files (*.pdf);;DOCX Files (*.docx)"
        )

        if not file_path:
            return  # User cancelled

        tooltip("Parsing file, please wait...")

        # Parse the file
        success, content, metadata = parse_material(file_path)

        if not success:
            QMessageBox.critical(dialog, "Upload Failed", f"Failed to parse file:\n\n{content}")
            return

        # Add to database
        success, result = add_material(deck_id, file_path, content, metadata)

        if success:
            tooltip(f"Material uploaded successfully!")
            load_materials()  # Refresh list
        else:
            QMessageBox.warning(dialog, "Upload Failed", f"Failed to add material:\n\n{result}")

    def preview_material():
        """Show preview of selected material"""
        current_item = materials_list.currentItem()
        if not current_item:
            return

        material_id = current_item.data(256)
        from .materials_manager import get_material_by_id
        material = get_material_by_id(material_id)

        if not material:
            QMessageBox.warning(dialog, "Error", "Material not found")
            return

        # Create preview dialog
        preview_dialog = QDialog(dialog)
        preview_dialog.setWindowTitle(f"Preview: {material['original_filename']}")
        preview_dialog.resize(600, 400)

        preview_layout = QVBoxLayout(preview_dialog)

        # Info label
        info_text = f"Type: {material['file_type'].upper()} | "
        if material['page_count']:
            info_text += f"Pages: {material['page_count']} | "
        if material['word_count']:
            info_text += f"Words: {material['word_count']}"

        info_label = QLabel(info_text)
        info_label.setStyleSheet("font-weight: bold; color: #666; padding: 8px;")
        preview_layout.addWidget(info_label)

        # Text browser for content (with fixed styling)
        browser = QTextBrowser()
        browser.setStyleSheet("background-color: #444444; color: white;")
        preview_content = get_preview_text(material.get('content_text', ''), 2000)
        browser.setPlainText(preview_content)
        preview_layout.addWidget(browser)

        # Close button
        close_preview_btn = QPushButton("Close")
        close_preview_btn.clicked.connect(preview_dialog.accept)
        preview_layout.addWidget(close_preview_btn)

        preview_dialog.exec()

    def delete_selected_material():
        """Delete the selected material"""
        current_item = materials_list.currentItem()
        if not current_item:
            return

        material_id = current_item.data(256)
        filename = current_item.text().split(' (')[0]

        # Confirm deletion
        reply = QMessageBox.question(
            dialog,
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
                QMessageBox.critical(dialog, "Deletion Failed", f"Error: {error}")

    def on_material_selection_changed():
        """Enable/disable buttons based on selection"""
        has_selection = materials_list.currentItem() is not None
        preview_btn.setEnabled(has_selection)
        delete_mat_btn.setEnabled(has_selection)

    def refresh_rag_status():
        """Update RAG availability and button state"""
        try:
            from sentence_transformers import SentenceTransformer  # noqa: F401
            compute_embeddings_btn.setEnabled(True)
            rag_status_label.setText("Neural RAG available via sentence-transformers. Compute embeddings to enable semantic retrieval.")
            rag_status_label.setStyleSheet("color: #27ae60; font-size: 9pt;")
        except ImportError as e:
            compute_embeddings_btn.setEnabled(False)
            rag_status_label.setText(f"Neural RAG not installed ({e}). TF-IDF fallback will be used.")
            rag_status_label.setStyleSheet("color: #e67e22; font-size: 9pt;")

    def compute_embeddings_for_selected_deck():
        """Compute embeddings for all materials in the selected deck"""
        current_item = deck_tree.currentItem()
        if not current_item:
            showWarning("Please select a deck first")
            return

        deck_id = current_item.data(0, 1)
        if not deck_id:
            showWarning("Please select a deck first")
            return

        materials = get_deck_materials(deck_id, include_content=False)
        if not materials:
            showWarning("No materials to embed. Upload PDF/DOCX first.")
            return

        try:
            from .materials_manager import compute_embeddings_for_material
        except Exception as e:
            showWarning(f"Neural RAG is not available: {e}")
            return

        tooltip("Computing embeddings... this may take a minute")

        successes = 0
        total_chunks = 0
        failures = []

        for mat in materials:
            ok, chunks = compute_embeddings_for_material(mat['id'])
            if ok:
                successes += 1
                total_chunks += chunks
            else:
                failures.append(mat.get('original_filename', f"ID {mat['id']}"))

        if successes:
            showInfo(f"Computed embeddings for {successes}/{len(materials)} material(s).\nChunks indexed: {total_chunks}.")
            print(f"[AttendingAI] Computed embeddings for deck {deck_id}: {successes}/{len(materials)} materials, {total_chunks} chunks.")
        else:
            showWarning("Embeddings were not computed. Check that FastEmbed and ONNX Runtime are installed.")

        if failures:
            print(f"[AttendingAI] Embedding failures: {', '.join(failures)}")
            showWarning(f"Failed to embed: {', '.join(failures)}")

        refresh_rag_status()

    # Connect materials signals
    upload_btn.clicked.connect(upload_material)
    preview_btn.clicked.connect(preview_material)
    delete_mat_btn.clicked.connect(delete_selected_material)
    compute_embeddings_btn.clicked.connect(compute_embeddings_for_selected_deck)
    materials_list.itemSelectionChanged.connect(on_material_selection_changed)
    materials_list.itemDoubleClicked.connect(preview_material)

    # Load initial values
    def load_deck_settings():
        """Load settings for selected deck"""
        current_item = deck_tree.currentItem()
        if current_item:
            deck_id = current_item.data(0, 1)
            deck_name = current_item.text(0)
            
            # Update selected deck label
            selected_deck_label.setText(f"Selected: {deck_name}")
            
            los = get_learning_objectives(deck_id)
            rubric = get_rubric_context(deck_id)
            lo_input.setPlainText("\n".join(los) if los else "")
            rubric_input.setPlainText(rubric if rubric else "")
            
            # Load materials for this deck
            load_materials()
            
            print(f"[AttendingAI] Loaded settings for deck {deck_id}")
        else:
            selected_deck_label.setText("Selected: None")
            lo_input.clear()
            rubric_input.clear()
            materials_list.clear()
            materials_count_label.setText("No materials uploaded yet")
    
    def save_settings():
        """Save settings for selected deck"""
        current_item = deck_tree.currentItem()
        if not current_item:
            showWarning("Please select a deck first")
            return
        
        deck_id = current_item.data(0, 1)
        if not deck_id:
            showWarning("Please select a deck first")
            return
        
        # Parse LOs
        lo_text = lo_input.toPlainText()
        los = [line.strip() for line in lo_text.split("\n") if line.strip()]
        
        # Get rubric
        rubric_text = rubric_input.toPlainText().strip()
        
        # Save
        set_learning_objectives(deck_id, los)
        set_rubric_context(deck_id, rubric_text)
        
        deck_name = current_item.text(0)
        tooltip(f"Saved settings for '{deck_name}'")
        print(f"[AttendingAI] Saved {len(los)} LOs and rubric for deck {deck_id}")
    
    def reset_settings():
        """Reset settings to defaults"""
        current_item = deck_tree.currentItem()
        if not current_item:
            return
        
        deck_id = current_item.data(0, 1)
        if not deck_id:
            return
        
        response = QMessageBox.question(
            dialog,
            "Reset Settings?",
            "This will clear all learning objectives and custom rubric for this deck. Continue?",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if response == QMessageBox.Yes:
            reset_deck_config(deck_id)
            lo_input.clear()
            rubric_input.clear()
            tooltip("Settings reset to defaults")
            print(f"[AttendingAI] Reset settings for deck {deck_id}")
    
    # Connect signals
    deck_tree.currentItemChanged.connect(load_deck_settings)
    save_btn = QPushButton("Save Deck Settings")
    save_btn.setStyleSheet("""
        QPushButton {
            background-color: #3498db;
            color: white;
            border: none;
            padding: 8px 20px;
            font-weight: bold;
        }
        QPushButton:hover {
            background-color: #2980b9;
        }
    """)
    save_btn.clicked.connect(save_settings)
    
    reset_btn = QPushButton("Reset to Defaults")
    reset_btn.setStyleSheet("""
        QPushButton {
            background-color: #95a5a6;
            color: white;
            border: none;
            padding: 8px 20px;
        }
        QPushButton:hover {
            background-color: #7f8c8d;
        }
    """)
    reset_btn.clicked.connect(reset_settings)
    
    # Import/Export button
    import_export_btn = QPushButton("Import/Export Deck Settings...")
    import_export_btn.setStyleSheet("""
        QPushButton {
            background-color: #27ae60;
            color: white;
            border: none;
            padding: 8px 20px;
        }
        QPushButton:hover {
            background-color: #229954;
        }
    """)
    
    def open_import_export():
        try:
            from .deck_config_import_export import show_export_import_dialog
            show_export_import_dialog(mw)
        except Exception as e:
            showInfo(f"Could not open import/export dialog: {e}")
    
    import_export_btn.clicked.connect(open_import_export)
    
    close_btn = QPushButton("Close")
    close_btn.setStyleSheet("""
        QPushButton {
            background-color: #ecf0f1;
            color: #333;
            border: 1px solid #bdc3c7;
            padding: 8px 20px;
        }
        QPushButton:hover {
            background-color: #d5dbdb;
        }
    """)
    
    # Button row
    btn_layout = QHBoxLayout()
    btn_layout.addWidget(save_btn)
    btn_layout.addWidget(reset_btn)
    btn_layout.addWidget(import_export_btn)
    btn_layout.addStretch()
    btn_layout.addWidget(close_btn)
    layout.addLayout(btn_layout)
    
    # Spacer
    layout.addStretch()

    # Load initial settings
    load_deck_settings()
    
    # Connect close button
    close_btn.clicked.connect(dialog.close)
    
    # Show dialog
    dialog.exec()

def add_deck_settings_menu():
    """Add deck settings option to Tools menu"""
    from aqt.qt import QAction, qconnect
    
    action = QAction("AttendingAI Deck Settings", mw)
    qconnect(action.triggered, show_deck_settings_manager)
    mw.form.menuTools.addAction(action)
