"""
Integrated UI Mode for AttendingAI
Attempts to embed assessment directly in Anki's reviewer interface
"""

from aqt.qt import (QWidget, QVBoxLayout, QHBoxLayout, QLabel, QTextEdit, QPushButton,
                    QMessageBox, QCheckBox, QApplication, QFrame, QScrollArea, QSplitter,
                    QSizeGrip, QSizePolicy, Qt)
from aqt.utils import tooltip, showWarning
from aqt import mw
from aqt.operations import QueryOp  # For background operations (prevent UI freezing)
from .grader import grade_freeform
from .compat import (update_note_compat, 
                     get_card_question, get_card_answer)
from .progress_messages import create_rotating_progress_dialog
from .ui_modes import load_auto_flip_setting

# Try to import multimodal support
try:
    from .multimodal_grader import grade_with_images, check_multimodal_support, is_image_occlusion_card
    MULTIMODAL_AVAILABLE = True
except ImportError:
    MULTIMODAL_AVAILABLE = False
    is_image_occlusion_card = lambda card: False
    print("[AttendingAI] Multimodal support not available")

# Try to import analytics
try:
    from .analytics import log_assessment, get_recent_assessments
    ANALYTICS_AVAILABLE = True
except ImportError:
    ANALYTICS_AVAILABLE = False
    print("[AttendingAI] Analytics not available")

# Try to import feature toggles
try:
    from .grouped_feature_toggles import is_enabled
    TOGGLES_AVAILABLE = True
except ImportError:
    TOGGLES_AVAILABLE = False
    is_enabled = lambda x: True  # Default to enabled if toggles not available
    print("[AttendingAI] Feature toggles not available")

def _get_card_data(reviewer):
    """Extract question and answer from current card"""
    card = reviewer.card
    if not card:
        return None, None, None, None
    
    note = card.note()
    
    # Get rendered question and answer using compatibility functions
    question = get_card_question(card)
    answer = get_card_answer(card)
    
    return question, answer, note, card

