"""
Reorganized Features UI for AttendingAI
PRODUCTION VERSION - Clean, no debug logging

IMPORTANT: This file exports both:
- ReorganizedFeaturesTab (class)
- create_reorganized_features_tab (function)
"""

import copy
from aqt.qt import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QCheckBox,
                    QPushButton, QScrollArea, QMessageBox)
from aqt.utils import tooltip

try:
    from .grouped_feature_toggles import (load_grouped_toggles, save_grouped_toggles,
                                         get_feature_name, FEATURE_GROUPS,
                                         get_feature_availability, get_multimodal_setup_status)
except ImportError as e:
    print(f"[AttendingAI] ERROR: Could not import grouped_feature_toggles: {e}")
    raise


class CollapsibleSection(QWidget):
    """A collapsible section widget"""
    
    def __init__(self, title, parent=None):
        super().__init__(parent)
        self.setStyleSheet("color: white;")
        
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Header button
        self.toggle_btn = QPushButton(f"▶ {title}")
        self.toggle_btn.setFlat(True)
        
        # Qt6/Qt5 compatible cursor
        try:
            from aqt.qt import Qt
            try:
                self.toggle_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            except AttributeError:
                self.toggle_btn.setCursor(Qt.PointingHandCursor)
        except:
            pass
        
        self.toggle_btn.setStyleSheet("""
            QPushButton {
                text-align: left;
                padding: 12px;
                background-color: #444;
                border: none;
                color: white;
                font-weight: bold;
                font-size: 11pt;
            }
            QPushButton:hover {
                background-color: #555;
            }
        """)
        
        self.toggle_btn.clicked.connect(self.toggle)
        layout.addWidget(self.toggle_btn)
        
        # Content widget
        self.content = QWidget()
        self.content.setStyleSheet("background-color: #333; padding: 8px;")
        self.content_layout = QVBoxLayout(self.content)
        self.content_layout.setContentsMargins(16, 8, 8, 8)
        self.content.hide()
        
        layout.addWidget(self.content)
        
        self.is_expanded = False
    
    def toggle(self):
        """Toggle section visibility"""
        self.is_expanded = not self.is_expanded
        self.content.setVisible(self.is_expanded)
        
        # Update arrow
        arrow = "▼" if self.is_expanded else "▶"
        text = self.toggle_btn.text()
        self.toggle_btn.setText(f"{arrow} {text[2:]}")
    
    def add_feature(self, widget):
        """Add a feature widget to this section"""
        self.content_layout.addWidget(widget)


class FeatureToggleWidget(QWidget):
    """Individual feature toggle with checkbox"""
    
    def __init__(self, feature_id, feature_data, on_change_callback, is_dependent=False):
        super().__init__()
        self.feature_id = feature_id
        self.on_change_callback = on_change_callback
        
        # Layout
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0 if not is_dependent else 20, 4, 0, 4)
        
        # Checkbox
        self.checkbox = QCheckBox(feature_data['name'])
        
        # CRITICAL: Block signals during initialization to prevent spurious events
        self.checkbox.blockSignals(True)
        self.checkbox.setChecked(feature_data['enabled'])
        self.checkbox.blockSignals(False)
        
        self.checkbox.setStyleSheet("""
            QCheckBox {
                color: white;
                spacing: 8px;
            }
            QCheckBox::indicator {
                width: 18px;
                height: 18px;
            }
        """)
        
        # Connect to callback AFTER setting initial state
        self.checkbox.stateChanged.connect(self._on_state_changed)
        
        layout.addWidget(self.checkbox)
        
        # Description
        desc = QLabel(feature_data['description'])
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #aaa; font-size: 9pt;")
        layout.addWidget(desc, stretch=1)
    
    def _on_state_changed(self, state):
        """Handle checkbox state change"""
        # CRITICAL FIX: Don't trust the state parameter from Qt - it can be wrong!
        # Read the actual checkbox state directly instead
        actual_state = self.checkbox.isChecked()
        self.on_change_callback(self.feature_id, actual_state)
    
    def set_checked(self, checked):
        """Set checkbox state without triggering events"""
        self.checkbox.blockSignals(True)
        self.checkbox.setChecked(checked)
        self.checkbox.blockSignals(False)
    
    def set_enabled_state(self, enabled):
        """Enable or disable the checkbox (for parent dependency)"""
        self.checkbox.setEnabled(enabled)
    
    def get_checked(self):
        """Get current checkbox state"""
        return self.checkbox.isChecked()


