"""
Reorganized Settings Hub for AttendingAI
New simplified structure with collapsible sections

SAVE AS: settings_hub.py (replaces your existing settings_hub.py)
"""

import os
from pathlib import Path
from aqt import mw
from aqt.qt import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, 
                    QPushButton, QComboBox, QPlainTextEdit, QGroupBox, QMessageBox, 
                    QTextEdit, QWidget, QCheckBox, QScrollArea, QTabWidget)
from aqt.utils import showInfo, tooltip


class AttendingAISettingsHub(QDialog):
    """Reorganized centralized settings dialog"""
    
    def __init__(self, parent=None):
        super().__init__(parent)

        # M3: Migrate old multimodal settings to Features Tab (one-time)
        from .grouped_feature_toggles import migrate_multimodal_settings_from_config
        migrate_multimodal_settings_from_config()

        self.setWindowTitle("AttendingAI Settings")
        self.setMinimumWidth(600)
        self.setMinimumHeight(300)
        self.resize(800, 700)
        self.setStyleSheet("background-color: #333333;")
        
        layout = QVBoxLayout(self)
        
        # Title
        title = QLabel("AttendingAI Settings")
        title.setStyleSheet("font-weight: bold; font-size: 14pt; color: white;")
        layout.addWidget(title)
        
        # ADDED: Wrap tabs in scroll area
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("""
            QScrollArea {
                border: none;
                background-color: transparent;
            }
        """)
        
        scroll_widget = QWidget()
        scroll_layout = QVBoxLayout(scroll_widget)
        scroll_layout.setContentsMargins(0, 0, 0, 0)
        
        # Tab widget - REORGANIZED ORDER
        tabs = QTabWidget()
        tabs.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #555; }
            QTabBar::tab { background-color: #444; color: white; padding: 5px 15px; }
            QTabBar::tab:selected { background-color: #3498db; }
        """)
        
        # NEW ORDER: Features → UI Mode → Feedback Tone → Statistics → Field Mapping → Keyboard Shortcuts → Diagnostics → LLM Config
        # Note: Deck Settings tab removed - now available in Tools → AttendingAI Deck Settings
        tabs.addTab(self._create_features_tab(), "Features")
        tabs.addTab(self._create_ui_mode_tab(), "UI Mode")
        tabs.addTab(self._create_feedback_tone_tab(), "Feedback Tone")
        tabs.addTab(self._create_statistics_tab(), "Statistics")
        tabs.addTab(self._create_tutor_analytics_tab(), "Tutor Analytics")
        tabs.addTab(self._create_field_configuration_tab(), "Field Mapping")
        tabs.addTab(self._create_shortcuts_tab(), "Keyboard Shortcuts")
        tabs.addTab(self._create_diagnostics_tab(), "Diagnostics")
        tabs.addTab(self._create_llm_config_tab(), "LLM Config")
        
        scroll_layout.addWidget(tabs)
        scroll.setWidget(scroll_widget)
        layout.addWidget(scroll)
        
        # Close button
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
        close_btn.clicked.connect(self.close)
        layout.addWidget(close_btn)
    
    def _create_features_tab(self):
        """Create reorganized features tab with collapsible sections"""
        try:
            from .reorganized_features_ui import create_reorganized_features_tab
            return create_reorganized_features_tab(self)
        except ImportError as e:
            # Fallback with better error message
            print(f"[AttendingAI] Failed to load features tab: {e}")
            import traceback
            traceback.print_exc()
            
            tab = QWidget()
            layout = QVBoxLayout(tab)
            error_label = QLabel(
                "Feature toggles module not found.\n\n"
                f"Error: {str(e)}\n\n"
                "Check the Anki console for details."
            )
            error_label.setWordWrap(True)
            error_label.setStyleSheet("color: #e74c3c; padding: 20px;")
            layout.addWidget(error_label)
            return tab
    
    def _create_ui_mode_tab(self):
        """Create UI mode selection tab with auto-save"""
        from .ui_modes import (load_ui_mode, save_ui_mode, load_auto_flip_setting, 
                              save_auto_flip_setting, get_ui_mode_descriptions)
        
        tab = QWidget()
        tab.setStyleSheet("color: white;")
        layout = QVBoxLayout(tab)
        
        # Title
        title = QLabel("UI Mode Selection")
        title.setStyleSheet("font-weight: bold; font-size: 12pt;")
        layout.addWidget(title)
        
        desc = QLabel(
            "Choose how AttendingAI displays the assessment interface. "
            "Settings are saved automatically."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #aaa; padding-bottom: 20px;")
        layout.addWidget(desc)
        
        # UI Mode selection
        mode_label = QLabel("Select UI Mode:")
        mode_label.setStyleSheet("font-weight: bold; font-size: 11pt;")
        layout.addWidget(mode_label)
        
        mode_descriptions = get_ui_mode_descriptions()
        current_mode = load_ui_mode()
        
        # Radio buttons for each mode
        from aqt.qt import QRadioButton, QButtonGroup
        mode_group = QButtonGroup()
        
        mode_buttons = {}
        for mode_key, mode_info in mode_descriptions.items():
            radio = QRadioButton(mode_info['name'])
            radio.setStyleSheet("font-size: 10pt; padding: 4px;")
            if mode_key == current_mode:
                radio.setChecked(True)
            
            mode_group.addButton(radio)
            mode_buttons[mode_key] = radio
            layout.addWidget(radio)
            
            # Add description
            desc_label = QLabel(mode_info['description'])
            desc_label.setWordWrap(True)
            desc_label.setStyleSheet("color: #ccc; font-size: 9pt; padding-left: 20px; margin-bottom: 8px;")
            layout.addWidget(desc_label)
        
        # Auto-flip setting
        layout.addWidget(QLabel(""))  # Spacer
        
        auto_flip_label = QLabel("Auto-Flip Setting:")
        auto_flip_label.setStyleSheet("font-weight: bold; font-size: 11pt;")
        layout.addWidget(auto_flip_label)
        
        auto_flip_checkbox = QCheckBox("Automatically flip to card back when AI feedback is displayed")
        auto_flip_checkbox.setStyleSheet("font-size: 10pt; padding: 4px;")
        auto_flip_checkbox.setChecked(load_auto_flip_setting())
        
        auto_flip_desc = QLabel(
            "When enabled, AttendingAI will automatically flip the card to show the answer "
            "side when feedback is displayed. This ensures you can immediately compare "
            "your response with the official answer."
        )
        auto_flip_desc.setWordWrap(True)
        auto_flip_desc.setStyleSheet("color: #ccc; font-size: 9pt; padding-left: 20px; margin-bottom: 8px;")
        
        layout.addWidget(auto_flip_checkbox)
        layout.addWidget(auto_flip_desc)
        
        # AUTO-SAVE: Connect signals to save functions
        def on_mode_change():
            # Find selected mode
            selected_mode = None
            for mode_key, button in mode_buttons.items():
                if button.isChecked():
                    selected_mode = mode_key
                    break
            
            if selected_mode and save_ui_mode(selected_mode):
                tooltip("✓ UI Mode saved", period=1000)
        
        def on_flip_change(state):
            # Qt checkbox states: 0 = Unchecked, 2 = Checked
            is_checked = (state == 2)
            
            if save_auto_flip_setting(is_checked):
                tooltip("✓ Auto-flip saved", period=1000)
        
        # Connect all radio buttons
        for button in mode_buttons.values():
            button.toggled.connect(lambda checked: on_mode_change() if checked else None)
        
        auto_flip_checkbox.stateChanged.connect(on_flip_change)
        
        layout.addStretch()
        
        return tab
    
    def _create_feedback_tone_tab(self):
        """Create feedback tone tab with custom tone support"""
        from .tones import (load_tone_preference, save_tone_preference,
                           get_all_tones, save_custom_tone, delete_custom_tone,
                           get_tone_names, get_tone_descriptions)
    
        tab = QWidget()
        tab.setStyleSheet("color: white;")
        layout = QVBoxLayout(tab)
    
        # Title
        title = QLabel("Feedback Tone")
        title.setStyleSheet("font-weight: bold; font-size: 12pt;")
        layout.addWidget(title)
    
        desc = QLabel(
            "Choose how AttendingAI delivers feedback, or create your own custom tone."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #aaa; padding-bottom: 12px;")
        layout.addWidget(desc)
    
        # Tone selection
        tone_label = QLabel("Select Tone:")
        tone_label.setStyleSheet("font-weight: bold; font-size: 11pt;")
        layout.addWidget(tone_label)
    
        tone_names = get_tone_names()
        tone_descriptions = get_tone_descriptions()
        current_tone = load_tone_preference()
    
        tone_combo = QComboBox()
        tone_combo.setStyleSheet("""
            QComboBox {
                background-color: #444;
                color: white;
                border: 1px solid #555;
                padding: 8px;
                font-size: 10pt;
            }
            QComboBox::drop-down {
                border: none;
            }
            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 5px solid white;
            }
        """)
    
        # Description area
        desc_label = QLabel()
        desc_label.setWordWrap(True)
        desc_label.setStyleSheet("""
            color: #aaa;
            font-style: italic;
            padding: 15px 10px;
            background-color: #2a2a2a;
            border-left: 3px solid #3498db;
            margin-top: 10px;
        """)
    
        def refresh_tone_list():
            """Refresh the tone dropdown"""
            tone_combo.blockSignals(True)  # Prevent triggering change events during refresh
            tone_combo.clear()
            tone_names = get_tone_names()
            current = load_tone_preference()
        
            # Add all existing tones
            for tone_key, tone_name in tone_names.items():
                # Add star emoji for custom tones
                if get_all_tones()[tone_key].get("custom"):
                    display_name = f"🌟 {tone_name}"
                else:
                    display_name = tone_name
                tone_combo.addItem(display_name, tone_key)
                if tone_key == current:
                    tone_combo.setCurrentIndex(tone_combo.count() - 1)
        
            # Add separator and "Create Custom Tone..." option
            tone_combo.insertSeparator(tone_combo.count())
            tone_combo.addItem("➕ Create Custom Tone...", "__create_new__")
        
            tone_combo.blockSignals(False)
    
        refresh_tone_list()
        layout.addWidget(tone_combo)
    
        layout.addWidget(desc_label)
    
        # Edit/Delete buttons for custom tones (initially hidden)
        edit_delete_layout = QHBoxLayout()
        
        edit_btn = QPushButton("✏️ Edit Custom Tone")
        edit_btn.setStyleSheet("""
            QPushButton {
                background-color: #f39c12;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
                font-size: 10pt;
            }
            QPushButton:hover {
                background-color: #e67e22;
            }
        """)
        edit_btn.setToolTip("Edit the selected custom tone's name and instructions")
        
        delete_btn = QPushButton("🗑️ Delete Custom Tone")
        delete_btn.setStyleSheet("""
            QPushButton {
                background-color: #e74c3c;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
                font-size: 10pt;
            }
            QPushButton:hover {
                background-color: #c0392b;
            }
        """)
        delete_btn.setToolTip("Permanently delete the selected custom tone")
        
        edit_delete_layout.addWidget(edit_btn)
        edit_delete_layout.addWidget(delete_btn)
        edit_delete_layout.addStretch()
        
        # Initially hidden
        edit_btn.setVisible(False)
        delete_btn.setVisible(False)
        
        layout.addLayout(edit_delete_layout)
    
        # Track which tone we're editing (None means creating new)
        editing_tone_key = [None]  # Use list to allow modification in nested function
    
        # CUSTOM TONE SECTION (Initially Hidden)
        custom_group = QGroupBox("Create Custom Tone")
        custom_group.setStyleSheet("""
            QGroupBox {
                color: white;
                font-weight: bold;
                border: 2px solid #555;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
        """)
        custom_layout = QVBoxLayout(custom_group)
    
        custom_desc = QLabel(
            "Create your own feedback tone by writing a custom prompt. "
            "This will be used to guide how the AI evaluates and provides feedback.\n\n"
            "Example: 'You are Dr. Chen, a demanding but fair professor. Focus on clinical reasoning...'"
        )
        custom_desc.setWordWrap(True)
        custom_desc.setStyleSheet("color: #aaa; font-size: 9pt;")
        custom_layout.addWidget(custom_desc)
    
        # Custom tone name
        name_layout = QHBoxLayout()
        name_label = QLabel("Tone Name:")
        name_label.setStyleSheet("color: white; min-width: 80px;")
        custom_name_input = QLineEdit()
        custom_name_input.setPlaceholderText("e.g., 'Dr. Smith Style' or 'Harsh But Fair'")
        custom_name_input.setStyleSheet("""
            QLineEdit {
                background-color: #444;
                color: white;
                border: 1px solid #555;
                padding: 6px;
                border-radius: 3px;
            }
        """)
        name_layout.addWidget(name_label)
        name_layout.addWidget(custom_name_input)
        custom_layout.addLayout(name_layout)
    
        # Custom prompt
        prompt_label = QLabel("Custom Prompt:")
        prompt_label.setStyleSheet("color: white; margin-top: 8px;")
        custom_layout.addWidget(prompt_label)
    
        custom_prompt_input = QPlainTextEdit()
        custom_prompt_input.setPlaceholderText(
            "Example:\n\n"
            "You are Dr. Sarah Chen, a no-nonsense cardiology professor. "
            "Be direct and clinical in your feedback. Focus on clinical reasoning "
            "and patient safety. Use phrases like 'In clinical practice...' and "
            "'This is critical because...' Push students to think like physicians, "
            "not memorize facts. Be tough but fair."
        )
        custom_prompt_input.setStyleSheet("""
            QPlainTextEdit {
                background-color: #444;
                color: white;
                border: 1px solid #555;
                padding: 6px;
                font-family: 'Courier New', monospace;
                border-radius: 3px;
            }
        """)
        custom_prompt_input.setMinimumHeight(120)
        custom_layout.addWidget(custom_prompt_input)
    
        # Buttons
        btn_layout = QHBoxLayout()
    
        save_custom_btn = QPushButton("💾 Save Custom Tone")
        save_custom_btn.setStyleSheet("""
            QPushButton {
                background-color: #27ae60;
                color: white;
                border: none;
                padding: 8px 16px;
                font-weight: bold;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #229954;
            }
        """)
    
        cancel_custom_btn = QPushButton("✖ Cancel")
        cancel_custom_btn.setStyleSheet("""
            QPushButton {
                background-color: #95a5a6;
                color: white;
                border: none;
                padding: 8px 16px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #7f8c8d;
            }
        """)
        
        def edit_custom():
            """Edit the selected custom tone"""
            tone_key = tone_combo.currentData()
            if not tone_key or not tone_key.startswith("custom_"):
                return
            
            tone_data = get_all_tones()[tone_key]
            custom_name_input.setText(tone_data["name"])
            custom_prompt_input.setPlainText(tone_data["rubric_prefix"])
            editing_tone_key[0] = tone_key
            custom_group.setVisible(True)
            desc_label.setVisible(False)
            custom_name_input.setFocus()
    
        def save_custom():
            name = custom_name_input.text().strip()
            prompt = custom_prompt_input.toPlainText().strip()
            
            if not name:
                showInfo("Please enter a tone name")
                return
        
            if not prompt:
                showInfo("Please enter a custom prompt")
                return
            
            # Determine tone ID
            if editing_tone_key[0]:
                # Editing existing tone - keep same ID
                tone_id = editing_tone_key[0]
            else:
                # Creating new tone - generate ID from name
                tone_id = "custom_" + name.lower().replace(" ", "_").replace("'", "").replace('"', '')
            
            if save_custom_tone(tone_id, name, prompt):
                refresh_tone_list()
                custom_name_input.clear()
                custom_prompt_input.clear()
                editing_tone_key[0] = None
                
                # Select the tone
                for i in range(tone_combo.count()):
                    if tone_combo.itemData(i) == tone_id:
                        tone_combo.setCurrentIndex(i)
                        break
                
                # Hide the custom group
                custom_group.setVisible(False)
                desc_label.setVisible(True)
                
                showInfo(f"✅ Custom tone '{name}' saved successfully!\n\nYou can now use it when grading.")
            else:
                showInfo("❌ Failed to save custom tone. Check console for errors.")
        
        def cancel_custom():
            """Cancel custom tone creation and return to previous selection"""
            custom_name_input.clear()
            custom_prompt_input.clear()
            editing_tone_key[0] = None
            custom_group.setVisible(False)
            desc_label.setVisible(True)
            
            # Revert to current saved tone
            current = load_tone_preference()
            for i in range(tone_combo.count()):
                if tone_combo.itemData(i) == current:
                    tone_combo.blockSignals(True)
                    tone_combo.setCurrentIndex(i)
                    tone_combo.blockSignals(False)
                    break
    
        save_custom_btn.clicked.connect(save_custom)
        cancel_custom_btn.clicked.connect(cancel_custom)
    
        btn_layout.addWidget(save_custom_btn)
        btn_layout.addWidget(cancel_custom_btn)
        btn_layout.addStretch()
        custom_layout.addLayout(btn_layout)
    
        # HIDE custom group by default
        custom_group.setVisible(False)
        layout.addWidget(custom_group)
    
        # Delete function for the main delete button
        def delete_custom_tone_func():
            tone_key = tone_combo.currentData()
            if not tone_key or not tone_key.startswith("custom_"):
                showInfo("⚠️ Can only delete custom tones, not built-in tones")
                return
        
            tone_name = get_all_tones()[tone_key]["name"]
        
            try:
                reply = QMessageBox.question(
                    self,
                    "Delete Custom Tone",
                    f"Are you sure you want to delete the custom tone '{tone_name}'?",
                    QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                )
                yes_button = QMessageBox.StandardButton.Yes
            except AttributeError:
                reply = QMessageBox.question(
                    self,
                    "Delete Custom Tone",
                    f"Are you sure you want to delete the custom tone '{tone_name}'?",
                    QMessageBox.Yes | QMessageBox.No
                )
                yes_button = QMessageBox.Yes
        
            if reply == yes_button:
                if delete_custom_tone(tone_key):
                    refresh_tone_list()
                    showInfo(f"✅ Custom tone '{tone_name}' deleted")
                else:
                    showInfo("❌ Failed to delete custom tone")
    
        # Connect the buttons
        edit_btn.clicked.connect(edit_custom)
        delete_btn.clicked.connect(delete_custom_tone_func)
    
        def update_description():
            tone_key = tone_combo.currentData()
        
            # Check if custom tone is selected (for Edit/Delete visibility)
            is_custom = tone_key and tone_key.startswith("custom_") and tone_key != "__create_new__"
            edit_btn.setVisible(is_custom)
            delete_btn.setVisible(is_custom)
        
            # Show/hide custom group based on selection
            if tone_key == "__create_new__":
                custom_group.setVisible(True)
                desc_label.setVisible(False)
                custom_name_input.setFocus()  # Focus on name field
            else:
                custom_group.setVisible(False)
                desc_label.setVisible(True)
                tone_descriptions = get_tone_descriptions()
                desc = tone_descriptions.get(tone_key, "")
                desc_label.setText(desc)
    
        def on_tone_change():
            tone_key = tone_combo.currentData()
        
            # Handle "Create Custom Tone..." selection
            if tone_key == "__create_new__":
                update_description()
                return  # Don't save this as a preference
            
            # Normal tone selection
            update_description()
            if save_tone_preference(tone_key):
                tooltip("✓ Tone saved", period=1000)
    
        tone_combo.currentIndexChanged.connect(on_tone_change)
        update_description()
    
        layout.addStretch()
    
        return tab
    
    # DEPRECATED: Deck Settings tab removed - now available in Tools → AttendingAI Deck Settings
    # This method is kept for reference but is no longer called
    def _create_deck_settings_tab(self):
        """Create deck-specific settings tab with collapsible deck selector
        NOTE: This tab has been removed from the Settings Hub.
        Deck Settings are now available via Tools → AttendingAI Deck Settings
        """
        from .deck_config import (get_learning_objectives, get_rubric_context,
                                 set_learning_objectives, set_rubric_context)
        
        tab = QWidget()
        tab.setStyleSheet("color: white;")
        layout = QVBoxLayout(tab)
        layout.setSpacing(12)
        
        # Description
        desc = QLabel(
            "Configure learning objectives and grading preferences for individual decks.\n\n"
            "Learning Objectives: Define what students should learn. AttendingAI will identify "
            "which objectives are relevant to each question and display them in feedback.\n\n"
            "Custom Rubric Context: Specify your grading priorities and expectations. "
            "This guides how AttendingAI evaluates answers for this deck."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #aaa; padding-bottom: 12px;")
        layout.addWidget(desc)
        
        # COLLAPSIBLE DECK SELECTOR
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
                background-color: #444;
                border: none;
                color: #3498db;
                font-weight: bold;
                font-size: 11pt;
            }
            QPushButton:hover {
                background-color: #555;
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
        from aqt.qt import QTreeWidget, QTreeWidgetItem
        deck_tree = QTreeWidget()
        deck_tree.setStyleSheet("""
            QTreeWidget {
                background-color: #444;
                color: white;
                border: 1px solid #555;
                font-size: 10pt;
                selection-background-color: #3498db;
            }
            QTreeWidget::item {
                padding: 6px;
                border-bottom: 1px solid #555;
            }
            QTreeWidget::item:selected {
                background-color: #3498db;
                color: white;
            }
            QTreeWidget::item:hover {
                background-color: #555;
            }
            QTreeWidget::branch:has-children:!has-siblings:closed,
            QTreeWidget::branch:closed:has-children:has-siblings {
                border-image: none;
                image: url(data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMTIiIGhlaWdodD0iMTIiIHZpZXdCb3g9IjAgMCAxMiAxMiIgZmlsbD0ibm9uZSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj4KPHBhdGggZD0iTTQuNSA2TDcuNSA2TDYgNy41TDQuNSA2WiIgZmlsbD0iI2ZmZmZmZiIvPgo8L3N2Zz4K);
            }
            QTreeWidget::branch:open:has-children:!has-siblings,
            QTreeWidget::branch:open:has-children:has-siblings {
                border-image: none;
                image: url(data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMTIiIGhlaWdodD0iMTIiIHZpZXdCb3g9IjAgMCAxMiAxMiIgZmlsbD0ibm9uZSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj4KPHBhdGggZD0iTTUuNSA0LjVMNS41IDcuNUw2IDdMNiA0TDYuNSA0LjVaIiBmaWxsPSIjZmZmZmZmIi8+Cjwvc3ZnPgo=);
            }
        """)
        deck_tree.setHeaderLabel("Deck Hierarchy")
        deck_tree.setMinimumHeight(200)
        deck_tree.setMaximumHeight(350)
        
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
        
        # Connect expand/collapse buttons BEFORE adding to layout
        expand_all_btn.clicked.connect(lambda: deck_tree.expandAll())
        collapse_all_btn.clicked.connect(lambda: deck_tree.collapseAll())
        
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
            background-color: #444;
            border: 1px solid #555;
            border-radius: 3px;
        """)
        layout.addWidget(selected_deck_label)
        
        # Learning Objectives
        lo_group = QGroupBox("Learning Objectives")
        lo_group.setStyleSheet("color: white; border: 1px solid #555;")
        lo_layout = QVBoxLayout(lo_group)
        
        lo_input = QPlainTextEdit()
        lo_input.setStyleSheet("background-color: #444; color: white; border: 1px solid #555;")
        lo_input.setPlaceholderText(
            "Enter one learning objective per line...\n\n"
            "Example:\n"
            "Describe the mechanisms that regulate resting membrane potential\n"
            "Differentiate between sympathetic and parasympathetic control"
        )
        lo_input.setMinimumHeight(100)
        lo_layout.addWidget(lo_input)
        layout.addWidget(lo_group)
        
        # Rubric Context
        rubric_group = QGroupBox("Custom Rubric Context")
        rubric_group.setStyleSheet("color: white; border: 1px solid #555;")
        rubric_layout = QVBoxLayout(rubric_group)
        
        rubric_input = QPlainTextEdit()
        rubric_input.setStyleSheet("background-color: #444; color: white; border: 1px solid #555;")
        rubric_input.setPlaceholderText(
            "Define custom grading context...\n\n"
            "Example:\n"
            "Focus on clinical prioritization over memorization.\n"
            "Patient safety concerns should be flagged immediately.\n"
            "Emphasize mechanism of action over facts."
        )
        rubric_input.setMinimumHeight(80)
        rubric_layout.addWidget(rubric_input)
        layout.addWidget(rubric_group)
        
        # Load function
        def load_deck_settings():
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
            else:
                selected_deck_label.setText("Selected: None")
                lo_input.clear()
                rubric_input.clear()
        
        deck_tree.currentItemChanged.connect(load_deck_settings)
        load_deck_settings()
        
        # Action buttons
        action_layout = QHBoxLayout()
        
        save_btn = QPushButton("Save Deck Settings")
        save_btn.setStyleSheet("background-color: #27ae60; color: white; border: none; padding: 6px 12px;")
        
        def save_click():
            current_item = deck_tree.currentItem()
            if not current_item:
                showInfo("Please select a deck first")
                return
            
            deck_id = current_item.data(0, 1)
            lo_text = lo_input.toPlainText()
            los = [line.strip() for line in lo_text.split("\n") if line.strip()]
            rubric_text = rubric_input.toPlainText().strip()
            set_learning_objectives(deck_id, los)
            set_rubric_context(deck_id, rubric_text)
            tooltip(f"Saved {len(los)} LOs for this deck")
        
        save_btn.clicked.connect(save_click)
        action_layout.addWidget(save_btn)
        action_layout.addStretch()
        
        # Import/Export button
        import_export_btn = QPushButton("Import/Export Deck Settings...")
        import_export_btn.setStyleSheet("""
            QPushButton {
                background-color: #3498db;
                color: white;
                border: none;
                padding: 6px 12px;
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
        """)
        
        def open_import_export():
            try:
                from .deck_config_import_export import show_export_import_dialog
                show_export_import_dialog(mw)
            except Exception as e:
                showInfo(f"Could not open import/export dialog: {e}")
        
        import_export_btn.clicked.connect(open_import_export)
        action_layout.addWidget(import_export_btn)
        
        layout.addLayout(action_layout)
        
        return tab
    
    def _create_statistics_tab(self):
        """Create statistics and analytics tab"""
        try:
            from .analytics import get_statistics, get_weak_concepts, get_score_distribution
            from .grouped_feature_toggles import is_enabled
        except ImportError:
            tab = QWidget()
            layout = QVBoxLayout(tab)
            layout.addWidget(QLabel("Analytics module not found"))
            return tab
        
        tab = QWidget()
        tab.setStyleSheet("color: white;")
        layout = QVBoxLayout(tab)

	# Note: Analytics availability is checked when displaying stats, not during tab creation
        
        # Deck selector
        selector_layout = QHBoxLayout()
        selector_layout.addWidget(QLabel("Deck:"))
        
        stats_deck_combo = QComboBox()
        stats_deck_combo.setStyleSheet("background-color: #444; color: white; border: 1px solid #555;")
        stats_deck_combo.addItem("All Decks", None)
        
        for deck in mw.col.decks.all():
            stats_deck_combo.addItem(deck['name'], deck['id'])
        
        selector_layout.addWidget(stats_deck_combo)
        selector_layout.addStretch()
        layout.addLayout(selector_layout)
        
        # Statistics display
        stats_display = QTextEdit()
        stats_display.setReadOnly(True)
        stats_display.setStyleSheet("""
            QTextEdit {
                background-color: #444;
                color: white;
                border: 1px solid #555;
                font-family: Courier, monospace;
                font-size: 10pt;
            }
        """)
        layout.addWidget(stats_display)
        
        def update_stats():
            deck_id = stats_deck_combo.currentData()
            stats = get_statistics(deck_id=deck_id, days=30)
            
            if not stats or stats['total_assessments'] == 0:
                text = "No assessments yet. Complete some assessments to see statistics."
            else:
                distribution = get_score_distribution(deck_id, days=30) if deck_id else {}
                
                text = f"""
STATISTICS (Last 30 Days)
{'='*50}

Total Assessments:      {stats['total_assessments']}
Average Score:          {stats['average_score']}/5
Success Rate:           {stats['success_rate']}%
Best Score:             {stats['best_score']}/5
Worst Score:            {stats['worst_score']}/5

TREND
{'='*50}
7-Day Improvement:      {'+' if stats['improvement_trend'] > 0 else ''}{stats['improvement_trend']}%

SCORE DISTRIBUTION
{'='*50}
5 (Perfect):            {'█' * min(distribution.get(5, 0), 30)} ({distribution.get(5, 0)})
4 (Excellent):          {'█' * min(distribution.get(4, 0), 30)} ({distribution.get(4, 0)})
3 (Good):               {'█' * min(distribution.get(3, 0), 30)} ({distribution.get(3, 0)})
2 (Fair):               {'█' * min(distribution.get(2, 0), 30)} ({distribution.get(2, 0)})
1 (Poor):               {'█' * min(distribution.get(1, 0), 30)} ({distribution.get(1, 0)})
0 (Fail):               {'█' * min(distribution.get(0, 0), 30)} ({distribution.get(0, 0)})
"""
                
                if deck_id:
                    weak = get_weak_concepts(deck_id, limit=5)
                    if weak:
                        text += f"\nTOP WEAK AREAS\n"
                        text += f"{'='*50}\n"
                        for i, (concept, count, _) in enumerate(weak, 1):
                            text += f"{i}. {concept} ({count} errors)\n"
            
            stats_display.setPlainText(text)
        
        stats_deck_combo.currentIndexChanged.connect(update_stats)
        update_stats()
        
        return tab

    def _create_tutor_analytics_tab(self):
        """Create tutor analytics tab"""
        tab = QWidget()
        tab.setStyleSheet("color: white;")
        layout = QVBoxLayout(tab)
        layout.setSpacing(12)
        
        # Title
        title = QLabel("Tutor Mode Analytics")
        title.setStyleSheet("font-weight: bold; font-size: 12pt;")
        layout.addWidget(title)
        
        # Description
        desc = QLabel(
            "View statistics about Tutor Mode usage and export training data for fine-tuning. "
            "These analytics help you understand how students are engaging with the tutor feature."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #aaa; padding-bottom: 12px;")
        layout.addWidget(desc)
        
        # Check if analytics available
        try:
            from .tutor_analytics import TutorAnalytics
            analytics_available = True
        except ImportError:
            analytics_available = False
        
        if not analytics_available:
            warning = QLabel(
                "⚠️ Tutor Analytics not available.\n\n"
                "Make sure tutor_analytics.py is in your add-on folder."
            )
            warning.setWordWrap(True)
            warning.setStyleSheet("color: #e74c3c; padding: 20px;")
            layout.addWidget(warning)
            layout.addStretch()
            return tab
        
        # Stats display area
        stats_group = QGroupBox("Current Statistics")
        stats_layout = QVBoxLayout(stats_group)
        
        stats_display = QTextEdit()
        stats_display.setReadOnly(True)
        stats_display.setStyleSheet("""
            QTextEdit {
                background-color: #f8f9fa;
                color: #2c3e50;
                border: 1px solid #dee2e6;
                font-family: 'Courier New', monospace;
                font-size: 10pt;
                padding: 8px;
            }
        """)
        stats_display.setMinimumHeight(250)
        
        def load_stats():
            """Load and display current statistics"""
            try:
                from .tutor_analytics import TutorAnalytics
                analytics = TutorAnalytics()
                stats = analytics.get_conversation_stats()
                
                stats_text = f"""
TUTOR MODE STATISTICS
{'='*60}

Total Conversations:         {stats.get('total_conversations', 0)}
Average Conversation Length: {stats.get('avg_conversation_length', 0)} exchanges
Average Satisfaction:        {stats.get('avg_satisfaction', 'N/A')}/5 ⭐
Grade Revisions:             {stats.get('grade_revisions', 0)} ({stats.get('revision_rate', 0)}%)
Average Related Cards Used:  {stats.get('avg_related_cards_used', 0)}

INTERPRETATION
{'='*60}
• Conversations with 5+ exchanges indicate deep engagement
• High satisfaction ratings (4+) suggest effective tutoring
• Low revision rate (<5%) indicates accurate initial assessments
• Related cards usage shows context is being leveraged

TIP: Complete more tutor sessions to see richer analytics!
                """.strip()
                
                stats_display.setPlainText(stats_text)
            except Exception as e:
                stats_display.setPlainText(f"Error loading statistics: {str(e)}")
        
        # Initial load
        load_stats()
        
        stats_layout.addWidget(stats_display)
        layout.addWidget(stats_group)
        
        # Buttons layout
        btn_layout = QHBoxLayout()
        
        # Refresh button
        refresh_btn = QPushButton("🔄 Refresh Stats")
        refresh_btn.setStyleSheet("""
            QPushButton {
                background-color: #3498db;
                color: white;
                border: none;
                padding: 8px 16px;
                font-weight: bold;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
        """)
        refresh_btn.clicked.connect(load_stats)
        btn_layout.addWidget(refresh_btn)
        
        # Export button
        export_btn = QPushButton("📥 Export Training Data")
        export_btn.setStyleSheet("""
            QPushButton {
                background-color: #27ae60;
                color: white;
                border: none;
                padding: 8px 16px;
                font-weight: bold;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #229954;
            }
        """)
        
        def do_export():
            try:
                from .tutor_analytics import TutorAnalytics
                analytics = TutorAnalytics()
                success = analytics.export_to_jsonl('tutor_training_data.jsonl')
                
                if success:
                    from pathlib import Path
                    output_path = Path(__file__).parent / 'tutor_training_data.jsonl'
                    showInfo(
                        f"✅ Training data exported successfully!\n\n"
                        f"File location:\n{output_path}\n\n"
                        f"This file can be used to fine-tune an LLM for better tutoring.\n\n"
                        f"Format: JSONL (one JSON object per line)\n"
                        f"Fields: prompt, completion, metadata",
                        title="Export Successful"
                    )
                else:
                    showInfo(
                        "❌ Export failed. Check the console for details.",
                        title="Export Failed"
                    )
            except Exception as e:
                showInfo(f"Error exporting data:\n\n{str(e)}", title="Export Error")
        
        export_btn.clicked.connect(do_export)
        btn_layout.addWidget(export_btn)
        
        btn_layout.addStretch()
        
        layout.addLayout(btn_layout)
        
        # Info section
        info_label = QLabel(
            "💡 <b>About Training Data Export:</b><br>"
            "The exported JSONL file contains conversation data formatted for fine-tuning. "
            "Each line is a JSON object with 'prompt', 'completion', and 'metadata' fields. "
            "This format is compatible with OpenAI fine-tuning API and similar services."
        )
        info_label.setWordWrap(True)
        info_label.setStyleSheet("""
            QLabel {
                color: #95a5a6;
                font-size: 9pt;
                padding: 12px;
                background-color: #2a2a2a;
                border-left: 3px solid #9b59b6;
                margin-top: 12px;
            }
        """)
        layout.addWidget(info_label)
        
        layout.addStretch()
        
        return tab

    def _create_field_configuration_tab(self):
        """Create field configuration tab with auto-save"""
        from .field_configuration import (get_all_note_types, load_field_config, 
                                          set_feedback_field)
        
        tab = QWidget()
        tab.setStyleSheet("color: white;")
        layout = QVBoxLayout(tab)
        
        # Description
        desc = QLabel(
            "Select which field receives feedback for each note type. "
            "Changes are saved automatically."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #aaa; font-size: 10pt; padding-bottom: 12px;")
        layout.addWidget(desc)
        
        # Get note types and current config
        note_types = get_all_note_types()
        config = load_field_config()
        
        if not note_types:
            no_types = QLabel("No note types found.")
            layout.addWidget(no_types)
            layout.addStretch()
            return tab
        
        # Categorize note types
        categories = {
            'Basic': [],
            'Cloze': [],
            'Image Occlusion': [],
            'Other': []
        }
        
        for note_type_name in sorted(note_types.keys()):
            if 'Basic' in note_type_name:
                categories['Basic'].append(note_type_name)
            elif 'Cloze' in note_type_name:
                categories['Cloze'].append(note_type_name)
            elif 'Image Occlusion' in note_type_name or 'IO' in note_type_name:
                categories['Image Occlusion'].append(note_type_name)
            else:
                categories['Other'].append(note_type_name)
        
        combo_boxes = {}
        
        # Create collapsible sections for each category
        for category_name in ['Basic', 'Cloze', 'Image Occlusion', 'Other']:
            note_type_list = categories[category_name]
            
            if not note_type_list:
                continue
            
            from aqt.qt import Qt
            header_btn = QPushButton(f"▶ {category_name} ({len(note_type_list)})")
            header_btn.setFlat(True)
            try:
                header_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            except AttributeError:
                header_btn.setCursor(Qt.PointingHandCursor)
            header_btn.setStyleSheet("""
                QPushButton {
                    text-align: left;
                    padding: 8px;
                    background-color: #444;
                    border: none;
                    color: #3498db;
                    font-weight: bold;
                }
                QPushButton:hover {
                    background-color: #555;
                }
            """)
            layout.addWidget(header_btn)
            
            content_widget = QWidget()
            content_layout = QVBoxLayout(content_widget)
            content_layout.setContentsMargins(20, 6, 0, 6)
            content_layout.setSpacing(4)
            
            from aqt.qt import QFormLayout
            form = QFormLayout()
            form.setSpacing(4)
            
            for note_type_name in note_type_list:
                fields = note_types[note_type_name]
                current_field = config.get(note_type_name, fields[-1] if fields else "")
                
                field_combo = QComboBox()
                field_combo.setStyleSheet("background-color: #333; color: white; border: 1px solid #555; padding: 2px;")
                
                for field in fields:
                    field_combo.addItem(field, field)
                
                if current_field in fields:
                    field_combo.setCurrentText(current_field)
                
                # AUTO-SAVE: Connect each combo to save immediately
                def make_save_handler(nt_name, combo):
                    def save_handler():
                        field = combo.currentData()
                        set_feedback_field(nt_name, field)
                        tooltip("✓ Field mapping saved", period=1000)
                    return save_handler
                
                field_combo.currentIndexChanged.connect(make_save_handler(note_type_name, field_combo))
                
                combo_boxes[note_type_name] = field_combo
                form.addRow(note_type_name + ":", field_combo)
            
            content_layout.addLayout(form)
            content_widget.setVisible(False)
            layout.addWidget(content_widget)
            
            def make_toggle(btn, widget):
                def toggle():
                    is_visible = widget.isVisible()
                    widget.setVisible(not is_visible)
                    
                    text = btn.text()
                    if text.startswith("▼ "):
                        btn.setText("▶ " + text[2:])
                    else:
                        btn.setText("▼ " + text[2:])
                
                return toggle
            
            header_btn.clicked.connect(make_toggle(header_btn, content_widget))
        
        layout.addStretch()
        
        return tab
    
    def _create_shortcuts_tab(self):
        """Create keyboard shortcuts tab"""
        from .keyboard_shortcuts import KeyboardShortcutsDialog
        
        tab = QWidget()
        tab.setStyleSheet("color: white;")
        layout = QVBoxLayout(tab)
        
        # Title
        title = QLabel("Keyboard Shortcuts")
        title.setStyleSheet("font-weight: bold; font-size: 12pt;")
        layout.addWidget(title)
        
        desc = QLabel(
            "Configure keyboard shortcuts for AttendingAI actions. "
            "Changes require restarting Anki to take effect."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #aaa; padding-bottom: 20px;")
        layout.addWidget(desc)
        
        # Create a container for the shortcuts dialog content
        shortcuts_container = QWidget()
        shortcuts_layout = QVBoxLayout(shortcuts_container)
        
        # Import the shortcuts dialog and extract its content
        try:
            # Create a temporary dialog to get its layout
            temp_dialog = KeyboardShortcutsDialog()
            
            # Get the main layout from the dialog
            dialog_layout = temp_dialog.layout()
            
            # Extract widgets from the dialog and add them to our tab
            for i in range(dialog_layout.count()):
                item = dialog_layout.itemAt(i)
                if item and item.widget():
                    widget = item.widget()
                    # Skip the close button and other dialog-specific widgets
                    if not isinstance(widget, QPushButton) or widget.text() not in ["Cancel", "Close"]:
                        shortcuts_layout.addWidget(widget)
            
            # Clean up the temp dialog
            temp_dialog.deleteLater()
            
        except Exception as e:
            # Fallback: show error message
            error_label = QLabel(f"Could not load keyboard shortcuts: {str(e)}")
            error_label.setStyleSheet("color: #e74c3c; padding: 20px;")
            shortcuts_layout.addWidget(error_label)
        
        layout.addWidget(shortcuts_container)
        
        return tab
    
    def _create_diagnostics_tab(self):
        """Create diagnostics tab"""
        from .diagnostics import format_diagnostics_report
        
        tab = QWidget()
        layout = QVBoxLayout(tab)
        
        report = format_diagnostics_report()
        
        text_display = QTextEdit()
        text_display.setPlainText(report)
        text_display.setReadOnly(True)
        text_display.setStyleSheet("""
            QTextEdit {
                font-family: Courier, monospace;
                font-size: 9pt;
                background-color: #444;
                color: #ddd;
                border: 1px solid #555;
            }
        """)
        layout.addWidget(text_display)
        
        copy_btn = QPushButton("Copy to Clipboard")
        copy_btn.setStyleSheet("background-color: #3498db; color: white; border: none; padding: 6px 12px;")
        
        def copy_click():
            from aqt.qt import QApplication
            clipboard = QApplication.clipboard()
            clipboard.setText(report)
            tooltip("Report copied to clipboard!")
        
        copy_btn.clicked.connect(copy_click)
        layout.addWidget(copy_btn)
        
        return tab
    
    def _create_llm_config_tab(self):
        """Create LLM configuration tab"""
        from .config import load_config, save_config, LLMConfigForm
        from .grader import call_llm
        
        tab = QWidget()
        tab.setStyleSheet("color: white;")
        layout = QVBoxLayout(tab)
        
        config = load_config()
        form_widget = LLMConfigForm(config)
        layout.addWidget(form_widget)
        
        action_layout = QHBoxLayout()
        save_btn = QPushButton("Save Configuration")
        save_btn.setStyleSheet("background-color: #27ae60; color: white; border: none; padding: 8px 16px;")
        
        test_btn = QPushButton("Test Connection")
        test_btn.setStyleSheet("background-color: #f39c12; color: white; border: none; padding: 8px 16px;")
        
        def save_click():
            new_config, error = form_widget.build_config_payload()
            if error:
                showInfo(error)
                return
            if save_config(new_config):
                tooltip("Configuration saved!")
            else:
                showInfo("Failed to save configuration")
        
        def test_click():
            env, error = form_widget.build_test_env()
            if error:
                showInfo(error)
                return
            os.environ.update(env)
            try:
                test_messages = [
                    {"role": "system", "content": "You are a helpful assistant."},
                    {"role": "user", "content": "Respond with just the word 'success' and nothing else."}
                ]
                response = call_llm(test_messages)
                showInfo(f"Connection successful!\n\nResponse: {response[:100]}")
            except Exception as e:
                showInfo(f"Connection failed!\n\nError: {str(e)}")
        
        save_btn.clicked.connect(save_click)
        test_btn.clicked.connect(test_click)
        
        action_layout.addWidget(save_btn)
        action_layout.addWidget(test_btn)
        action_layout.addStretch()
        layout.addLayout(action_layout)
        layout.addStretch()
        
        return tab


def show_settings_hub():
    """Show the reorganized settings hub"""
    dialog = AttendingAISettingsHub(mw)
    dialog.exec()


def add_settings_hub_menu():
    """Add settings hub to Tools menu"""
    from aqt.qt import QAction, qconnect
    
    action = QAction("AttendingAI Settings", mw)
    qconnect(action.triggered, lambda _: show_settings_hub())
    mw.form.menuTools.addAction(action)