class IntegratedAssessmentWidget(QWidget):
    """Widget that integrates into Anki's reviewer"""
    
    def __init__(self, reviewer, parent=None):
        super().__init__(parent)
        self.reviewer = reviewer
        self.card = reviewer.card
        self.note = self.card.note() if self.card else None
        
        # Set object name for registry lookup
        self.setObjectName("AttendingAI_IntegratedAssessmentWidget")
        
        # Get card data
        self.q, self.a, self.note, self.card = _get_card_data(reviewer)
        
        if not self.card:
            showWarning("No card is currently being reviewed.")
            return
        
        self.setup_ui()
        self.setup_state()
        
        # Load and apply saved height
        saved_height = self._load_height_preference()
        self.setFixedHeight(saved_height)
    
    def setup_ui(self):
        """Setup the integrated UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        
        # Resize handle at top (always visible, centered)
        resize_layout = QHBoxLayout()
        resize_layout.addStretch()
        
        self.resize_handle = QLabel("⋮⋮⋮")
        self.resize_handle.setStyleSheet("""
            QLabel {
                background-color: #95a5a6;
                color: #666;
                padding: 2px 12px;
                font-size: 10pt;
                border-radius: 3px;
            }
            QLabel:hover {
                background-color: #7f8c8d;
            }
        """)
        self.resize_handle.setToolTip("Drag to resize")
        
        # Set alignment (Qt6/Qt5 compatible)
        try:
            self.resize_handle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        except AttributeError:
            self.resize_handle.setAlignment(Qt.AlignCenter)
        
        # Set cursor (Qt6/Qt5 compatible)
        try:
            self.resize_handle.setCursor(Qt.CursorShape.SizeVerCursor)
        except AttributeError:
            self.resize_handle.setCursor(Qt.SizeVerCursor)
        
        # Track drag state
        self.dragging = False
        self.drag_start_y = 0
        self.drag_start_height = 0
        
        resize_layout.addWidget(self.resize_handle)
        resize_layout.addStretch()
        layout.addLayout(resize_layout)
        
        # Title
        title = QLabel("AttendingAI Assessment")
        title.setStyleSheet("font-weight: bold; font-size: 11pt; color: #fcfcfc;")
        layout.addWidget(title)
        
        # Instructions
        self.has_images = '<img' in self.q.lower() if self.q else False
        self.is_io_card = is_image_occlusion_card(self.card) if (self.has_images and MULTIMODAL_AVAILABLE) else False
        self.can_use_multimodal = (
            self.has_images and
            MULTIMODAL_AVAILABLE and
            self.is_io_card and
            is_enabled("enable_image_understanding")
        )
        if self.can_use_multimodal:
            instructions = QLabel("Type your answer below. Images detected.")
            instructions.setStyleSheet("color: #0066cc; font-size: 9pt;")
        elif self.has_images and MULTIMODAL_AVAILABLE:
            instructions = QLabel("Type your answer below. Images detected - using text-only grading.")
            instructions.setStyleSheet("color: #444444; font-size: 9pt;")
        else:
            instructions = QLabel("Type your free-form answer below:")
            instructions.setStyleSheet("color: #444444; font-size: 9pt;")
        layout.addWidget(instructions)

        # COLLAPSIBLE INPUT SECTION
        self.input_section = QWidget()
        input_section_layout = QVBoxLayout(self.input_section)
        input_section_layout.setContentsMargins(0, 0, 0, 0)
        input_section_layout.setSpacing(4)
        
        # Input toggle button (initially hidden)
        self.input_toggle_btn = QPushButton("▶ Your Answer")
        self.input_toggle_btn.setFlat(True)
        self.input_toggle_btn.setStyleSheet("""
            QPushButton {
                text-align: left;
                padding: 4px;
                background-color: #444;
                border: none;
                color: white;
                font-weight: bold;
                font-size: 9pt;
            }
            QPushButton:hover {
                background-color: #555;
            }
        """)
        self.input_toggle_btn.clicked.connect(self.toggle_input_section)
        self.input_toggle_btn.setVisible(False)
        input_section_layout.addWidget(self.input_toggle_btn)
        
        # Input content (collapsible)
        self.input_content = QWidget()
        input_content_layout = QVBoxLayout(self.input_content)
        input_content_layout.setContentsMargins(0, 0, 0, 0)
        
        # Answer input
        self.answer_input = QTextEdit()
        self.answer_input.setAcceptRichText(False)
        self.answer_input.setPlaceholderText("Write your answer here…")
        self.answer_input.setMaximumHeight(80)
        self.answer_input.setStyleSheet("""
            QTextEdit {
                border: 1px solid #bdc3c7;
                border-radius: 4px;
                padding: 4px;
                font-size: 9pt;
            }
        """)
        input_content_layout.addWidget(self.answer_input)
        
        input_section_layout.addWidget(self.input_content)
        layout.addWidget(self.input_section)
        
        # Multimodal checkbox (if images detected)
        self.use_multimodal = None
        if self.can_use_multimodal:
            self.use_multimodal = QCheckBox("Use image interpretation")
            self.use_multimodal.setChecked(True)
            self.use_multimodal.setStyleSheet("font-size: 9pt;")
            
            # Check if model supports it
            supported, msg = check_multimodal_support()
            if not supported:
                self.use_multimodal.setChecked(False)
                warning_label = QLabel(f"⚠️ {msg}")
                warning_label.setStyleSheet("color: orange; font-size: 8pt;")
                layout.addWidget(warning_label)
            
            layout.addWidget(self.use_multimodal)
        
        # Button row
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(4)
        
        self.assess_btn = QPushButton("Assess")
        self.assess_btn.setStyleSheet("""
            QPushButton {
                background-color: #3498db;
                color: white;
                border: none;
                padding: 4px 12px;
                font-weight: bold;
                font-size: 9pt;
                border-radius: 3px;
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
            QPushButton:disabled {
                background-color: #bdc3c7;
            }
        """)
        
        self.close_btn = QPushButton("Close")
        self.close_btn.setStyleSheet("""
            QPushButton {
                background-color: #95a5a6;
                color: white;
                border: none;
                padding: 4px 12px;
                font-size: 9pt;
                border-radius: 3px;
            }
            QPushButton:hover {
                background-color: #7f8c8d;
            }
        """)
        
        self.assess_btn.setToolTip("Grade your answer with AI feedback")
        self.close_btn.setToolTip("Close assessment dialog")
        
        btn_layout.addWidget(self.assess_btn)
        btn_layout.addStretch()
        btn_layout.addWidget(self.close_btn)
        layout.addLayout(btn_layout)
        
        # Results area (initially hidden)
        self.results_frame = QFrame()
        try:
            self.results_frame.setFrameStyle(Qt.FrameShape.Box)
        except AttributeError:
            self.results_frame.setFrameStyle(1)
        self.results_frame.setStyleSheet("""
            QFrame {
                border: 1px solid #bdc3c7;
                border-radius: 4px;
                background-color: #444;
            }
        """)
        self.results_frame.setVisible(False)
        
        results_layout = QVBoxLayout(self.results_frame)
        results_layout.setContentsMargins(8, 8, 8, 8)
        
        # PHASE 1C: Replace single QTextEdit with collapsible sections
        # Create container for collapsible sections
        self.results_container = QWidget()
        self.results_sections_layout = QVBoxLayout(self.results_container)
        self.results_sections_layout.setContentsMargins(0, 0, 0, 0)
        self.results_sections_layout.setSpacing(2)

        # Create collapsible sections (5 total, added RAG sources)
        self.sections = {}
        section_configs = [
            ("summary", "📊 Score & Summary", True),           # Default open
            ("reasoning", "💭 Reasoning & Context", True),     # Default open
            ("feedback", "🔧 Corrections & Omissions", True),  # Default open
            ("learning", "📚 Learning Objectives", False),     # Default closed
            ("sources", "🔍 RAG Sources", False)               # Default closed
        ]

        for section_id, title, default_open in section_configs:
            # Create header button (following deck_settings_manager pattern)
            arrow = "▼" if default_open else "▶"
            header_btn = QPushButton(f"{arrow} {title}")
            header_btn.setStyleSheet("""
                QPushButton {
                    text-align: left;
                    padding: 5px;
                    background-color: #34495e;
                    color: white;
                    border: none;
                    font-weight: bold;
                    font-size: 9pt;
                }
                QPushButton:hover {
                    background-color: #2c3e50;
                }
            """)

            # Create content widget
            content_widget = QWidget()
            content_layout = QVBoxLayout(content_widget)
            content_layout.setContentsMargins(5, 5, 5, 5)

            # Create QTextEdit for content
            content_text = QTextEdit()
            content_text.setReadOnly(True)
            content_text.setMaximumHeight(200)  # Max height per section
            content_text.setStyleSheet("""
                QTextEdit {
                    border: none;
                    background-color: #333;
                    color: #fcfcfc;
                    font-size: 9pt;
                    font-family: 'Courier New', monospace;
                }
            """)
            content_layout.addWidget(content_text)
            content_widget.setVisible(default_open)

            # Toggle handler using closure to capture variables
            def make_toggle_handler(btn, widget, section_title):
                def toggle():
                    is_visible = widget.isVisible()
                    widget.setVisible(not is_visible)
                    arrow_symbol = "▼" if not is_visible else "▶"
                    btn.setText(f"{arrow_symbol} {section_title}")
                return toggle

            header_btn.clicked.connect(make_toggle_handler(header_btn, content_widget, title))

            # Store references
            self.sections[section_id] = {
                'button': header_btn,
                'widget': content_widget,
                'text': content_text
            }

            # Add to layout
            self.results_sections_layout.addWidget(header_btn)
            self.results_sections_layout.addWidget(content_widget)

        # Add stretch to push sections to top
        self.results_sections_layout.addStretch()

        # Wrap in scroll area
        scroll_area = QScrollArea()
        scroll_area.setWidget(self.results_container)
        scroll_area.setWidgetResizable(True)
        scroll_area.setStyleSheet("border: none;")

        results_layout.addWidget(scroll_area)
        
        # Action buttons (initially hidden)
        self.action_layout = QHBoxLayout()
        
        self.save_btn = QPushButton("Save")
        self.save_btn.setStyleSheet("""
            QPushButton {
                background-color: #27ae60;
                color: white;
                border: none;
                padding: 3px 8px;
                font-size: 8pt;
                border-radius: 2px;
            }
            QPushButton:hover:!disabled {
                background-color: #229954;
            }
            QPushButton:disabled {
                background-color: #bdc3c7;
            }
        """)
        
        self.undo_btn = QPushButton("Undo")
        self.undo_btn.setStyleSheet("""
            QPushButton {
                background-color: #e74c3c;
                color: white;
                border: none;
                padding: 3px 8px;
                font-size: 8pt;
                border-radius: 2px;
            }
            QPushButton:hover:!disabled {
                background-color: #c0392b;
            }
            QPushButton:disabled {
                background-color: #bdc3c7;
            }
        """)
        
        self.tutor_btn = QPushButton("Tutor Mode")
        self.tutor_btn.setStyleSheet("""
            QPushButton {
                background-color: #27ae60;
                color: white;
                border: none;
                padding: 3px 8px;
                font-size: 8pt;
                border-radius: 2px;
            }
            QPushButton:hover:!disabled {
                background-color: #229954;
            }
            QPushButton:disabled {
                background-color: #bdc3c7;
            }
        """)
        
        self.history_btn = QPushButton("📜")
        self.history_btn.setEnabled(False)
        self.history_btn.setStyleSheet("""
            QPushButton {
                background-color: #9b59b6;
                color: white;
                border: none;
                padding: 3px 8px;
                font-size: 8pt;
                border-radius: 2px;
            }
            QPushButton:hover:!disabled {
                background-color: #8e44ad;
            }
            QPushButton:disabled {
                background-color: #bdc3c7;
            }
        """)
        self.history_btn.setToolTip("View past assessments for this card")
        
        show_history_btn = TOGGLES_AVAILABLE and is_enabled('feedback_history')
        if not show_history_btn:
            self.history_btn.setVisible(False)
        
        self.save_btn.setToolTip("Save feedback to note")
        self.undo_btn.setToolTip("Remove assessment and clear results")
        self.tutor_btn.setToolTip("Chat with AI tutor about your assessment")
        
        self.action_layout.addWidget(self.save_btn)
        self.action_layout.addWidget(self.undo_btn)
        self.action_layout.addWidget(self.history_btn)
        self.action_layout.addWidget(self.tutor_btn)
        self.action_layout.addStretch()
        
        results_layout.addLayout(self.action_layout)
        layout.addWidget(self.results_frame)
    
    def setup_state(self):
        """Setup state tracking"""
        self.state = {
            'has_results': False,
            'has_saved': False,
            'last_user_answer': '',
            'last_assessment_id': None,
            'showing_results': False,
            'last_assessment_result': None
        }
        
        # Connect signals
        self.assess_btn.clicked.connect(self.run_assessment)
        self.save_btn.clicked.connect(self.save_feedback)
        self.undo_btn.clicked.connect(self.undo_assessment)
        self.history_btn.clicked.connect(self.show_history)  # NEW LINE
        self.tutor_btn.clicked.connect(self.open_tutor_mode)
        self.close_btn.clicked.connect(self.hide)

        # Connect resize handle mouse events
        self.resize_handle.mousePressEvent = self.start_resize
        self.resize_handle.mouseMoveEvent = self.do_resize
        self.resize_handle.mouseReleaseEvent = self.end_resize
        
        # Connect to Anki hooks for auto-close
        self._setup_auto_close_hooks()
        
        self.update_button_states()
    
    def toggle_input_section(self):
        """Toggle visibility of input section content"""
        is_collapsed = not self.input_content.isVisible()
        self.input_content.setVisible(is_collapsed)
        
        # Update toggle button text
        if is_collapsed:
            self.input_toggle_btn.setText("▼ Your Answer")
        else:
            self.input_toggle_btn.setText("▶ Your Answer")

    def _setup_auto_close_hooks(self):
        """Setup hooks to auto-close when user navigates away"""
        try:
            from aqt import gui_hooks, mw
            
            # Hook into card changes (when user moves to next card)
            gui_hooks.reviewer_did_show_question.append(self._on_card_changed)
            
            # Hook into main window state changes (works across all versions)
            gui_hooks.state_did_change.append(self._on_state_changed)
            
            # Store the hooks so we can remove them later
            self._hooks_connected = True
            print("[AttendingAI] Auto-close hooks connected successfully")
            
        except Exception as e:
            print(f"[AttendingAI] Could not setup auto-close hooks: {e}")
            self._hooks_connected = False
    
    def _on_card_changed(self, card):
        """Called when the card changes (user moved to next card)"""
        if hasattr(self, '_hooks_connected') and self._hooks_connected:
            self.hide()
    
    def _on_state_changed(self, new_state, old_state):
        """Called when Anki's state changes (e.g., reviewer -> deck browser)"""
        if hasattr(self, '_hooks_connected') and self._hooks_connected:
            # Close when leaving reviewer state
            if old_state == "review" and new_state != "review":
                self.hide()
                print(f"[AttendingAI] Integrated UI closed: state changed from {old_state} to {new_state}")
    
    def __del__(self):
        """Clean up hooks when widget is destroyed"""
        try:
            if hasattr(self, '_hooks_connected') and self._hooks_connected:
                from aqt import gui_hooks
                gui_hooks.reviewer_did_show_question.remove(self._on_card_changed)
                gui_hooks.state_did_change.remove(self._on_state_changed)
        except:
            pass
    
    def update_button_states(self):
        """Update button states based on current state"""
        if self.state['has_results']:
            self.save_btn.setEnabled(True)
            self.undo_btn.setEnabled(True)
            self.history_btn.setEnabled(True)
            # Show tutor button only if tutor mode is enabled
            if is_enabled('tutor_mode'):
                self.tutor_btn.setEnabled(True)
                self.tutor_btn.setVisible(True)
            else:
                self.tutor_btn.setEnabled(False)
                self.tutor_btn.setVisible(False)
        else:
            self.save_btn.setEnabled(False)
            self.undo_btn.setEnabled(False)
            self.history_btn.setEnabled(False)
            self.tutor_btn.setEnabled(False)
            self.tutor_btn.setVisible(False)
    
    def run_assessment(self):
        """Run the assessment using background operations (prevents UI freezing)"""
        user_text = self.answer_input.toPlainText().strip()

        if not user_text:
            QMessageBox.warning(self, "Empty Answer",
                              "Please write an answer before assessing.")
            return

        # Store the user answer
        self.state['last_user_answer'] = user_text

        # Determine if we should use multimodal grading
        use_images = (
            self.can_use_multimodal and
            self.use_multimodal and
            self.use_multimodal.isChecked()
        )

        # Create progress indicator
        self.assess_btn.setText("Processing...")
        self.assess_btn.setEnabled(False)
        self.answer_input.setEnabled(False)

        # Create rotating progress dialog
        progress = create_rotating_progress_dialog(self)
        progress.show()

        # ============================================================================
        # BACKGROUND OPERATION (Phase 1.4)
        # ============================================================================
        # Run grading in background thread to prevent UI freezing
        # Per Anki docs: any operation >100ms should use QueryOp

        def background_grading_op(col):
            """Background operation: perform grading (runs in separate thread)"""
            try:
                # Call the appropriate grader
                if use_images:
                    print("[AttendingAI] Using multimodal grading")
                    result = grade_with_images(
                        question=self.q,
                        official_answer=self.a,
                        user_answer=user_text,
                        question_html=self.q,
                        card=self.card
                    )
                else:
                    print("[AttendingAI] Using text-only grading")
                    result = grade_freeform(
                        question=self.q,
                        official_answer=self.a,
                        user_answer=user_text,
                        deck_id=self.card.did,
                        card=self.card
                    )
                return result
            except Exception as e:
                # Return error in result format
                return {"error": str(e)}

        def on_grading_success(result):
            """Success callback: process results (runs on main thread)"""
            try:
                if "error" in result:
                    # PHASE 1C: Display error in summary section
                    self.sections['summary']['text'].setPlainText(f"Error: {result['error']}")
                    self.sections['summary']['widget'].setVisible(True)
                    # Hide other sections on error
                    for section_id in ['reasoning', 'feedback', 'learning']:
                        self.sections[section_id]['widget'].setVisible(False)
                        self.sections[section_id]['button'].setVisible(False)
                    self.state['has_results'] = False
                    self.state['last_assessment_id'] = None
                else:
                    # PHASE 1C: Populate collapsible sections instead of format_results
                    self._populate_results_sections(result)
                    self.state['has_results'] = True

                    # Store assessment result for tutor mode
                    self.state['last_assessment_result'] = result

                    # Auto-tag if enabled
                    try:
                        from .feature_toggles import is_enabled as check_enabled
                        if check_enabled('auto_tagging'):
                            from .auto_tagging import auto_tag_card
                            auto_tag_card(self.card, result.get('score', 0))
                    except Exception as e:
                        print(f"[AttendingAI] Auto-tagging error: {e}")

                    # Log to analytics if enabled
                    try:
                        from .feature_toggles import is_enabled as check_enabled
                        if check_enabled('analytics') and ANALYTICS_AVAILABLE:
                            from .analytics import log_assessment
                            log_assessment(self.card, self.card.did, result, user_text)

                            # Retrieve the assessment ID for undo functionality
                            try:
                                import sqlite3
                                from pathlib import Path
                                from .analytics import get_user_data_dir

                                db_path = get_user_data_dir() / "analytics.db"

                                conn = sqlite3.connect(str(db_path))
                                cursor = conn.cursor()
                                cursor.execute("""
                                    SELECT id FROM assessments
                                    WHERE card_id = ?
                                    ORDER BY timestamp DESC
                                    LIMIT 1
                                """, (self.card.id,))
                                result_row = cursor.fetchone()
                                if result_row:
                                    self.state['last_assessment_id'] = result_row[0]
                                conn.close()
                                print(f"[AttendingAI] Assessment logged with ID: {self.state['last_assessment_id']}")
                            except Exception as e:
                                print(f"[AttendingAI] Could not retrieve assessment ID: {e}")

                    except Exception as e:
                        print(f"[AttendingAI] Warning: Could not log assessment: {e}")

                    # Tutor mode is now only available via button click
                    # (Auto-show removed per user request)

                # Show results, collapse input
                self.results_frame.setVisible(True)

                # Make input collapsible
                self.input_toggle_btn.setVisible(True)
                self.input_toggle_btn.setText("▶ Your Answer")
                self.input_content.setVisible(False)

                self.state['has_results'] = True
                self.state['showing_results'] = True

                self.update_button_states()

                # Auto-flip if enabled
                if load_auto_flip_setting():
                    try:
                        # Check if card is showing answer side
                        if hasattr(self.reviewer, 'state') and self.reviewer.state == "answer":
                            pass  # Already showing answer
                        else:
                            # Try to flip to answer side
                            self.reviewer._showAnswer()
                            print("[AttendingAI] Auto-flipped card to show answer")
                    except Exception as e:
                        print(f"[AttendingAI] Could not auto-flip card: {e}")

            except Exception as e:
                # PHASE 1C: Display error in summary section
                self.sections['summary']['text'].setPlainText(f"Unexpected Error in success callback: {str(e)}")
                self.sections['summary']['widget'].setVisible(True)
                # Hide other sections on error
                for section_id in ['reasoning', 'feedback', 'learning']:
                    self.sections[section_id]['widget'].setVisible(False)
                    self.sections[section_id]['button'].setVisible(False)
                self.state['has_results'] = False
                self.state['last_assessment_id'] = None
                self.results_frame.setVisible(True)
                self.state['showing_results'] = True
                self.update_button_states()
            finally:
                # Close progress dialog and reset UI
                try:
                    progress.close()
                except:
                    pass

                self.assess_btn.setText("Assess")
                self.assess_btn.setEnabled(True)
                self.answer_input.setEnabled(True)

        def on_grading_failure(exception):
            """Failure callback: handle errors (runs on main thread)"""
            try:
                error_msg = f"Grading Error: {str(exception)}"
                print(f"[AttendingAI] {error_msg}")
                # PHASE 1C: Display error in summary section
                self.sections['summary']['text'].setPlainText(error_msg)
                self.sections['summary']['widget'].setVisible(True)
                # Hide other sections on error
                for section_id in ['reasoning', 'feedback', 'learning']:
                    self.sections[section_id]['widget'].setVisible(False)
                    self.sections[section_id]['button'].setVisible(False)
                self.state['has_results'] = False
                self.state['last_assessment_id'] = None
                self.results_frame.setVisible(True)
                self.state['showing_results'] = True
                self.update_button_states()
            finally:
                # Close progress dialog and reset UI
                try:
                    progress.close()
                except:
                    pass

                self.assess_btn.setText("Assess")
                self.assess_btn.setEnabled(True)
                self.answer_input.setEnabled(True)

        # Run background operation
        QueryOp(
            parent=self,
            op=background_grading_op,
            success=on_grading_success
        ).failure(on_grading_failure).run_in_background()

    def _populate_results_sections(self, result):
        """
        PHASE 1C: Populate collapsible sections with grading results

        Args:
            result: Dict containing grading results with keys: score, percent, verdict,
                   reasoning, explanation, omissions, corrections, teaching_points,
                   matching_los, lo_explanation, flags, confidence
        """
        score = result.get('score', 0)
        percent = result.get('percent', 0)

        # PHASE 2: Force sections visible for low scores
        force_all_sections_visible = score < 4

        # SECTION 1: Score & Summary
        summary_lines = []
        emoji = "🟢" if score >= 4 else "🟡" if score >= 3 else "🔴"
        summary_lines.append("=" * 60)
        summary_lines.append(f"{emoji} SCORE: {score}/5 ({percent}%)")
        summary_lines.append("=" * 60)
        summary_lines.append("")
        summary_lines.append(result.get('verdict', 'No verdict provided'))
        self.sections['summary']['text'].setPlainText('\n'.join(summary_lines))
        self.sections['summary']['widget'].setVisible(True)

        # SECTION 2: Reasoning & Context
        reasoning_lines = []
        reasoning = result.get('reasoning', '')
        explanation = result.get('explanation', '')

        if reasoning:
            reasoning_lines.append("💭 REASONING:")
            reasoning_lines.append(reasoning)
            reasoning_lines.append("")

        if explanation:
            reasoning_lines.append("📝 ADDITIONAL CONTEXT:")
            reasoning_lines.append(explanation)

        if reasoning_lines:
            self.sections['reasoning']['text'].setPlainText('\n'.join(reasoning_lines))
            self.sections['reasoning']['widget'].setVisible(True)
            self.sections['reasoning']['button'].setVisible(True)
        elif force_all_sections_visible:
            # PHASE 2: Show placeholder for low scores when no reasoning provided
            placeholder = "💭 REASONING:\n(No detailed reasoning provided by grader)"
            self.sections['reasoning']['text'].setPlainText(placeholder)
            self.sections['reasoning']['widget'].setVisible(True)
            self.sections['reasoning']['button'].setVisible(True)
        else:
            # Hide section if no content and score is good
            self.sections['reasoning']['widget'].setVisible(False)
            self.sections['reasoning']['button'].setVisible(False)

        # SECTION 3: Corrections & Omissions
        feedback_lines = []
        corrections = result.get('corrections', [])
        omissions = result.get('omissions', [])
        teaching_points = result.get('teaching_points', [])

        if corrections:
            feedback_lines.append("🔧 CORRECTIONS NEEDED:")
            for i, correction in enumerate(corrections, 1):
                feedback_lines.append(f"  {i}. {correction}")
            feedback_lines.append("")

        if omissions:
            feedback_lines.append("📋 KEY OMISSIONS:")
            for i, omission in enumerate(omissions, 1):
                feedback_lines.append(f"  {i}. {omission}")
            feedback_lines.append("")

        if teaching_points:
            # Determine gap level based on score
            if score < 3:
                gap_level = "Priority Learning Areas"
            elif score == 3:
                gap_level = "Review These Concepts"
            else:
                gap_level = "Minor Refinements"

            feedback_lines.append(f"⚠️ LEARNING GAPS ({gap_level}):")
            for i, point in enumerate(teaching_points, 1):
                feedback_lines.append(f"  {i}. {point}")

        if feedback_lines:
            self.sections['feedback']['text'].setPlainText('\n'.join(feedback_lines))
            self.sections['feedback']['widget'].setVisible(True)
            self.sections['feedback']['button'].setVisible(True)
        elif force_all_sections_visible:
            # PHASE 2: Show helpful message for low scores when LLM provides no feedback
            placeholder_lines = []
            placeholder_lines.append("⚠️ AREAS NEEDING IMPROVEMENT:")
            placeholder_lines.append("")
            placeholder_lines.append("The grader identified issues with your answer but did not")
            placeholder_lines.append("provide specific corrections or omissions.")
            placeholder_lines.append("")
            placeholder_lines.append("Review the verdict above and compare your answer to the")
            placeholder_lines.append("desired answer to identify what needs improvement.")

            self.sections['feedback']['text'].setPlainText('\n'.join(placeholder_lines))
            self.sections['feedback']['widget'].setVisible(True)
            self.sections['feedback']['button'].setVisible(True)
        else:
            # Hide section if no content and score is good
            self.sections['feedback']['widget'].setVisible(False)
            self.sections['feedback']['button'].setVisible(False)

        # SECTION 4: Learning Objectives
        learning_lines = []
        matching_los = result.get('matching_los', [])
        lo_explanation = result.get('lo_explanation', '')

        if matching_los:
            learning_lines.append("📚 LEARNING OBJECTIVE(S):")
            for lo in matching_los:
                learning_lines.append(f"  • {lo}")
            learning_lines.append("")

            if lo_explanation:
                learning_lines.append("How this aligns:")
                learning_lines.append(lo_explanation)

        if learning_lines:
            self.sections['learning']['text'].setPlainText('\n'.join(learning_lines))
            self.sections['learning']['widget'].setVisible(False)  # Default closed
            self.sections['learning']['button'].setVisible(True)
        else:
            # Hide section if no content
            self.sections['learning']['widget'].setVisible(False)
            self.sections['learning']['button'].setVisible(False)

        # SECTION 5: RAG Sources
        rag_meta = result.get('rag_metadata', {}) or {}
        sources = rag_meta.get('sources_used', [])
        if sources:
            source_lines = ["RAG SOURCES:"]
            for src in sources:
                source_lines.append(f"  • {src}")
            if rag_meta.get('method'):
                source_lines.append(f"Method: {rag_meta.get('method')}")
            self.sections['sources']['text'].setPlainText('\n'.join(source_lines))
            self.sections['sources']['widget'].setVisible(False)  # default closed
            self.sections['sources']['button'].setVisible(True)
        else:
            self.sections['sources']['widget'].setVisible(False)
            self.sections['sources']['button'].setVisible(False)

    def save_feedback(self):
        """Save feedback to the note"""
        if not self.state['has_results']:
            return

        # PHASE 1C: Collect text from all sections
        feedback_parts = []
        for section_id in ['summary', 'reasoning', 'feedback', 'learning', 'sources']:
            if self.sections[section_id]['widget'].isVisible():
                section_text = self.sections[section_id]['text'].toPlainText()
                if section_text:
                    feedback_parts.append(section_text)

        feedback_text = '\n\n'.join(feedback_parts)
        if not feedback_text:
            return
        
        try:
            from .field_configuration import get_feedback_field
            
            target_field = get_feedback_field(self.note.note_type()['name'])
            
            note_fields = list(self.note.keys())
            if target_field not in note_fields:
                QMessageBox.information(
                    self,
                    "Field Not Found",
                    f"The configured field '{target_field}' was not found in this note type.\n\n"
                    f"Available fields:\n\n" + "\n".join(f"• {f}" for f in note_fields)
                )
                return
            
            import datetime
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            
            existing = self.note[target_field]
            separator = "\n\n---\n\n" if existing else ""
            
            self.note[target_field] = (
                f"{existing}{separator}**Assessment on {timestamp}**\n\n"
                f"{feedback_text}"
            )
            
            update_note_compat(self.note)
            self.state['has_saved'] = True
            
            tooltip("Feedback saved to note!", parent=self)
            
        except Exception as e:
            showWarning(f"Failed to save feedback: {str(e)}")

    def show_history(self):
        """Show assessment history for this card"""
        try:
            from .feature_toggles import is_enabled as check_enabled
            if not check_enabled('feedback_history'):
                QMessageBox.information(
                    self,
                    "Not Available",
                    "Assessment History is currently disabled.\n\nEnable it in Settings → Features."
                )
                return
        except:
            pass
        
        if not ANALYTICS_AVAILABLE:
            QMessageBox.information(self, "Not Available", "Assessment History is not available.")
            return
        
        try:
            from datetime import datetime
            recent = get_recent_assessments(card_id=self.card.id, limit=20)
            
            history_text = "ASSESSMENT HISTORY FOR THIS CARD\n"
            history_text += f"{'='*60}\n\n"
            
            if not recent:
                history_text += "No assessment history for this card."
            else:
                for i, assess in enumerate(recent, 1):
                    try:
                        time_str = datetime.fromisoformat(assess['timestamp']).strftime("%m/%d %H:%M")
                    except:
                        time_str = "?"
                    
                    score = assess['score']
                    percent = assess['percent']
                    verdict = assess['verdict']
                    
                    history_text += f"{i}. {time_str} - Score: {score}/5 ({percent}%)\n"
                    history_text += f"   {verdict}\n\n"
            
            QMessageBox.information(self, "Assessment History", history_text)
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Could not load history: {str(e)}")
    
    def undo_assessment(self):
        """Undo assessment - remove from note and analytics"""
        if not self.state['has_results']:
            QMessageBox.information(self, "Nothing to Undo", "There are no results to undo.")
            return
        
        confirm_msg = (
            "Clear this assessment and start over?\n\n"
            "Your answer and feedback will be removed from both the note and assessment history."
        )
        
        try:
            # PyQt6 style
            response = QMessageBox.question(
                self,
                "Undo Assessment",
                confirm_msg,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes
            )
            yes_button = QMessageBox.StandardButton.Yes
        except AttributeError:
            # PyQt5 style (older Anki)
            response = QMessageBox.question(
                self,
                "Undo Assessment",
                confirm_msg,
                QMessageBox.Yes | QMessageBox.No,
                QMessageBox.Yes
            )
            yes_button = QMessageBox.Yes
        
        if response != yes_button:
            return
        
        try:
            # If feedback was saved to note, remove it
            if self.state['has_saved']:
                try:
                    from .field_configuration import get_feedback_field
                    
                    target_field = get_feedback_field(self.note.note_type()['name'])
                    
                    if target_field in self.note:
                        current_content = self.note[target_field]
                        lines = current_content.split('\n')
                        
                        # Find the last occurrence of "**Assessment on"
                        last_assessment_idx = -1
                        for i in range(len(lines) - 1, -1, -1):
                            if '**Assessment on' in lines[i]:
                                last_assessment_idx = i
                                break
                        
                        if last_assessment_idx >= 2:
                            # Remove from separator before assessment
                            if last_assessment_idx >= 1 and lines[last_assessment_idx - 1].strip() == '---':
                                start_cut = last_assessment_idx - 1
                                if start_cut > 0 and lines[start_cut - 1] == '':
                                    start_cut -= 1
                                if start_cut > 0 and lines[start_cut - 1] == '':
                                    start_cut -= 1
                                
                                updated_content = '\n'.join(lines[:start_cut])
                            else:
                                updated_content = '\n'.join(lines[:last_assessment_idx])
                        else:
                            updated_content = current_content
                        
                        self.note[target_field] = updated_content
                        update_note_compat(self.note)
                        print("[AttendingAI] Removed feedback from note")
                except Exception as e:
                    print(f"[AttendingAI] Warning: Could not remove feedback from note: {e}")
            
            # Remove auto-tags if enabled
            try:
                from .feature_toggles import is_enabled as check_feature_enabled
                if check_feature_enabled('auto_tagging'):
                    from .auto_tagging import remove_auto_tags
                    remove_auto_tags(self.card)
                    print("[AttendingAI] Removed auto-tags from card")
            except Exception as e:
                print(f"[AttendingAI] Warning: Could not remove auto-tags: {e}")
            
            # Delete from analytics
            if ANALYTICS_AVAILABLE and self.state['last_assessment_id'] is not None:
                try:
                    import sqlite3
                    from pathlib import Path
                    
                    DB_PATH = Path(__file__).parent / "analytics.db"
                    
                    if DB_PATH.exists():
                        conn = sqlite3.connect(str(DB_PATH))
                        cursor = conn.cursor()
                        
                        # Delete the specific assessment by ID
                        cursor.execute("""
                            DELETE FROM assessments 
                            WHERE id = ?
                        """, (self.state['last_assessment_id'],))
                        
                        rows_deleted = cursor.rowcount
                        
                        conn.commit()
                        conn.close()
                        
                        if rows_deleted > 0:
                            print(f"[AttendingAI] Removed assessment ID {self.state['last_assessment_id']} from analytics")
                        else:
                            print(f"[AttendingAI] Warning: Assessment ID {self.state['last_assessment_id']} not found in database")
                except Exception as e:
                    print(f"[AttendingAI] Warning: Could not delete from analytics: {e}")
            
            # Clear UI
            self.answer_input.clear()
            # PHASE 1C: Clear all sections
            for section_id in ['summary', 'reasoning', 'feedback', 'learning']:
                self.sections[section_id]['text'].clear()
            self.results_frame.setVisible(False)
            
            # Reset input section
            self.input_toggle_btn.setVisible(False)
            self.input_content.setVisible(True)
            
            self.state['has_results'] = False
            self.state['has_saved'] = False
            self.state['last_user_answer'] = ''
            self.state['last_assessment_id'] = None
            self.state['showing_results'] = False
            
            self.update_button_states()
            
            tooltip("Assessment cleared and removed from history!", parent=self)
            print("[AttendingAI] Assessment completely undone")
            
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Could not undo assessment: {str(e)}")
    
    def open_tutor_mode(self):
        """Open tutor mode dialog with current assessment data"""
        if not self.state['has_results'] or not self.state['last_assessment_result']:
            QMessageBox.warning(self, "No Assessment", "Please complete an assessment first.")
            return
        
        try:
            from .tutor_mode import show_tutor_mode_dialog
            show_tutor_mode_dialog(
                self.reviewer, 
                self.state['last_assessment_result'], 
                self.state['last_user_answer'], 
                self.q, 
                self.a,
                self.card.id if self.card else None
            )
        except Exception as e:
            QMessageBox.warning(self, "Error", f"Could not open Tutor Mode: {str(e)}")
            print(f"[AttendingAI] Tutor mode error: {e}")
    
    def _load_height_preference(self):
        """Load saved height preference"""
        try:
            import json
            from pathlib import Path
            
            config_file = Path(__file__).parent / "integrated_ui_config.json"
            if config_file.exists():
                with open(config_file, 'r') as f:
                    config = json.load(f)
                    return config.get('height', 300)
        except:
            pass
        return 300  # Default height
    
    def _save_height_preference(self, height):
        """Save height preference"""
        try:
            import json
            from pathlib import Path
            
            config_file = Path(__file__).parent / "integrated_ui_config.json"
            config = {'height': height}
            with open(config_file, 'w') as f:
                json.dump(config, f)
        except:
            pass
    
    def start_resize(self, event):
        """Start resize drag"""
        self.dragging = True
        try:
            # Qt6 style
            self.drag_start_y = event.globalPosition().toPoint().y()
        except AttributeError:
            # Qt5 fallback
            self.drag_start_y = event.globalY()
        self.drag_start_height = self.height()
    
    def do_resize(self, event):
        """Handle resize drag"""
        if not self.dragging:
            return
        
        try:
            # Qt6 style
            current_y = event.globalPosition().toPoint().y()
        except AttributeError:
            # Qt5 fallback
            current_y = event.globalY()
        
        delta = self.drag_start_y - current_y
        new_height = self.drag_start_height + delta
        
        # Clamp between 200 and 600
        new_height = max(200, min(600, new_height))
        
        self.setFixedHeight(new_height)

        # PHASE 1C: Update section heights dynamically
        if hasattr(self, 'sections'):
            # Calculate available space for results (subtract padding/buttons)
            available_height = new_height - 180  # Reserve space for header/input/buttons
            section_height = max(100, min(300, available_height // 2))  # Split among sections
            for section_id in ['summary', 'reasoning', 'feedback', 'learning']:
                self.sections[section_id]['text'].setMaximumHeight(section_height)

    def end_resize(self, event):
        """End resize drag and save preference"""
        if self.dragging:
            self.dragging = False
            self._save_height_preference(self.height())

class ResizableIntegratedWidget(QWidget):
    """Wrapper widget that makes the Integrated UI resizable"""
    
    def __init__(self, reviewer, parent=None):
        super().__init__(parent)
        self.reviewer = reviewer
        
        # Load saved height preference
        self.saved_height = self._load_height_preference()
        
        self.setup_ui()
        self.setup_resize_handles()
    
    def setup_ui(self):
        """Setup the resizable UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        
        # Create the main integrated widget
        self.integrated_widget = IntegratedAssessmentWidget(self.reviewer, self)
        
        # Set initial height and size policy
        if self.saved_height:
            self.integrated_widget.setFixedHeight(self.saved_height)
        else:
            self.integrated_widget.setFixedHeight(300)  # Default height
        
        # Set size policy to prevent infinite expansion
        try:
            # Qt6 style
            self.integrated_widget.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
            self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        except AttributeError:
            # Qt5 fallback
            self.integrated_widget.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
            self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        
        layout.addWidget(self.integrated_widget)
    
    def setup_resize_handles(self):
        """Setup resize handles for manual resizing"""
        # Add a resize grip at the bottom
        self.resize_grip = QSizeGrip(self)
        self.resize_grip.setStyleSheet("""
            QSizeGrip {
                background-color: #555;
                border: 1px solid #777;
                width: 16px;
                height: 16px;
            }
            QSizeGrip:hover {
                background-color: #666;
            }
        """)
        
        # Position the grip at bottom right
        layout = self.layout()
        try:
            from aqt.qt import Qt
            layout.addWidget(self.resize_grip, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)
        except AttributeError:
            # Qt5 fallback
            from aqt.qt import Qt
            layout.addWidget(self.resize_grip, 0, Qt.AlignBottom | Qt.AlignRight)
    
    def _load_height_preference(self):
        """Load saved height preference"""
        try:
            import json
            from pathlib import Path
            
            config_file = Path(__file__).parent / "integrated_ui_config.json"
            if config_file.exists():
                with open(config_file, 'r') as f:
                    config = json.load(f)
                    return config.get('height', 300)
        except:
            pass
        return 300  # Default height
    
    def _save_height_preference(self, height):
        """Save height preference"""
        try:
            import json
            from pathlib import Path
            
            config_file = Path(__file__).parent / "integrated_ui_config.json"
            config = {'height': height}
            with open(config_file, 'w') as f:
                json.dump(config, f)
        except:
            pass
    
    def resizeEvent(self, event):
        """Handle resize events"""
        super().resizeEvent(event)
        
        # Only update if we're not currently resizing to avoid feedback loop
        if not hasattr(self, '_resizing'):
            self._resizing = True
            try:
                # Update the integrated widget height
                new_height = event.size().height()
                self.integrated_widget.setFixedHeight(new_height)
                
                # Save the new height
                self._save_height_preference(new_height)
            finally:
                self._resizing = False
    
    def mousePressEvent(self, event):
        """Handle mouse press for resizing"""
        try:
            from aqt.qt import Qt
            # Qt6 style
            if event.button() == Qt.MouseButton.LeftButton:
                self.drag_start_position = event.position().toPoint()
                self.drag_start_height = self.height()
        except AttributeError:
            # Qt5 fallback
            from aqt.qt import Qt
            if event.button() == Qt.LeftButton:
                self.drag_start_position = event.pos()
                self.drag_start_height = self.height()
    
    def mouseMoveEvent(self, event):
        """Handle mouse move for resizing"""
        try:
            from aqt.qt import Qt
            # Qt6 style
            if hasattr(self, 'drag_start_position') and event.buttons() == Qt.MouseButton.LeftButton:
                delta_y = event.position().toPoint().y() - self.drag_start_position.y()
                new_height = max(200, min(600, self.drag_start_height + delta_y))
                
                # Update both widgets with the same height
                self.setFixedHeight(new_height)
                self.integrated_widget.setFixedHeight(new_height)
                
                # Save the preference
                self._save_height_preference(new_height)
        except AttributeError:
            # Qt5 fallback
            from aqt.qt import Qt
            if hasattr(self, 'drag_start_position') and event.buttons() == Qt.LeftButton:
                delta_y = event.pos().y() - self.drag_start_position.y()
                new_height = max(200, min(600, self.drag_start_height + delta_y))
                
                # Update both widgets with the same height
                self.setFixedHeight(new_height)
                self.integrated_widget.setFixedHeight(new_height)
                
                # Save the preference
                self._save_height_preference(new_height)
    
    def mouseReleaseEvent(self, event):
        """Handle mouse release"""
        if hasattr(self, 'drag_start_position'):
            delattr(self, 'drag_start_position')
            delattr(self, 'drag_start_height')


def show_assess_dialog_integrated(reviewer):
    """Show the integrated assessment widget"""
    
    # Get current card data
    q, a, note, card = _get_card_data(reviewer)
    
    if not card:
        showWarning("No card is currently being reviewed.")
        return
    
    # Try to create integrated widget (simplified approach)
    try:
        widget = IntegratedAssessmentWidget(reviewer)
        try:
            # Qt6 style
            widget.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        except AttributeError:
            # Qt5 fallback
            widget.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        
        # Try to add to reviewer's layout
        # This is a best-effort approach - may not work with all Anki versions
        if hasattr(reviewer, 'web') and hasattr(reviewer.web, 'parent'):
            parent_widget = reviewer.web.parent()
            if hasattr(parent_widget, 'layout'):
                layout = parent_widget.layout()
                if layout:
                    layout.addWidget(widget)
                    widget.show()
                    # Register widget for keyboard shortcut closing
                    try:
                        from .assessment_ui_registry import register_widget
                        register_widget(widget)
                    except Exception as e:
                        print(f"[AttendingAI] Could not register widget: {e}")
                    print("[AttendingAI] Integrated widget added to reviewer")
                    return
        
        # Fallback: Show as dialog if integration fails
        print("[AttendingAI] Could not integrate with reviewer, showing as dialog")
        from aqt.qt import QDialog
        dlg = QDialog()
        dlg.setWindowTitle("AttendingAI - Integrated Mode")
        dlg.setMinimumWidth(600)
        dlg.setMinimumHeight(400)
        
        layout = QVBoxLayout(dlg)
        layout.addWidget(widget)
        
        # Register dialog for keyboard shortcut closing
        try:
            from .assessment_ui_registry import register_dialog
            register_dialog(dlg)
        except Exception as e:
            print(f"[AttendingAI] Could not register dialog: {e}")
        
        dlg.exec()
        
    except Exception as e:
        print(f"[AttendingAI] Error creating integrated widget: {e}")
        import traceback
        traceback.print_exc()
        # Ultimate fallback: show simplified dialog
        from .ui_simplified import show_assess_dialog_simplified
        show_assess_dialog_simplified(reviewer)
