"""
Simplified UI Mode for AttendingAI
Single-screen flow: Input → Hide → Processing → Output only
"""

from aqt.qt import (QDialog, QVBoxLayout, QLabel, QTextEdit, QPushButton,
                    QHBoxLayout, QMessageBox, QCheckBox, QApplication)
from aqt.utils import tooltip, showWarning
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

def show_assess_dialog_simplified(reviewer):
    """Show the simplified assessment dialog with single-screen flow"""
    
    # Get current card data
    q, a, note, card = _get_card_data(reviewer)
    
    if not card:
        showWarning("No card is currently being reviewed.")
        return
    
    # Check for images in question
    has_images = '<img' in q.lower() if q else False
    
    # Create dialog
    dlg = QDialog(reviewer.mw)
    dlg.setWindowTitle("Assess Your Answer - Simplified")
    dlg.setMinimumWidth(700)
    dlg.setMinimumHeight(500)
    
    layout = QVBoxLayout(dlg)
    
    # Instructions
    is_io_card = is_image_occlusion_card(card) if (has_images and MULTIMODAL_AVAILABLE) else False
    can_use_multimodal = (
        has_images and
        MULTIMODAL_AVAILABLE and
        is_io_card and
        is_enabled("enable_image_understanding")
    )
    if can_use_multimodal:
        instructions = QLabel("Type your free-form answer below. Images detected - will use multimodal grading.")
        instructions.setWordWrap(True)
        instructions.setStyleSheet("color: #0066cc; font-weight: bold;")
    elif has_images and MULTIMODAL_AVAILABLE:
        instructions = QLabel("Type your free-form answer below. Images detected - using text-only grading.")
        instructions.setWordWrap(True)
    else:
        instructions = QLabel("Type your free-form answer below. Press 'Assess' to get AI feedback.")
        instructions.setWordWrap(True)
    layout.addWidget(instructions)

    # Answer input area
    answer_input = QTextEdit()
    answer_input.setAcceptRichText(False)
    answer_input.setPlaceholderText("Write your answer here…")
    answer_input.setMinimumHeight(120)
    layout.addWidget(answer_input)
    
    # Multimodal checkbox (if images detected)
    use_multimodal = None
    if can_use_multimodal:
        use_multimodal = QCheckBox("Use image interpretation (requires GPT-4 Vision or Claude 3)")
        use_multimodal.setChecked(True)
        
        # Check if model supports it
        supported, msg = check_multimodal_support()
        if not supported:
            use_multimodal.setChecked(False)
            warning_label = QLabel(f"⚠️ {msg}")
            warning_label.setStyleSheet("color: orange;")
            layout.addWidget(warning_label)
        
        layout.addWidget(use_multimodal)
    
    # Button row
    btn_layout = QHBoxLayout()
    btn_layout.setSpacing(6)
    
    assess_btn = QPushButton("Assess")
    assess_btn.setDefault(True)
    assess_btn.setStyleSheet("""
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
        QPushButton:pressed {
            background-color: #1f618d;
        }
    """)
    
    close_btn = QPushButton("Close")
    close_btn.setStyleSheet("""
        QPushButton {
            background-color: #ecf0f1;
            color: #333;
            border: 1px solid #bdc3c7;
            padding: 6px 16px;
        }
        QPushButton:hover {
            background-color: #d5dbdb;
        }
    """)
    
    btn_layout.addWidget(assess_btn)
    btn_layout.addStretch()
    btn_layout.addWidget(close_btn)
    layout.addLayout(btn_layout)
    
    # Results display area (initially hidden)
    results_label = QLabel("Results will appear here:")
    results_label.setVisible(False)
    layout.addWidget(results_label)
    
    results_display = QTextEdit()
    results_display.setReadOnly(True)
    results_display.setMinimumHeight(250)
    results_display.setVisible(False)
    layout.addWidget(results_display)
    
    # Action buttons (initially hidden)
    action_btn_layout = QHBoxLayout()
    
    save_btn = QPushButton("Save Feedback to Note")
    save_btn.setEnabled(False)
    save_btn.setStyleSheet("""
        QPushButton {
            background-color: #95a5a6;
            color: white;
            border: none;
            padding: 6px 16px;
        }
        QPushButton:hover:!disabled {
            background-color: #7f8c8d;
        }
        QPushButton:disabled {
            background-color: #bdc3c7;
            color: #95a5a6;
        }
    """)
    
    undo_btn = QPushButton("Undo Last Assessment")
    undo_btn.setEnabled(False)
    undo_btn.setStyleSheet("""
        QPushButton {
            background-color: #e74c3c;
            color: white;
            border: none;
            padding: 6px 16px;
        }
        QPushButton:hover:!disabled {
            background-color: #c0392b;
        }
        QPushButton:disabled {
            background-color: #bdc3c7;
            color: #95a5a6;
        }
    """)
    
    history_btn = QPushButton("View History")
    history_btn.setEnabled(False)
    history_btn.setStyleSheet("""
        QPushButton {
            background-color: #9b59b6;
            color: white;
            border: none;
            padding: 6px 16px;
        }
        QPushButton:hover:!disabled {
            background-color: #8e44ad;
        }
        QPushButton:disabled {
            background-color: #bdc3c7;
            color: #95a5a6;
        }
    """)
    
    tutor_btn = QPushButton("Tutor Mode")
    tutor_btn.setEnabled(False)
    tutor_btn.setStyleSheet("""
        QPushButton {
            background-color: #27ae60;
            color: white;
            border: none;
            padding: 6px 16px;
        }
        QPushButton:hover:!disabled {
            background-color: #229954;
        }
        QPushButton:disabled {
            background-color: #bdc3c7;
            color: #95a5a6;
        }
    """)
    
    # Only show history button if feedback history is enabled
    show_history_btn = TOGGLES_AVAILABLE and is_enabled('feedback_history')
    if not show_history_btn:
        history_btn.setVisible(False)
    
    # Only show tutor button if tutor mode is enabled
    show_tutor_btn = TOGGLES_AVAILABLE and is_enabled('tutor_mode')
    if not show_tutor_btn:
        tutor_btn.setVisible(False)
    
    action_btn_layout.addWidget(save_btn)
    action_btn_layout.addWidget(undo_btn)
    action_btn_layout.addWidget(history_btn)
    action_btn_layout.addWidget(tutor_btn)
    action_btn_layout.addStretch()
    
    # Initially hide action buttons
    for i in range(action_btn_layout.count()):
        widget = action_btn_layout.itemAt(i).widget()
        if widget:
            widget.setVisible(False)
    
    layout.addLayout(action_btn_layout)
    
    # Track assessment state
    state = {
        'has_results': False,
        'has_saved': False,
        'last_user_answer': '',
        'last_assessment_id': None,
        'showing_results': False
    }
    
    def show_input_mode():
        """Show input mode - hide results, show input"""
        answer_input.setVisible(True)
        assess_btn.setVisible(True)
        results_label.setVisible(False)
        results_display.setVisible(False)
        
        # Hide action buttons (Save, Undo, History, Tutor)
        save_btn.setVisible(False)
        undo_btn.setVisible(False)
        history_btn.setVisible(False)
        tutor_btn.setVisible(False)
        
        state['showing_results'] = False
        answer_input.setFocus()
    
    def show_results_mode():
        """Show results mode - hide input, show results and actions"""
        answer_input.setVisible(False)
        assess_btn.setVisible(False)
        results_label.setVisible(True)
        results_display.setVisible(True)
        
        # Show action buttons (Save, Undo, History, Tutor)
        save_btn.setVisible(True)
        undo_btn.setVisible(True)
        history_btn.setVisible(show_history_btn)
        tutor_btn.setVisible(show_tutor_btn)
        
        state['showing_results'] = True
        
        # Auto-flip if enabled
        if load_auto_flip_setting():
            try:
                # Check if card is showing answer side
                if hasattr(reviewer, 'state') and reviewer.state == "answer":
                    pass  # Already showing answer
                else:
                    # Try to flip to answer side
                    reviewer._showAnswer()
                    print("[AttendingAI] Auto-flipped card to show answer")
            except Exception as e:
                print(f"[AttendingAI] Could not auto-flip card: {e}")
    
    def update_button_states():
        """Update button states based on whether results are showing"""
        if state['has_results']:
            save_btn.setEnabled(True)
            undo_btn.setEnabled(True)
            history_btn.setEnabled(True)
            tutor_btn.setEnabled(True)
        else:
            save_btn.setEnabled(False)
            undo_btn.setEnabled(False)
            history_btn.setEnabled(False)
            tutor_btn.setEnabled(False)
    
    def run_assessment():
        """Run the assessment when button is clicked"""
        user_text = answer_input.toPlainText().strip()
        
        if not user_text:
            QMessageBox.warning(dlg, "Empty Answer", 
                              "Please write an answer before assessing.")
            return
        
        # Store the user answer
        state['last_user_answer'] = user_text
        
        # Determine if we should use multimodal grading
        use_images = (
            can_use_multimodal and
            use_multimodal and
            use_multimodal.isChecked()
        )
        
        # Create rotating progress dialog
        progress = create_rotating_progress_dialog(dlg)
        progress.show()
        
        assess_btn.setEnabled(False)
        answer_input.setEnabled(False)
        
        try:
            # Process events to ensure dialog is visible
            QApplication.processEvents()
            
            # Call the appropriate grader
            if use_images:
                print("[AttendingAI] Using multimodal grading")
                result = grade_with_images(
                    question=q,
                    official_answer=a,
                    user_answer=user_text,
                    question_html=q,
                    card=card
                )
            else:
                print("[AttendingAI] Using text-only grading")
                result = grade_freeform(
                    question=q,
                    official_answer=a,
                    user_answer=user_text,
                    deck_id=card.did,
                    card=card
                )
            
            if "error" in result:
                results_display.setPlainText(f"Error: {result['error']}")
                state['has_results'] = False
                state['last_assessment_id'] = None
            else:
                # Format and display results
                from .ui import format_results
                formatted = format_results(result)
                results_display.setPlainText(formatted)
                state['has_results'] = True
                state['last_assessment_result'] = result
                
                # Auto-tag if enabled
                try:
                    from .feature_toggles import is_enabled as check_enabled
                    if check_enabled('auto_tagging'):
                        from .auto_tagging import auto_tag_card
                        auto_tag_card(card, result.get('score', 0))
                except Exception as e:
                    print(f"[AttendingAI] Auto-tagging error: {e}")
                
                # Log to analytics if enabled
                try:
                    from .feature_toggles import is_enabled as check_enabled
                    if check_enabled('analytics') and ANALYTICS_AVAILABLE:
                        from .analytics import log_assessment
                        log_assessment(card, card.did, result, user_text)
                        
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
                            """, (card.id,))
                            result_row = cursor.fetchone()
                            if result_row:
                                state['last_assessment_id'] = result_row[0]
                            conn.close()
                            print(f"[AttendingAI] Assessment logged with ID: {state['last_assessment_id']}")
                        except Exception as e:
                            print(f"[AttendingAI] Could not retrieve assessment ID: {e}")
                            
                except Exception as e:
                    print(f"[AttendingAI] Warning: Could not log assessment: {e}")
                
                # Tutor mode is now only available via button click
                # (Auto-show removed per user request)
            
            # Switch to results mode
            show_results_mode()
            update_button_states()
            
        except Exception as e:
            results_display.setPlainText(f"Unexpected Error: {str(e)}")
            state['has_results'] = False
            state['last_assessment_id'] = None
            show_results_mode()
            update_button_states()
        finally:
            progress.close()
            assess_btn.setEnabled(True)
            answer_input.setEnabled(True)
    
    def save_feedback():
        """Save feedback to the note"""
        if not state['has_results']:
            return
        
        feedback_text = results_display.toPlainText()
        if not feedback_text:
            return
        
        try:
            from .field_configuration import get_feedback_field
            
            target_field = get_feedback_field(note.note_type()['name'])
            
            note_fields = list(note.keys())
            if target_field not in note_fields:
                # Handle Qt5/Qt6 compatibility for QMessageBox buttons
                try:
                    # PyQt6 style
                    response = QMessageBox.question(
                        dlg,
                        "Field Not Found",
                        f"The configured field '{target_field}' was not found in this note type.\n\n"
                        "Would you like to see available fields?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
                    )
                    yes_button = QMessageBox.StandardButton.Yes
                except AttributeError:
                    # PyQt5 style (older Anki)
                    response = QMessageBox.question(
                        dlg,
                        "Field Not Found",
                        f"The configured field '{target_field}' was not found in this note type.\n\n"
                        "Would you like to see available fields?",
                        QMessageBox.Yes | QMessageBox.No
                    )
                    yes_button = QMessageBox.Yes
                
                if response == yes_button:
                    QMessageBox.information(
                        dlg,
                        "Available Fields",
                        f"Available fields:\n\n" + "\n".join(f"• {f}" for f in note_fields)
                    )
                return
            
            import datetime
            timestamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
            
            existing = note[target_field]
            separator = "\n\n---\n\n" if existing else ""
            
            note[target_field] = (
                f"{existing}{separator}**Assessment on {timestamp}**\n\n"
                f"{feedback_text}"
            )
            
            update_note_compat(note)
            state['has_saved'] = True
            
            tooltip("Feedback saved to note!", parent=dlg)
            
        except Exception as e:
            showWarning(f"Failed to save feedback: {str(e)}")
    
    def show_history():
        """Show assessment history for this specific card"""
        try:
            from .feature_toggles import is_enabled as check_enabled
            if not check_enabled('feedback_history'):
                QMessageBox.information(dlg, "Not Available", "Assessment History is currently disabled.\n\nEnable it in Settings → Features.")
                return
        except:
            pass
        
        if not ANALYTICS_AVAILABLE:
            QMessageBox.information(dlg, "Not Available", "Assessment History is not available.")
            return
        
        try:
            from datetime import datetime
            recent = get_recent_assessments(card_id=card.id, limit=20)
            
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
            
            QMessageBox.information(dlg, "Assessment History", history_text)
        except Exception as e:
            QMessageBox.warning(dlg, "Error", f"Could not load history: {str(e)}")
    
    def undo_assessment():
        """Undo assessment - remove from note and analytics"""
        if not state['has_results']:
            QMessageBox.information(dlg, "Nothing to Undo", "There are no results to undo.")
            return
        
        confirm_msg = (
            "Clear this assessment and start over?\n\n"
            "Your answer and feedback will be removed from both the note and assessment history.\n"
            "You can write a new answer and assess again."
        )
        
        try:
            # PyQt6 style
            response = QMessageBox.question(
                dlg,
                "Undo Assessment",
                confirm_msg,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                QMessageBox.StandardButton.Yes
            )
            yes_button = QMessageBox.StandardButton.Yes
        except AttributeError:
            # PyQt5 style (older Anki)
            response = QMessageBox.question(
                dlg,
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
            if state['has_saved']:
                try:
                    from .field_configuration import get_feedback_field
                    
                    target_field = get_feedback_field(note.note_type()['name'])
                    
                    if target_field in note:
                        current_content = note[target_field]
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
                        
                        note[target_field] = updated_content
                        update_note_compat(note)
                        print("[AttendingAI] Removed feedback from note")
                except Exception as e:
                    print(f"[AttendingAI] Warning: Could not remove feedback from note: {e}")
            
            # Remove auto-tags if enabled
            try:
                from .feature_toggles import is_enabled as check_feature_enabled
                if check_feature_enabled('auto_tagging'):
                    from .auto_tagging import remove_auto_tags
                    remove_auto_tags(card)
                    print("[AttendingAI] Removed auto-tags from card")
            except Exception as e:
                print(f"[AttendingAI] Warning: Could not remove auto-tags: {e}")
            
            # Delete from analytics
            if ANALYTICS_AVAILABLE and state['last_assessment_id'] is not None:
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
                        """, (state['last_assessment_id'],))
                        
                        rows_deleted = cursor.rowcount
                        
                        conn.commit()
                        conn.close()
                        
                        if rows_deleted > 0:
                            print(f"[AttendingAI] Removed assessment ID {state['last_assessment_id']} from analytics")
                        else:
                            print(f"[AttendingAI] Warning: Assessment ID {state['last_assessment_id']} not found in database")
                except Exception as e:
                    print(f"[AttendingAI] Warning: Could not delete from analytics: {e}")
            
            # Clear UI and return to input mode
            answer_input.clear()
            results_display.clear()
            state['has_results'] = False
            state['has_saved'] = False
            state['last_user_answer'] = ''
            state['last_assessment_id'] = None
            
            show_input_mode()
            update_button_states()
            
            tooltip("Assessment cleared and removed from history!", parent=dlg)
            print("[AttendingAI] Assessment completely undone")
            
        except Exception as e:
            QMessageBox.warning(dlg, "Error", f"Could not undo assessment: {str(e)}")
    
    def open_tutor_mode():
        """Open tutor mode dialog with current assessment data"""
        if not state['has_results']:
            QMessageBox.warning(dlg, "No Assessment", "Please complete an assessment first.")
            return
        
        try:
            from .tutor_mode import show_tutor_mode_dialog
            show_tutor_mode_dialog(
                reviewer, 
                state.get('last_assessment_result'), 
                state['last_user_answer'], 
                q, 
                a
            )
        except Exception as e:
            QMessageBox.warning(dlg, "Error", f"Could not open Tutor Mode: {str(e)}")
            print(f"[AttendingAI] Tutor mode error: {e}")
    
    # Add tooltips to all buttons
    assess_btn.setToolTip("Grade your answer with AI feedback")
    save_btn.setToolTip("Save feedback to note")
    undo_btn.setToolTip("Remove assessment and clear results")
    history_btn.setToolTip("View past assessments for this card")
    tutor_btn.setToolTip("Chat with AI tutor about your assessment")
    close_btn.setToolTip("Close assessment dialog")
    
    # Connect buttons
    assess_btn.clicked.connect(run_assessment)
    save_btn.clicked.connect(save_feedback)
    undo_btn.clicked.connect(undo_assessment)
    history_btn.clicked.connect(show_history)
    tutor_btn.clicked.connect(open_tutor_mode)
    close_btn.clicked.connect(dlg.close)
    
    # Initial state
    update_button_states()
    
    # Register dialog for keyboard shortcut closing
    try:
        from .assessment_ui_registry import register_dialog
        register_dialog(dlg)
    except Exception as e:
        print(f"[AttendingAI] Could not register dialog: {e}")
    
    # Show dialog
    dlg.resize(750, 650)
    dlg.exec()
