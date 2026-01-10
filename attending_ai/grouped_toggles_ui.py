"""
UI Component for Grouped Feature Toggles
Replaces the flat feature toggles tab with a better organized grouped view
"""

from aqt.qt import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox, 
                    QPushButton, QGroupBox, QScrollArea, QMessageBox)
from aqt.utils import tooltip
from .grouped_feature_toggles import (load_grouped_toggles, save_grouped_toggles,
                                     can_disable_feature, enable_with_dependencies,
                                     get_feature_dependencies)

class GroupedFeatureTogglesTab(QWidget):
    """Tab widget for grouped feature toggles"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("color: white;")
        
        # Store checkbox references
        self.checkboxes = {}
        self.groups = load_grouped_toggles()
        
        # Main layout
        main_layout = QVBoxLayout(self)
        
        # Title and description
        title = QLabel("Feature Settings")
        title.setStyleSheet("font-weight: bold; font-size: 12pt; color: white;")
        main_layout.addWidget(title)
        
        desc = QLabel(
            "Enable or disable features to customize your experience. "
            "Features with dependencies will automatically enable required features."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #aaa; font-size: 10pt; padding-bottom: 12px;")
        main_layout.addWidget(desc)
        
        # Scroll area for groups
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
        scroll_layout.setSpacing(15)
        
        # Create group boxes
        for group_id, group_data in self.groups.items():
            group_box = self._create_group_box(group_id, group_data)
            scroll_layout.addWidget(group_box)
        
        scroll_layout.addStretch()
        scroll.setWidget(scroll_widget)
        main_layout.addWidget(scroll)
        
        # Button row
        btn_layout = QHBoxLayout()
        
        # Quick toggle buttons
        enable_all_btn = QPushButton("Enable All")
        enable_all_btn.setStyleSheet("""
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
        enable_all_btn.clicked.connect(self.enable_all)
        btn_layout.addWidget(enable_all_btn)
        
        disable_all_btn = QPushButton("Disable All")
        disable_all_btn.setStyleSheet("""
            QPushButton {
                background-color: #e74c3c;
                color: white;
                border: none;
                padding: 6px 12px;
            }
            QPushButton:hover {
                background-color: #c0392b;
            }
        """)
        disable_all_btn.clicked.connect(self.disable_all)
        btn_layout.addWidget(disable_all_btn)
        
        reset_btn = QPushButton("Reset to Defaults")
        reset_btn.setStyleSheet("""
            QPushButton {
                background-color: #95a5a6;
                color: white;
                border: none;
                padding: 6px 12px;
            }
            QPushButton:hover {
                background-color: #7f8c8d;
            }
        """)
        reset_btn.clicked.connect(self.reset_defaults)
        btn_layout.addWidget(reset_btn)
        
        btn_layout.addStretch()
        
        # Save button
        save_btn = QPushButton("Save Settings")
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
        save_btn.clicked.connect(self.save_settings)
        btn_layout.addWidget(save_btn)
        
        main_layout.addLayout(btn_layout)
    
    def _create_group_box(self, group_id, group_data):
        """Create a group box for a feature group"""
        group_box = QGroupBox(group_data['name'])
        group_box.setStyleSheet("""
            QGroupBox {
                color: white;
                border: 2px solid #555;
                border-radius: 5px;
                margin-top: 10px;
                padding-top: 10px;
                font-weight: bold;
            }
            QGroupBox::title {
                subcontrol-origin: margin;
                left: 10px;
                padding: 0 5px;
            }
        """)
        
        layout = QVBoxLayout(group_box)
        
        # Group description
        if group_data.get('description'):
            desc = QLabel(group_data['description'])
            desc.setWordWrap(True)
            desc.setStyleSheet("color: #aaa; font-size: 9pt; font-weight: normal; padding-bottom: 8px;")
            layout.addWidget(desc)
        
        # Features in this group
        for feature_id, feature_data in group_data['features'].items():
            feature_widget = self._create_feature_widget(feature_id, feature_data)
            layout.addWidget(feature_widget)
        
        return group_box
    
    def _create_feature_widget(self, feature_id, feature_data):
        """Create a widget for a single feature"""
        container = QWidget()
        container_layout = QVBoxLayout(container)
        container_layout.setContentsMargins(0, 4, 0, 4)
        
        # Main row with checkbox
        main_row = QHBoxLayout()
        
        checkbox = QCheckBox(feature_data['name'])
        checkbox.setChecked(feature_data['enabled'])
        checkbox.setStyleSheet("color: white; font-weight: normal;")
        checkbox.stateChanged.connect(lambda state, fid=feature_id: self._on_toggle_changed(fid, state))
        
        self.checkboxes[feature_id] = checkbox
        main_row.addWidget(checkbox)
        main_row.addStretch()
        
        container_layout.addLayout(main_row)
        
        # Description
        desc = QLabel(feature_data['description'])
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #888; font-size: 9pt; margin-left: 25px;")
        container_layout.addWidget(desc)
        
        # Dependencies info
        dependencies = feature_data.get('dependencies', [])
        if dependencies:
            dep_names = [self._get_feature_name(dep) for dep in dependencies]
            dep_label = QLabel(f"📦 Requires: {', '.join(dep_names)}")
            dep_label.setStyleSheet("color: #f39c12; font-size: 8pt; margin-left: 25px; font-style: italic;")
            container_layout.addWidget(dep_label)
        
        return container
    
    def _get_feature_name(self, feature_id):
        """Get the display name of a feature"""
        for group_id, group_data in self.groups.items():
            if feature_id in group_data['features']:
                return group_data['features'][feature_id]['name']
        return feature_id
    
    def _on_toggle_changed(self, feature_id, state):
        """Handle feature toggle change"""
        from aqt.qt import Qt
        is_checked = (state == Qt.CheckState.Checked.value if hasattr(Qt.CheckState, 'Checked') else state == 2)
        
        # Update internal state
        for group_id, group_data in self.groups.items():
            if feature_id in group_data['features']:
                self.groups[group_id]['features'][feature_id]['enabled'] = is_checked
                break
        
        # If enabling, check dependencies
        if is_checked:
            for group_id, group_data in self.groups.items():
                if feature_id in group_data['features']:
                    dependencies = group_data['features'][feature_id].get('dependencies', [])
                    for dep in dependencies:
                        # Auto-enable dependencies
                        if dep in self.checkboxes:
                            self.checkboxes[dep].setChecked(True)
                    break
        
        # If disabling, check if other features depend on this
        else:
            dependents = get_feature_dependencies(feature_id)
            enabled_dependents = []
            
            for dep in dependents:
                if dep in self.checkboxes and self.checkboxes[dep].isChecked():
                    enabled_dependents.append(self._get_feature_name(dep))
            
            if enabled_dependents:
                # Warn and revert
                QMessageBox.warning(
                    self,
                    "Cannot Disable",
                    f"This feature is required by:\n\n" + "\n".join(f"• {name}" for name in enabled_dependents) +
                    "\n\nDisable those features first."
                )
                
                # Revert the checkbox
                self.checkboxes[feature_id].setChecked(True)
                
                # Revert internal state
                for group_id, group_data in self.groups.items():
                    if feature_id in group_data['features']:
                        self.groups[group_id]['features'][feature_id]['enabled'] = True
                        break
    
    def enable_all(self):
        """Enable all features"""
        for feature_id, checkbox in self.checkboxes.items():
            checkbox.setChecked(True)
        
        tooltip("All features enabled")
    
    def disable_all(self):
        """Disable all non-dependent features"""
        # First pass: try to disable all
        for feature_id, checkbox in self.checkboxes.items():
            checkbox.setChecked(False)
        
        tooltip("Disabled all independent features")
    
    def reset_defaults(self):
        """Reset to default settings"""
        reply = QMessageBox.question(
            self,
            "Reset to Defaults",
            "Reset all features to their default settings?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            from .grouped_feature_toggles import FEATURE_GROUPS
            self.groups = FEATURE_GROUPS.copy()
            
            # Update checkboxes
            for group_id, group_data in self.groups.items():
                for feature_id, feature_data in group_data['features'].items():
                    if feature_id in self.checkboxes:
                        self.checkboxes[feature_id].setChecked(feature_data['enabled'])
            
            tooltip("Reset to defaults")
    
    def save_settings(self):
        """Save current settings"""
        if save_grouped_toggles(self.groups):
            tooltip("Feature settings saved!")
            print("[AttendingAI] Feature toggles updated")
        else:
            QMessageBox.warning(self, "Error", "Failed to save feature settings")


def create_grouped_toggles_tab(parent=None):
    """Create and return the grouped toggles tab"""
    return GroupedFeatureTogglesTab(parent)
        