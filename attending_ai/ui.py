"""
UI components for the answer assessment dialog
UPDATED FOR TASK 1.3: Now passes card object to grader for better parsing
Updated with feedback history and Phase 1 features (auto-tagging, LO confidence)
"""

from aqt.qt import (QDialog, QVBoxLayout, QLabel, QTextEdit, QPushButton,
                    QHBoxLayout, QMessageBox, QCheckBox, QApplication)
from aqt.utils import tooltip, showWarning
from .grader import grade_freeform
from .compat import (update_note_compat,
                     get_card_question, get_card_answer)
from .progress_messages import create_rotating_progress_dialog
from .grouped_feature_toggles import is_enabled as check_feature_toggle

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

def show_assess_dialog(reviewer):
    """Show the main assessment dialog - routes to correct UI mode"""
    from .ui_modes import load_ui_mode
    
    mode = load_ui_mode()
    
    if mode == 'simplified':
        from .ui_simplified import show_assess_dialog_simplified
        return show_assess_dialog_simplified(reviewer)
    elif mode == 'integrated':
        from .ui_integrated import show_assess_dialog_integrated
        return show_assess_dialog_integrated(reviewer)
    else:
        # Traditional mode (current implementation)
        return show_assess_dialog_traditional(reviewer)

def show_assess_dialog_traditional(reviewer):
    
    # Get current card data
    q, a, note, card = _get_card_data(reviewer)
    
    if not card:
        showWarning("No card is currently being reviewed.")
        return
    
    # Check for images in question
    has_images = '<img' in q.lower() if q else False
    
    # Create dialog
    dlg = QDialog(reviewer.mw)
    dlg.setWindowTitle("Assess Your Answer")
    dlg.setMinimumWidth(700)
    
    layout = QVBoxLayout(dlg)
    
    # Instructions
    is_io_card = is_image_occlusion_card(card) if (has_images and MULTIMODAL_AVAILABLE) else False
    can_use_multimodal = (
        has_images and
        MULTIMODAL_AVAILABLE and
        is_io_card and
        check_feature_toggle("enable_image_understanding")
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
    btn_layout.addWidget(save_btn)
    btn_layout.addWidget(undo_btn)
    btn_layout.addWidget(history_btn)
    btn_layout.addWidget(tutor_btn)
    btn_layout.addStretch()
    btn_layout.addWidget(close_btn)
    # Add tooltips to all buttons
    assess_btn.setToolTip("Grade your answer with AI feedback")
    save_btn.setToolTip("Save feedback to note")
    undo_btn.setToolTip("Remove assessment and clear results")
    history_btn.setToolTip("View past assessments for this card")
    tutor_btn.setToolTip("Chat with AI tutor about your assessment")
    close_btn.setToolTip("Close assessment dialog")
    
    # Set initial visibility - only Assess and Close visible
    save_btn.setVisible(False)
    undo_btn.setVisible(False)
    history_btn.setVisible(False)
    # Tutor Mode button visibility is controlled by update_button_states()
    
    layout.addLayout(btn_layout)
    
    # Results display area
    results_label = QLabel("Results will appear here:")
    layout.addWidget(results_label)
    
    results_display = QTextEdit()
    results_display.setReadOnly(True)
    results_display.setMinimumHeight(250)
    layout.addWidget(results_display)
    
    # Track assessment state
    state = {
        'has_results': False,
        'has_saved': False,
        'last_user_answer': '',
        'last_assessment_id': None  # Track the logged assessment ID for undo
    }
    
    def update_button_states():
        """Update button states based on whether results are showing"""
        if state['has_results']:
            save_btn.setEnabled(True)
            save_btn.setVisible(True)
            undo_btn.setEnabled(True)
            undo_btn.setVisible(True)
            history_btn.setEnabled(True)
            history_btn.setVisible(show_history_btn)
            # Show Tutor Mode button and hide Assess button after assessment
            tutor_btn.setEnabled(True)
            tutor_btn.setVisible(show_tutor_btn)
            assess_btn.setEnabled(False)
            assess_btn.setVisible(False)
        else:
            save_btn.setEnabled(False)
            save_btn.setVisible(False)
            undo_btn.setEnabled(False)
            undo_btn.setVisible(False)
            history_btn.setEnabled(False)
            history_btn.setVisible(False)
            tutor_btn.setEnabled(False)
            tutor_btn.setVisible(False)
            # Show Assess button and hide Tutor Mode button before assessment
            assess_btn.setEnabled(True)
            assess_btn.setVisible(True)
    
    def run_assessment():
        """Run the assessment when button is clicked - UPDATED FOR TASK 1.3"""
        user_text = answer_input.toPlainText().strip()
        
        if not user_text:
            QMessageBox.warning(dlg, "Empty Answer", 
                              "Please write an answer before assessing.")
            return
        
        # Store the user answer
        state['last_user_answer'] = user_text
        
        # Determine if we should use multimodal grading
        # M2 FIX: Also check the master feature toggle from Features Tab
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
                # TASK 1.3: Now passing card object for better parsing
                result = grade_freeform(
                    question=q,
                    official_answer=a,
                    user_answer=user_text,
                    deck_id=card.did,
                    card=card  # NEW: Pass card object for cloze detection
                )
            
            if "error" in result:
                results_display.setPlainText(f"Error: {result['error']}")
                state['has_results'] = False
                state['last_assessment_id'] = None
            else:
                # Format and display results
                formatted = format_results(result)
                results_display.setPlainText(formatted)
                state['has_results'] = True
                state['last_assessment_result'] = result
                
                # Auto-tag if enabled (Phase 1 feature)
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
                            from datetime import datetime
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
                
                # Auto-flip if enabled
                try:
                    from .ui_modes import load_auto_flip_setting
                    if load_auto_flip_setting():
                        # Check if card is showing answer side
                        if hasattr(reviewer, 'state') and reviewer.state == "answer":
                            pass  # Already showing answer
                        else:
                            # Try to flip to answer side
                            reviewer._showAnswer()
                            print("[AttendingAI] Auto-flipped card to show answer")
                except Exception as e:
                    print(f"[AttendingAI] Could not auto-flip card: {e}")
                
                # Tutor mode is now only available via button click
                # (Auto-show removed per user request)
            
            update_button_states()
            
        except Exception as e:
            results_display.setPlainText(f"Unexpected Error: {str(e)}")
            state['has_results'] = False
            state['last_assessment_id'] = None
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
            
            # Remove auto-tags if enabled (PHASE 1 FEATURE)
            try:
                from .feature_toggles import is_enabled as check_feature_enabled
                if check_feature_enabled('auto_tagging'):
                    from .auto_tagging import remove_auto_tags
                    remove_auto_tags(card)
                    print("[AttendingAI] Removed auto-tags from card")
            except Exception as e:
                print(f"[AttendingAI] Warning: Could not remove auto-tags: {e}")
            
            # Delete from analytics - ALWAYS do this if we have an assessment ID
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
            
            # Clear UI
            answer_input.clear()
            results_display.clear()
            state['has_results'] = False
            state['has_saved'] = False
            state['last_user_answer'] = ''
            state['last_assessment_id'] = None
            
            update_button_states()
            
            tooltip("Assessment cleared and removed from history!", parent=dlg)
            print("[AttendingAI] Assessment completely undone")
            
            answer_input.setFocus()
            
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
    # NOTE: register_dialog() auto-connects to finished signal for cleanup
    dialog_registered = False
    try:
        from .assessment_ui_registry import register_dialog, unregister_dialog
        register_dialog(dlg)
        dialog_registered = True
    except Exception as e:
        print(f"[AttendingAI] Could not register dialog: {e}")

    # Ensure cleanup even if registration failed
    if not dialog_registered:
        # Manually ensure unregistration on close as fallback
        try:
            from .assessment_ui_registry import unregister_dialog
            dlg.finished.connect(lambda: unregister_dialog(dlg))
        except Exception:
            pass  # Best effort cleanup

    # Show dialog
    dlg.resize(750, 650)
    dlg.exec()

def format_results(result):
    """
    Format grading results into readable text
    
    NEW STRUCTURE (Task 1.1):
    1. Score + Summary
    2. Key Omissions / Corrections
    3. Learning Gaps
    4. Learning Objectives + Confidence Score
    """
    lines = []
    
    score = result.get('score', 0)
    percent = result.get('percent', 0)
    verdict = result.get('verdict', 'No verdict')
    
    # Determine header style based on score
    if score >= 4:
        emoji = "🟢"
        header_char = "="
    elif score >= 3:
        emoji = "🟡"
        header_char = "-"
    else:
        emoji = "🔴"
        header_char = "!"
    
    # ========================================================================
    # SECTION 1: SCORE + SUMMARY
    # ========================================================================
    lines.append(f"{header_char * 60}")
    lines.append(f"{emoji} SCORE: {score}/5 ({percent}%)")
    lines.append(f"{header_char * 60}")
    lines.append(f"\n{verdict}\n")
    
    # ========================================================================
    # SECTION 2: KEY OMISSIONS / CORRECTIONS
    # ========================================================================
    omissions = result.get('omissions', [])
    corrections = result.get('corrections', [])
    
    if (omissions or corrections) and score < 5:
        if omissions and corrections:
            lines.append("📋 KEY OMISSIONS:")
            for i, omission in enumerate(omissions, 1):
                lines.append(f"  {i}. {omission}")
            lines.append("")
            lines.append("🔧 CORRECTIONS NEEDED:")
            for i, correction in enumerate(corrections, 1):
                lines.append(f"  {i}. {correction}")
            lines.append("")
        elif omissions:
            lines.append("📋 KEY OMISSIONS:")
            for i, omission in enumerate(omissions, 1):
                lines.append(f"  {i}. {omission}")
            lines.append("")
        elif corrections:
            lines.append("🔧 CORRECTIONS NEEDED:")
            for i, correction in enumerate(corrections, 1):
                lines.append(f"  {i}. {correction}")
            lines.append("")
    
    # ========================================================================
    # SECTION 3: LEARNING GAPS (formerly "Teaching Points")
    # ========================================================================
    teaching_points = result.get('teaching_points', [])
    
    if score == 5:
        lines.append("🎉 PERFECT! No learning gaps identified.")
        lines.append("✓ Excellent understanding demonstrated.\n")
    elif score == 4:
        if teaching_points:
            lines.append("💡 LEARNING GAPS (Minor Refinements):")
            for i, point in enumerate(teaching_points, 1):
                lines.append(f"  {i}. {point}")
            lines.append("")
        else:
            lines.append("✓ Very good! Minor improvements noted above.\n")
    elif score == 3:
        if teaching_points:
            lines.append("📖 LEARNING GAPS (Review These Concepts):")
            for i, point in enumerate(teaching_points, 1):
                lines.append(f"  {i}. {point}")
            lines.append("")
    else:
        if teaching_points:
            lines.append("⚠️ LEARNING GAPS (Priority Learning Areas):")
            for i, point in enumerate(teaching_points, 1):
                lines.append(f"  {i}. {point}")
            lines.append("")
    
    # ========================================================================
    # SECTION 4: LEARNING OBJECTIVES + CONFIDENCE SCORE
    # ========================================================================
    matching_los = result.get('matching_los', [])
    lo_explanation = result.get('lo_explanation', '')
    
    if matching_los:
        # Check if LO confidence is enabled
        try:
            from .feature_toggles import is_enabled as check_enabled
            if check_enabled('lo_confidence'):
                # Calculate and display confidence
                try:
                    from .lo_confidence import calculate_lo_confidence, format_lo_confidence_display
                    
                    # Calculate confidence
                    total_los = len(matching_los) if matching_los else 1
                    
                    confidence_info = calculate_lo_confidence(
                        score=score,
                        matching_los=matching_los,
                        total_los=total_los,
                        lo_explanation=lo_explanation
                    )
                    
                    # Use enhanced display with confidence
                    lo_display = format_lo_confidence_display(matching_los, confidence_info, lo_explanation)
                    lines.append(lo_display)
                except Exception as e:
                    print(f"[FormatResults] Error calculating LO confidence: {e}")
                    # Fall back to basic display
                    lines.append("📚 LEARNING OBJECTIVE(S):")
                    for lo in matching_los:
                        lines.append(f"  • {lo}")
                    if lo_explanation:
                        lines.append(f"\n  How this aligns: {lo_explanation}")
            else:
                # Basic display without confidence
                lines.append("📚 LEARNING OBJECTIVE(S):")
                for lo in matching_los:
                    lines.append(f"  • {lo}")
                if lo_explanation:
                    lines.append(f"\n  How this aligns: {lo_explanation}")
        except:
            # Fallback to basic display if feature_toggles not available
            lines.append("📚 LEARNING OBJECTIVE(S):")
            for lo in matching_los:
                lines.append(f"  • {lo}")
            if lo_explanation:
                lines.append(f"\n  How this aligns: {lo_explanation}")
        
        lines.append("")

    # ========================================================================
    # SECTION 5: RAG SOURCES (if any)
    # ========================================================================
    rag_meta = result.get('rag_metadata', {}) or {}
    sources = rag_meta.get('sources_used', [])
    if sources:
        lines.append("RAG SOURCES:")
        for src in sources:
            lines.append(f"  • {src}")
        method = rag_meta.get('method')
        if method:
            lines.append(f"Method: {method}")
        lines.append("")
    
    # ========================================================================
    # SAFETY FLAGS (if any)
    # ========================================================================
    flags = result.get('flags', [])
    if flags:
        lines.append(f"🚨 SAFETY CONCERNS: {', '.join(flags)}")
        lines.append("")
    
    # ========================================================================
    # FOOTER MESSAGE
    # ========================================================================
    if score >= 4:
        if score < 5:
            lines.append("💪 Almost there! Review the points above to reach perfection.")
    elif score >= 3:
        lines.append("📈 Decent foundation. Focus on the concepts above to improve.")
    else:
        lines.append("📈 Significant gaps identified. Review the material and try again.")
    
    return "\n".join(lines)