class ReorganizedFeaturesTab(QWidget):
    """Reorganized features tab with collapsible sections"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setStyleSheet("color: white;")
        
        # CRITICAL: Flag to ignore events during initialization
        self._initializing = True
        
        # Store feature widgets
        self.feature_widgets = {}
        
        # Load SAVED groups from file (this is our baseline)
        try:
            self.saved_groups = load_grouped_toggles()
        except Exception as e:
            print(f"[AttendingAI] ERROR loading grouped toggles: {e}")
            import traceback
            traceback.print_exc()
            
            # Create error display
            layout = QVBoxLayout(self)
            error_label = QLabel(
                f"Error loading feature toggles:\n\n{str(e)}\n\n"
                "Check the Anki console for details."
            )
            error_label.setWordWrap(True)
            error_label.setStyleSheet("color: #e74c3c; padding: 20px;")
            layout.addWidget(error_label)
            self._initializing = False
            return
        
        # Create WORKING COPY that we'll modify during editing
        # This is the key fix - all changes happen to pending_groups, not saved_groups
        self.pending_groups = copy.deepcopy(self.saved_groups)
        
        # Main layout
        main_layout = QVBoxLayout(self)
        
        # Title and description
        title = QLabel("Feature Settings")
        title.setStyleSheet("font-weight: bold; font-size: 12pt; color: white;")
        main_layout.addWidget(title)
        
        desc = QLabel(
            "Enable or disable features to customize your experience. "
            "Settings are saved automatically."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #bbb; margin-bottom: 12px;")
        main_layout.addWidget(desc)
        
        # Scroll area for sections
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
        scroll_layout.setSpacing(8)
        
        # Build dependency map for proper ordering
        feature_dependents = {}
        for group_id, group_data in self.pending_groups.items():
            for feature_id, feature_data in group_data['features'].items():
                deps = feature_data.get('dependencies', [])
                for dep in deps:
                    if dep not in feature_dependents:
                        feature_dependents[dep] = []
                    feature_dependents[dep].append(feature_id)
        
        # Create sections
        for group_id, group_data in self.pending_groups.items():
            section = CollapsibleSection(f"{group_data['name']} - {group_data['description']}")

            # Add dependency warnings for Image/Multimodal section (Task 5)
            if group_id == "image_multimodal":
                status = get_multimodal_setup_status()
                if not status['ready']:
                    warning_widget = QWidget()
                    warning_layout = QVBoxLayout(warning_widget)
                    warning_layout.setContentsMargins(16, 8, 8, 8)

                    warning_label = QLabel("⚠️ Setup Required")
                    warning_label.setStyleSheet("color: #f39c12; font-weight: bold; font-size: 10pt;")
                    warning_layout.addWidget(warning_label)

                    instructions_label = QLabel(status['setup_instructions'])
                    instructions_label.setWordWrap(True)
                    instructions_label.setStyleSheet("color: #f39c12; font-size: 9pt; padding-left: 20px;")
                    warning_layout.addWidget(instructions_label)

                    section.add_feature(warning_widget)

            # Track which features we've added to avoid duplicates
            added_features = set()
            
            # Add features in order: parent features first, then their dependents
            for feature_id, feature_data in group_data['features'].items():
                # Skip if already added as a dependent
                if feature_id in added_features:
                    continue
                
                # Only add top-level features here (those without dependencies in this group)
                dependencies = feature_data.get('dependencies', [])
                is_dependent_in_group = any(dep in group_data['features'] for dep in dependencies)
                
                if is_dependent_in_group:
                    continue
                
                # Add parent feature
                feature_widget = FeatureToggleWidget(
                    feature_id, 
                    feature_data, 
                    self._on_feature_changed,
                    is_dependent=False
                )
                section.add_feature(feature_widget)
                self.feature_widgets[feature_id] = feature_widget
                added_features.add(feature_id)
                
                # Add any dependent features right after
                if feature_id in feature_dependents:
                    for dependent_id in feature_dependents[feature_id]:
                        if dependent_id in group_data['features']:
                            dependent_data = group_data['features'][dependent_id]
                            dependent_widget = FeatureToggleWidget(
                                dependent_id,
                                dependent_data,
                                self._on_feature_changed,
                                is_dependent=True
                            )
                            section.add_feature(dependent_widget)
                            self.feature_widgets[dependent_id] = dependent_widget
                            added_features.add(dependent_id)
            
            scroll_layout.addWidget(section)
        
        scroll_layout.addStretch()
        scroll.setWidget(scroll_widget)
        main_layout.addWidget(scroll)
        
        # Button row - ONLY Reset button now (Save removed for auto-save)
        btn_layout = QHBoxLayout()
        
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
        
        main_layout.addLayout(btn_layout)
        
        # Update initial state of dependent features
        self._update_dependent_states()
        
        # Initialization complete
        self._initializing = False
    
    def _get_feature_dependencies_from_memory(self, feature_id):
        """Get list of features that depend on this feature (from pending groups)"""
        dependents = []
        
        for group_id, group_data in self.pending_groups.items():
            for fid, feature_data in group_data['features'].items():
                if feature_id in feature_data.get('dependencies', []):
                    dependents.append(fid)
        
        return dependents
    
    def _update_dependent_states(self):
        """Update the enabled state of all dependent features based on their parents"""
        for feature_id, widget in self.feature_widgets.items():
            # Find dependencies for this feature
            for group_id, group_data in self.pending_groups.items():
                if feature_id in group_data['features']:
                    dependencies = group_data['features'][feature_id].get('dependencies', [])
                    if dependencies:
                        # Check if all dependencies are enabled
                        all_deps_enabled = True
                        for dep in dependencies:
                            if dep in self.feature_widgets:
                                if not self.feature_widgets[dep].get_checked():
                                    all_deps_enabled = False
                                    break
                        
                        # Enable/disable the dependent widget
                        widget.set_enabled_state(all_deps_enabled)
                    break
    
    def _on_feature_changed(self, feature_id, is_checked):
        """Handle feature toggle change with AUTO-SAVE"""
        # Ignore spurious events during initialization
        if self._initializing:
            return
        
        # Update PENDING internal state
        for group_id, group_data in self.pending_groups.items():
            if feature_id in group_data['features']:
                self.pending_groups[group_id]['features'][feature_id]['enabled'] = is_checked
                break
        
        # If enabling, auto-enable dependencies (parents)
        if is_checked:
            for group_id, group_data in self.pending_groups.items():
                if feature_id in group_data['features']:
                    dependencies = group_data['features'][feature_id].get('dependencies', [])
                    for dep in dependencies:
                        if dep in self.feature_widgets:
                            # Update widget AND pending internal state
                            self.feature_widgets[dep].set_checked(True)
                            for dep_group_id, dep_group_data in self.pending_groups.items():
                                if dep in dep_group_data['features']:
                                    self.pending_groups[dep_group_id]['features'][dep]['enabled'] = True
                                    break
                    break
        
        # If disabling, auto-disable any dependent features (children)
        else:
            dependents = self._get_feature_dependencies_from_memory(feature_id)
            for dep in dependents:
                if dep in self.feature_widgets:
                    # Auto-disable the dependent checkbox
                    self.feature_widgets[dep].set_checked(False)
                    # Disable the checkbox UI (gray it out)
                    self.feature_widgets[dep].set_enabled_state(False)
                    # Update pending internal state
                    for dep_group_id, dep_group_data in self.pending_groups.items():
                        if dep in dep_group_data['features']:
                            self.pending_groups[dep_group_id]['features'][dep]['enabled'] = False
                            break
        
        # Update enabled state of all dependents based on parent state
        self._update_dependent_states()
        
        # AUTO-SAVE: Save immediately after each change
        self.save_settings()
    
    def reset_defaults(self):
        """Reset to default settings with auto-save"""
        # Qt6/Qt5 compatible message box
        try:
            reply = QMessageBox.question(
                self,
                "Reset to Defaults",
                "Reset all features to their default settings?",
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
            )
            yes_button = QMessageBox.StandardButton.Yes
        except AttributeError:
            reply = QMessageBox.question(
                self,
                "Reset to Defaults",
                "Reset all features to their default settings?",
                QMessageBox.Yes | QMessageBox.No
            )
            yes_button = QMessageBox.Yes
        
        if reply == yes_button:
            # Reset pending_groups to defaults from FEATURE_GROUPS
            self.pending_groups = copy.deepcopy(FEATURE_GROUPS)
            
            # Update widgets to reflect default state
            for group_id, group_data in self.pending_groups.items():
                for feature_id, feature_data in group_data['features'].items():
                    if feature_id in self.feature_widgets:
                        self.feature_widgets[feature_id].set_checked(feature_data['enabled'])
            
            # Update dependent states
            self._update_dependent_states()
            
            # AUTO-SAVE the reset
            self.save_settings()
            tooltip("Reset to defaults and saved!")
    
    def save_settings(self):
        """Save current pending settings to file (called automatically now)"""
        try:
            # Save the pending_groups (which have all our changes)
            if save_grouped_toggles(self.pending_groups):
                # CRITICAL: Reload from disk to ensure consistency
                # This ensures we're always working from the actual saved state
                self.saved_groups = load_grouped_toggles()
                self.pending_groups = copy.deepcopy(self.saved_groups)
                tooltip("✓ Feature saved", period=1000)
            else:
                print("[AttendingAI] Warning: Failed to save feature settings")
        except Exception as e:
            print(f"[AttendingAI] Error saving settings: {e}")
            import traceback
            traceback.print_exc()


def create_reorganized_features_tab(parent=None):
    """Create and return the reorganized features tab"""
    try:
        tab = ReorganizedFeaturesTab(parent)
        return tab
    except Exception as e:
        print(f"[AttendingAI] ERROR creating reorganized features tab: {e}")
        import traceback
        traceback.print_exc()
        
        # Return error widget
        tab = QWidget()
        layout = QVBoxLayout(tab)
        error_label = QLabel(
            f"Error creating features tab:\n\n{str(e)}\n\n"
            "Check the Anki console for details."
        )
        error_label.setWordWrap(True)
        error_label.setStyleSheet("color: #e74c3c; padding: 20px;")
        layout.addWidget(error_label)
        return tab