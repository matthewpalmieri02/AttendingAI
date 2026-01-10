"""
Batch Assessment UI for AttendingAI
Provides interface for assessing multiple cards in sequence
"""

from aqt.qt import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QTextEdit,
                    QPushButton, QProgressBar, QMessageBox, QApplication)
from aqt.utils import tooltip, showInfo
from aqt import mw
import logging

logger = logging.getLogger("AttendingAI.BatchAssessmentUI")
from .batch_assessment import BatchSession, format_session_summary, create_weak_cards_deck_from_session
from .grader import grade_freeform
from .compat import get_card_question, get_card_answer, update_note_compat
from .progress_messages import create_rotating_progress_dialog

class BatchAssessmentDialog(QDialog):
    """Dialog for batch assessment mode"""
    
    def __init__(self, card_ids, parent=None):
        super().__init__(parent)
        self.session = BatchSession(card_ids)
        self.setup_ui()
        self.load_current_card()
        
    def setup_ui(self):
        """Setup the batch assessment UI"""
        self.setWindowTitle("Batch Assessment Mode - AttendingAI")
        self.setMinimumWidth(800)
        self.setMinimumHeight(700)
        
        layout = QVBoxLayout(self)
        
        # Header with progress
        header_layout = QVBoxLayout()
        
        # Title and stats
        title_layout = QHBoxLayout()
        self.title_label = QLabel("Batch Assessment Mode")
        self.title_label.setStyleSheet("font-weight: bold; font-size: 14pt;")
        title_layout.addWidget(self.title_label)
        title_layout.addStretch()
        
        self.stats_label = QLabel("")
        self.stats_label.setStyleSheet("font-size: 10pt; color: #666;")
        title_layout.addWidget(self.stats_label)
        header_layout.addLayout(title_layout)
        
        # Progress bar
        self.progress_bar = QProgressBar()
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                border: 2px solid #bdc3c7;
                border-radius: 5px;
                text-align: center;
                height: 25px;
            }
            QProgressBar::chunk {
                background-color: #3498db;
            }
        """)
        header_layout.addWidget(self.progress_bar)
        
        layout.addLayout(header_layout)
        
        # Card info
        self.card_info_label = QLabel("")
        self.card_info_label.setWordWrap(True)
        self.card_info_label.setStyleSheet("padding: 10px; background-color: #ecf0f1; border-radius: 5px;")
        layout.addWidget(self.card_info_label)
        
        # Question display
        q_label = QLabel("Question:")
        q_label.setStyleSheet("font-weight: bold; margin-top: 10px;")
        layout.addWidget(q_label)
        
        self.question_display = QTextEdit()
        self.question_display.setReadOnly(True)
        self.question_display.setMaximumHeight(100)
        layout.addWidget(self.question_display)
        
        # Answer input
        a_label = QLabel("Your Answer:")
        a_label.setStyleSheet("font-weight: bold; margin-top: 10px;")
        layout.addWidget(a_label)
        
        self.answer_input = QTextEdit()
        self.answer_input.setAcceptRichText(False)
        self.answer_input.setPlaceholderText("Type your answer here...")
        self.answer_input.setMinimumHeight(120)
        layout.addWidget(self.answer_input)
        
        # Action buttons
        btn_layout = QHBoxLayout()
        
        self.assess_btn = QPushButton("Assess")
        self.assess_btn.setStyleSheet("""
            QPushButton {
                background-color: #3498db;
                color: white;
                border: none;
                padding: 8px 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
        """)
        self.assess_btn.clicked.connect(self.assess_current_card)
        btn_layout.addWidget(self.assess_btn)
        
        self.skip_btn = QPushButton("Skip")
        self.skip_btn.setStyleSheet("""
            QPushButton {
                background-color: #95a5a6;
                color: white;
                border: none;
                padding: 8px 16px;
            }
            QPushButton:hover {
                background-color: #7f8c8d;
            }
        """)
        self.skip_btn.clicked.connect(self.skip_current_card)
        btn_layout.addWidget(self.skip_btn)
        
        self.pause_btn = QPushButton("Pause")
        self.pause_btn.setStyleSheet("""
            QPushButton {
                background-color: #f39c12;
                color: white;
                border: none;
                padding: 8px 16px;
            }
            QPushButton:hover {
                background-color: #e67e22;
            }
        """)
        self.pause_btn.clicked.connect(self.toggle_pause)
        btn_layout.addWidget(self.pause_btn)
        
        btn_layout.addStretch()
        
        self.quit_btn = QPushButton("End Session")
        self.quit_btn.setStyleSheet("""
            QPushButton {
                background-color: #e74c3c;
                color: white;
                border: none;
                padding: 8px 16px;
            }
            QPushButton:hover {
                background-color: #c0392b;
            }
        """)
        self.quit_btn.clicked.connect(self.end_session)
        btn_layout.addWidget(self.quit_btn)
        
        layout.addLayout(btn_layout)
        
        # Results display
        results_label = QLabel("Results:")
        results_label.setStyleSheet("font-weight: bold; margin-top: 10px;")
        layout.addWidget(results_label)
        
        self.results_display = QTextEdit()
        self.results_display.setReadOnly(True)
        self.results_display.setMinimumHeight(150)
        layout.addWidget(self.results_display)
    
    def load_current_card(self):
        """Load the current card into the UI"""
        card = self.session.get_current_card()
        
        if not card:
            self.complete_session()
            return
        
        # Update progress
        progress = self.session.get_progress()
        self.progress_bar.setValue(progress['percent'])
        self.progress_bar.setFormat(f"{progress['current']}/{progress['total']} cards ({progress['percent']}%)")
        
        # Update stats
        stats = self.session.get_statistics()
        self.stats_label.setText(
            f"Avg Score: {stats['average_score']:.1f}/5 | "
            f"Time: {stats['duration_seconds'] // 60}m {stats['duration_seconds'] % 60}s"
        )
        
        # Get question and answer
        question = get_card_question(card)
        answer = get_card_answer(card)
        
        # Strip HTML for display
        from .grader import strip_html
        q_text = strip_html(question)
        
        # Update UI
        self.card_info_label.setText(f"Card {progress['current']} of {progress['total']}")
        self.question_display.setPlainText(q_text[:500] + ("..." if len(q_text) > 500 else ""))
        self.answer_input.clear()
        self.results_display.clear()
        self.answer_input.setFocus()
        
        # Store for assessment
        self.current_question = question
        self.current_answer = answer
        self.current_card = card
    
    def assess_current_card(self):
        """Assess the current card"""
        user_text = self.answer_input.toPlainText().strip()
        
        if not user_text:
            QMessageBox.warning(self, "Empty Answer", "Please write an answer before assessing.")
            return
        
        # Disable buttons during assessment
        self.assess_btn.setEnabled(False)
        self.skip_btn.setEnabled(False)
        self.answer_input.setEnabled(False)
        
        # Show progress
        progress = create_rotating_progress_dialog(self)
        progress.show()
        QApplication.processEvents()
        
        try:
            # Grade the answer
            result = grade_freeform(
                question=self.current_question,
                official_answer=self.current_answer,
                user_answer=user_text,
                deck_id=self.current_card.did,
                card=self.current_card  # NEW: Pass card object
            )
            
            if "error" in result:
                self.results_display.setPlainText(f"Error: {result['error']}")
                score = 0
            else:
                # Format and display results
                from .ui import format_results
                formatted = format_results(result)
                self.results_display.setPlainText(formatted)
                score = result.get('score', 0)
                
                # Auto-tag the card
                try:
                    from .feature_toggles import is_enabled
                    if is_enabled('auto_tagging'):
                        from .auto_tagging import auto_tag_card
                        auto_tag_card(self.current_card, score)
                except ImportError as e:
                    logger.debug(f"Auto-tagging module not available: {e}")
                except Exception as e:
                    logger.error(f"Error auto-tagging card: {e}")
                
                # Log to analytics
                try:
                    from .feature_toggles import is_enabled
                    from .analytics import log_assessment
                    if is_enabled('analytics'):
                        log_assessment(self.current_card, self.current_card.did, result, user_text)
                except ImportError as e:
                    logger.debug(f"Analytics module not available: {e}")
                except Exception as e:
                    logger.error(f"Error logging to analytics: {e}")
            
            # Add to session results
            self.session.add_result(self.current_card.id, score, result)
            
            # Show brief confirmation
            tooltip(f"Score: {score}/5", parent=self)
            
            # Auto-advance after 1.5 seconds
            from aqt.qt import QTimer
            QTimer.singleShot(1500, self.advance_to_next)
            
        except Exception as e:
            self.results_display.setPlainText(f"Unexpected Error: {str(e)}")
            self.session.add_result(self.current_card.id, 0, {'error': str(e)})
        finally:
            progress.close()
            self.assess_btn.setEnabled(True)
            self.skip_btn.setEnabled(True)
            self.answer_input.setEnabled(True)
    
    def skip_current_card(self):
        """Skip the current card"""
        response = QMessageBox.question(
            self,
            "Skip Card",
            "Skip this card without assessing?",
            QMessageBox.Yes | QMessageBox.No
        )
        
        if response == QMessageBox.Yes:
            self.session.skip_current()
            self.advance_to_next()
    
    def advance_to_next(self):
        """Move to the next card"""
        self.session.advance()
        
        if self.session.is_complete():
            self.complete_session()
        else:
            self.load_current_card()
    
    def toggle_pause(self):
        """Toggle pause state"""
        if self.session.paused:
            self.session.resume()
            self.pause_btn.setText("Pause")
            self.assess_btn.setEnabled(True)
            self.skip_btn.setEnabled(True)
            self.answer_input.setEnabled(True)
        else:
            self.session.pause()
            self.pause_btn.setText("Resume")
            self.assess_btn.setEnabled(False)
            self.skip_btn.setEnabled(False)
            self.answer_input.setEnabled(False)
    
    def end_session(self):
        """End the session early"""
        if self.session.get_progress()['completed'] == 0:
            response = QMessageBox.question(
                self,
                "End Session",
                "You haven't assessed any cards yet. End session anyway?",
                QMessageBox.Yes | QMessageBox.No
            )
        else:
            response = QMessageBox.question(
                self,
                "End Session",
                f"You've assessed {self.session.get_progress()['completed']} cards. End session now?",
                QMessageBox.Yes | QMessageBox.No
            )
        
        if response == QMessageBox.Yes:
            self.complete_session()
    
    def complete_session(self):
        """Complete the session and show summary"""
        self.session.complete()
        self.session.save_session()
        
        # Show summary
        summary = format_session_summary(self.session)
        
        summary_dialog = QDialog(self)
        summary_dialog.setWindowTitle("Batch Assessment Complete")
        summary_dialog.setMinimumWidth(600)
        summary_dialog.setMinimumHeight(500)
        
        layout = QVBoxLayout(summary_dialog)
        
        summary_text = QTextEdit()
        summary_text.setPlainText(summary)
        summary_text.setReadOnly(True)
        summary_text.setStyleSheet("font-family: Courier, monospace;")
        layout.addWidget(summary_text)
        
        # Action buttons
        btn_layout = QHBoxLayout()
        
        create_deck_btn = QPushButton("Create Deck from Weak Cards")
        create_deck_btn.clicked.connect(lambda: create_weak_cards_deck_from_session(self.session))
        btn_layout.addWidget(create_deck_btn)
        
        btn_layout.addStretch()
        
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(summary_dialog.close)
        btn_layout.addWidget(close_btn)
        
        layout.addLayout(btn_layout)
        
        summary_dialog.exec()
        
        # Close batch assessment dialog
        self.accept()


def show_batch_assessment_dialog(card_ids, parent=None):
    """
    Show the batch assessment dialog
    
    Args:
        card_ids: List of card IDs to assess
        parent: Parent widget
    """
    if not card_ids:
        showInfo("No cards selected for batch assessment.")
        return
    
    dialog = BatchAssessmentDialog(card_ids, parent)
    dialog.exec()
