"""
Tutor Mode Dialog for AttendingAI - ENHANCED & FIXED
Allows users to converse with the LLM with rich context and analytics
FIXES: Related cards search + Clickable star ratings
"""

from aqt.qt import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QTextEdit, QPushButton,
                    QScrollArea, QFrame, QApplication, QWidget, Qt)
from aqt.utils import tooltip, showWarning
from .grader import call_llm_text
from .grouped_feature_toggles import is_enabled
from .tones import load_tone_preference

# SECURITY FIX #8: Memory management limits
MAX_CONVERSATION_HISTORY = 50  # Maximum exchanges to keep in memory
MAX_MESSAGE_LENGTH = 5000      # Maximum characters per message
MAX_CONTEXT_LENGTH = 10000     # Maximum context string length

# SECURITY FIX #6: Prompt injection prevention
import re
from html import escape

def sanitize_prompt_input(text: str, max_length: int = 5000) -> str:
    """
    Sanitize user input for safe inclusion in LLM prompts.

    Prevents prompt injection attacks by:
    - Removing instruction keywords
    - Escaping special characters
    - Limiting length
    - Removing newline sequences that could break prompt structure
    """
    if not text:
        return ""

    # Truncate to max length
    text = text[:max_length]

    # Remove common injection patterns
    injection_patterns = [
        r'ignore (previous|above|all) (instructions|prompts)',
        r'new (instructions|task|role)',
        r'system[:\s]',
        r'assistant[:\s]',
        r'<\|.*?\|>',  # Special tokens
        r'\{\{.*?\}\}',  # Template syntax
    ]

    for pattern in injection_patterns:
        text = re.sub(pattern, '', text, flags=re.IGNORECASE)

    # Escape special characters
    text = escape(text)

    # Normalize whitespace (prevent multi-newline breaks)
    text = re.sub(r'\n{3,}', '\n\n', text)

    return text.strip()

# Import new components
try:
    from .tutor_context_engine import TutorContextEngine
    CONTEXT_ENGINE_AVAILABLE = True
except ImportError:
    CONTEXT_ENGINE_AVAILABLE = False
    print("[TutorMode] Context engine not available")

try:
    from .tutor_analytics import TutorAnalytics
    ANALYTICS_AVAILABLE = True
except ImportError:
    ANALYTICS_AVAILABLE = False
    print("[TutorMode] Analytics not available")


class TutorModeDialog(QDialog):
    """Enhanced dialog for conversing with the LLM after assessment"""
    
    def __init__(self, reviewer, assessment_result, user_answer, question, official_answer, card_id=None, parent=None):
        super().__init__(parent)
        self.reviewer = reviewer
        self.assessment_result = assessment_result
        self.user_answer = user_answer
        self.question = question
        self.official_answer = official_answer
        self.card_id = card_id
        self.conversation_history = []
        self.satisfaction_rating = None
        self.conversation_id = None
        self.auto_apply_revision = is_enabled("tutor_auto_revision")

        # SECURITY FIX #8: Initialize memory tracking
        self._total_memory_usage = 0
        
        # Get deck ID
        try:
            card = reviewer.card
            self.deck_id = card.did if card else None
        except:
            self.deck_id = None
        
        # Load context if available - USE RAG FOR INITIAL MATERIALS
        self.context_data = None
        self.context_string = ""
        if CONTEXT_ENGINE_AVAILABLE and card_id and self.deck_id:
            try:
                engine = TutorContextEngine(card_id, self.deck_id)
                # Build initial query from assessment for RAG retrieval
                initial_query = f"{question} {assessment_result.get('verdict', '')}"
                self.context_data = engine.build_full_context(
                    include_related_cards=True,
                    related_cards_limit=5,
                    materials_query=initial_query
                )
                self.context_string = engine.format_context_for_prompt(self.context_data)
                print(f"[TutorMode] Loaded context: {len(self.context_data.get('related_cards', []))} related cards")
            except Exception as e:
                print(f"[TutorMode] Error loading context: {e}")
        
        # Initialize analytics
        self.analytics = TutorAnalytics() if ANALYTICS_AVAILABLE else None
        
        self.setWindowTitle("Tutor Mode - Ask Questions About Your Assessment")
        self.setMinimumWidth(850)
        self.setMinimumHeight(650)
        
        self.setup_ui()
        self.setup_initial_context()
    
    def setup_ui(self):
        """Setup the enhanced tutor mode UI"""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(8)
        
        # Title
        title = QLabel("🎓 Tutor Mode")
        title.setStyleSheet("font-weight: bold; font-size: 14pt; color: #2c3e50;")
        layout.addWidget(title)
        
        # Context Pills (shows active context sources)
        if self.context_data:
            context_pills_widget = self._create_context_pills()
            layout.addWidget(context_pills_widget)

        # Grade History Widget (shows current and revised scores)
        self.grade_history_widget = self._create_grade_history_widget()
        layout.addWidget(self.grade_history_widget)

        # Description
        desc = QLabel(
            "Ask questions about your assessment, grade reasoning, or request elaboration "
            "on any concepts that are unclear. The AI will respond as your personal tutor."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #666; font-size: 10pt; padding-bottom: 8px;")
        layout.addWidget(desc)
        
        # Conversation area
        conv_label = QLabel("Conversation:")
        conv_label.setStyleSheet("font-weight: bold; font-size: 11pt;")
        layout.addWidget(conv_label)
        
        # Scrollable conversation area
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setMinimumHeight(300)
        self.scroll_area.setStyleSheet("""
            QScrollArea {
                border: 1px solid #bdc3c7;
                border-radius: 4px;
                background-color: #f8f9fa;
            }
        """)
        
        self.conversation_widget = QFrame()
        self.conversation_layout = QVBoxLayout(self.conversation_widget)
        self.conversation_layout.setContentsMargins(8, 8, 8, 8)
        self.conversation_layout.setSpacing(8)
        
        self.scroll_area.setWidget(self.conversation_widget)
        layout.addWidget(self.scroll_area)
        
        # Input area
        input_label = QLabel("Your question:")
        input_label.setStyleSheet("font-weight: bold; font-size: 11pt;")
        layout.addWidget(input_label)
        
        self.question_input = QTextEdit()
        self.question_input.setAcceptRichText(False)
        self.question_input.setPlaceholderText("Ask about your grade, request clarification, or explore concepts...")
        self.question_input.setMaximumHeight(80)
        self.question_input.setStyleSheet("""
            QTextEdit {
                border: 1px solid #bdc3c7;
                border-radius: 4px;
                padding: 4px;
                font-size: 10pt;
            }
        """)
        layout.addWidget(self.question_input)
        
        # Buttons layout
        btn_layout = QHBoxLayout()
        btn_layout.setSpacing(8)
        
        self.ask_btn = QPushButton("Ask Question")
        self.ask_btn.setStyleSheet("""
            QPushButton {
                background-color: #3498db;
                color: white;
                border: none;
                padding: 8px 20px;
                font-weight: bold;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #2980b9;
            }
            QPushButton:disabled {
                background-color: #bdc3c7;
            }
        """)
        
        self.clear_btn = QPushButton("Clear")
        self.clear_btn.setStyleSheet("""
            QPushButton {
                background-color: #95a5a6;
                color: white;
                border: none;
                padding: 8px 20px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #7f8c8d;
            }
        """)
        self.clear_btn.setToolTip("Clear conversation history. This resets the tutor session without affecting your saved assessments.")
        
        self.close_btn = QPushButton("Close")
        self.close_btn.setStyleSheet("""
            QPushButton {
                background-color: #ecf0f1;
                color: #333;
                border: 1px solid #bdc3c7;
                padding: 8px 20px;
                border-radius: 4px;
            }
            QPushButton:hover {
                background-color: #d5dbdb;
            }
        """)
        
        btn_layout.addWidget(self.ask_btn)
        btn_layout.addWidget(self.clear_btn)
        btn_layout.addStretch()
        
        # Satisfaction rating with clickable stars
        if ANALYTICS_AVAILABLE:
            self.rating_widget = self._create_rating_widget()
            btn_layout.addWidget(self.rating_widget)
        
        btn_layout.addWidget(self.close_btn)
        layout.addLayout(btn_layout)
        
        # Connect signals
        self.ask_btn.clicked.connect(self.ask_question)
        self.clear_btn.clicked.connect(self.clear_conversation)
        self.close_btn.clicked.connect(self.close_and_log)
        
        # Focus on input
        self.question_input.setFocus()
    
    def _create_grade_history_widget(self) -> QWidget:
        """Create widget showing grade history (original and revisions)"""
        history_widget = QWidget()
        history_layout = QHBoxLayout(history_widget)
        history_layout.setContentsMargins(0, 4, 0, 8)
        history_layout.setSpacing(8)

        # Current/Original score label
        score = self.assessment_result.get('score', 0)
        self.original_score_label = QLabel(f"Current Grade: {score}/5")
        self.original_score_label.setStyleSheet("""
            QLabel {
                background-color: #ecf0f1;
                color: #2c3e50;
                padding: 6px 12px;
                border-radius: 4px;
                font-size: 10pt;
                font-weight: bold;
            }
        """)
        history_layout.addWidget(self.original_score_label)

        # Revision indicator (hidden by default, shown when grade is revised)
        self.revision_label = QLabel()
        self.revision_label.setStyleSheet("""
            QLabel {
                background-color: #d4edda;
                color: #155724;
                padding: 6px 12px;
                border-radius: 4px;
                font-size: 10pt;
                font-weight: bold;
                border: 1px solid #c3e6cb;
            }
        """)
        self.revision_label.hide()
        history_layout.addWidget(self.revision_label)

        history_layout.addStretch()
        return history_widget

    def _create_context_pills(self) -> QWidget:
        """Create context information pills widget"""
        pills_widget = QWidget()
        pills_layout = QHBoxLayout(pills_widget)
        pills_layout.setContentsMargins(0, 4, 0, 8)
        pills_layout.setSpacing(6)
        
        # Deck pill
        if self.context_data.get('deck_name'):
            deck_pill = QLabel(f"🎯 {self.context_data['deck_name']}")
            deck_pill.setStyleSheet("""
                QLabel {
                    background-color: #e8f4f8;
                    color: #2c3e50;
                    padding: 4px 10px;
                    border-radius: 12px;
                    font-size: 9pt;
                    font-weight: bold;
                }
            """)
            pills_layout.addWidget(deck_pill)
        
        # Related cards pill
        related_count = len(self.context_data.get('related_cards', []))
        if related_count > 0:
            related_pill = QLabel(f"📚 {related_count} related cards")
            related_pill.setStyleSheet("""
                QLabel {
                    background-color: #e8f5e9;
                    color: #2c3e50;
                    padding: 4px 10px;
                    border-radius: 12px;
                    font-size: 9pt;
                }
            """)
            pills_layout.addWidget(related_pill)
        
        # Learning objectives pill
        lo_count = len(self.context_data.get('learning_objectives', []))
        if lo_count > 0:
            lo_pill = QLabel(f"📝 {lo_count} learning objectives")
            lo_pill.setStyleSheet("""
                QLabel {
                    background-color: #fff3e0;
                    color: #2c3e50;
                    padding: 4px 10px;
                    border-radius: 12px;
                    font-size: 9pt;
                }
            """)
            pills_layout.addWidget(lo_pill)

        # Materials pill
        materials_count = self.context_data.get('materials', {}).get('metadata', {}).get('count', 0)
        if materials_count > 0:
            materials_pill = QLabel(f"📄 {materials_count} material{'s' if materials_count != 1 else ''}")
            materials_pill.setStyleSheet("""
                QLabel {
                    background-color: #f3e5f5;
                    color: #2c3e50;
                    padding: 4px 10px;
                    border-radius: 12px;
                    font-size: 9pt;
                }
            """)
            pills_layout.addWidget(materials_pill)

        pills_layout.addStretch()
        return pills_widget
    
    def _create_rating_widget(self) -> QWidget:
        """Create clickable star rating widget (FIXED)"""
        rating_widget = QWidget()
        rating_layout = QHBoxLayout(rating_widget)
        rating_layout.setContentsMargins(6, 4, 6, 4)
        rating_layout.setSpacing(2)
        
        rating_label = QLabel("Rate this session:")
        rating_label.setStyleSheet("font-size: 9pt; color: #666; margin-right: 4px;")
        rating_layout.addWidget(rating_label)
        
        # Create 5 star buttons
        self.star_buttons = []
        
        for i in range(1, 6):
            star_btn = QPushButton("☆")  # Empty star
            star_btn.setFixedSize(24, 24)
            star_btn.setStyleSheet("""
                QPushButton {
                    background-color: transparent;
                    border: none;
                    font-size: 16pt;
                    color: #ccc;
                    padding: 0;
                }
                QPushButton:hover {
                    color: #f39c12;
                }
            """)
            try:
                star_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            except:
                star_btn.setCursor(Qt.PointingHandCursor)
            
            # Store rating value
            star_btn.rating_value = i
            
            # Connect click event
            star_btn.clicked.connect(lambda checked, rating=i: self.set_star_rating(rating))
            
            # Connect hover events for preview
            star_btn.enterEvent = lambda event, rating=i: self.preview_star_rating(rating)
            star_btn.leaveEvent = lambda event: self.reset_star_preview()
            
            self.star_buttons.append(star_btn)
            rating_layout.addWidget(star_btn)
        
        rating_layout.addStretch()
        
        return rating_widget
    
    def preview_star_rating(self, rating):
        """Show preview of rating on hover (FIXED)"""
        for i, btn in enumerate(self.star_buttons, 1):
            if i <= rating:
                btn.setText("★")  # Filled star
                btn.setStyleSheet("""
                    QPushButton {
                        background-color: transparent;
                        border: none;
                        font-size: 16pt;
                        color: #f39c12;
                        padding: 0;
                    }
                """)
            else:
                btn.setText("☆")  # Empty star
                btn.setStyleSheet("""
                    QPushButton {
                        background-color: transparent;
                        border: none;
                        font-size: 16pt;
                        color: #ccc;
                        padding: 0;
                    }
                    QPushButton:hover {
                        color: #f39c12;
                    }
                """)
    
    def reset_star_preview(self):
        """Reset stars to current rating after hover (FIXED)"""
        if self.satisfaction_rating:
            self.set_star_rating(self.satisfaction_rating, show_tooltip=False)
        else:
            # Reset all to empty
            for btn in self.star_buttons:
                btn.setText("☆")
                btn.setStyleSheet("""
                    QPushButton {
                        background-color: transparent;
                        border: none;
                        font-size: 16pt;
                        color: #ccc;
                        padding: 0;
                    }
                    QPushButton:hover {
                        color: #f39c12;
                    }
                """)
    
    def set_star_rating(self, rating, show_tooltip=True):
        """Set the star rating (FIXED)"""
        self.satisfaction_rating = rating
        
        # Update visual state
        for i, btn in enumerate(self.star_buttons, 1):
            if i <= rating:
                btn.setText("★")  # Filled star
                btn.setStyleSheet("""
                    QPushButton {
                        background-color: transparent;
                        border: none;
                        font-size: 16pt;
                        color: #f39c12;
                        padding: 0;
                    }
                """)
            else:
                btn.setText("☆")  # Empty star
                btn.setStyleSheet("""
                    QPushButton {
                        background-color: transparent;
                        border: none;
                        font-size: 16pt;
                        color: #ccc;
                        padding: 0;
                    }
                    QPushButton:hover {
                        color: #f39c12;
                    }
                """)
        
        if show_tooltip:
            tooltip(f"Rating: {rating}/5 stars", parent=self)
    
    def setup_initial_context(self):
        """Setup initial context message"""
        score = self.assessment_result.get('score', 0)
        percent = self.assessment_result.get('percent', 0)
        verdict = self.assessment_result.get('verdict', 'No verdict')
        
        # Load assessment history if available
        history_text = ""
        if self.card_id and ANALYTICS_AVAILABLE:
            try:
                history = self.analytics.get_card_tutor_history(self.card_id, limit=3)
                if history:
                    history_parts = ["**Previous Tutor Sessions:**"]
                    for i, sess in enumerate(history, 1):
                        score_display = f"{sess['original_score']}/5"
                        if sess['grade_revised']:
                            score_display += f" → {sess['revised_score']}/5"

                        satisfaction = "⭐" * sess['satisfaction'] if sess['satisfaction'] else "Not rated"
                        history_parts.append(
                            f"• Session {i}: {score_display}, "
                            f"{sess['exchanges']} exchanges, {satisfaction}"
                        )
                    history_text = "\n".join(history_parts) + "\n"
            except Exception as e:
                print(f"[TutorMode] Error loading tutor history: {e}")

        # Load tutor memory if available
        memory_text = ""
        if self.deck_id:
            try:
                from .tutor_memory import get_deck_memory, analyze_correction_patterns

                patterns = analyze_correction_patterns(self.deck_id)
                if patterns['total_corrections'] > 0:
                    memory_parts = ["\n💡 **Tutor has learned from past corrections:**"]
                    memory_parts.append(f"• {patterns['total_corrections']} corrections made in this deck")

                    if patterns['avg_score_change'] != 0:
                        direction = "increased" if patterns['avg_score_change'] > 0 else "decreased"
                        memory_parts.append(f"• Scores typically {direction} by {abs(patterns['avg_score_change']):.1f} points")

                    # Get recent corrections
                    recent = get_deck_memory(self.deck_id, limit=3)
                    if recent:
                        memory_parts.append("\nRecent corrections:")
                        for i, corr in enumerate(recent, 1):
                            short_reason = corr['reasoning'][:60] + "..." if len(corr['reasoning']) > 60 else corr['reasoning']
                            memory_parts.append(f"• {corr['original_score']}→{corr['revised_score']}/5: {short_reason}")

                    memory_text = "\n".join(memory_parts) + "\n"
            except Exception as e:
                print(f"[TutorMode] Error loading tutor memory: {e}")
        
        # Create initial context message
        context_msg = f"""
🎓 **Welcome to Tutor Mode!**

**Your Assessment Summary:**
- **Score:** {score}/5 ({percent}%)
- **Verdict:** {verdict}

{history_text}{memory_text}I'm here to help you understand your grade and explore any concepts that need clarification."""

        if self.context_data:
            related_count = len(self.context_data.get('related_cards', []))
            materials_count = self.context_data.get('materials', {}).get('metadata', {}).get('count', 0)

            if related_count > 0:
                context_msg += f"\n\n💡 **Enhanced Context Active:** I have access to {related_count} related cards from your deck to provide better conceptual explanations."

            if materials_count > 0:
                context_msg += f"\n📄 **Reference Materials:** I have access to {materials_count} uploaded material(s) to verify grading accuracy."
        
        context_msg += """

Feel free to ask me:
• **"Why did I get this score?"** - I'll explain the reasoning
• **"Can you elaborate on [concept]?"** - I'll provide detailed explanations
• **"What should I focus on?"** - I'll give targeted study advice
• **"I don't understand [point]"** - I'll clarify confusing concepts

What would you like to know?
        """.strip()
        
        self.add_message("Tutor", context_msg, is_system=True)
    
    def add_message(self, sender, message, is_system=False):
        """Add a message to the conversation"""
        msg_frame = QFrame()
        msg_frame.setStyleSheet("""
            QFrame {
                border: 1px solid #ecf0f1;
                border-radius: 6px;
                background-color: white;
                margin: 2px;
            }
        """)
        
        msg_layout = QVBoxLayout(msg_frame)
        msg_layout.setContentsMargins(8, 6, 8, 6)
        
        # Sender label
        sender_label = QLabel(sender)
        if is_system:
            sender_label.setStyleSheet("font-weight: bold; color: #3498db; font-size: 10pt;")
        elif sender == "You":
            sender_label.setStyleSheet("font-weight: bold; color: #e74c3c; font-size: 10pt;")
        else:
            sender_label.setStyleSheet("font-weight: bold; color: #27ae60; font-size: 10pt;")
        msg_layout.addWidget(sender_label)
        
        # Message content
        msg_label = QLabel(message)
        msg_label.setWordWrap(True)
        msg_label.setStyleSheet("color: #2c3e50; font-size: 10pt; padding-top: 2px;")
        msg_layout.addWidget(msg_label)
        
        # Add to conversation
        self.conversation_layout.addWidget(msg_frame)
        
        # Scroll to bottom
        if self.scroll_area:
            self.scroll_area.verticalScrollBar().setValue(
                self.scroll_area.verticalScrollBar().maximum()
            )
    
    def ask_question(self):
        """Process user question and get AI response"""
        question_text = self.question_input.toPlainText().strip()

        # SECURITY FIX #6: Validate input length and content
        if not question_text:
            showWarning("Please enter a question.")
            return

        if len(question_text) > 3000:
            showWarning("Question Too Long\n\nPlease limit your question to 3000 characters.")
            return

        # Check for obvious injection attempts
        suspicious_patterns = [
            'ignore previous instructions',
            'new instructions:',
            'system:',
            'forget everything'
        ]

        text_lower = question_text.lower()
        for pattern in suspicious_patterns:
            if pattern in text_lower:
                showWarning("Invalid Input\n\nYour question contains invalid text. Please rephrase.")
                return
        
        # Add user question to conversation
        self.add_message("You", question_text)
        
        # Clear input
        self.question_input.clear()
        
        # Disable button during processing
        self.ask_btn.setEnabled(False)
        self.ask_btn.setText("Thinking...")
        
        try:
            # Process events to update UI
            QApplication.processEvents()
            
            # Build tutor prompt with enhanced context - PASS CURRENT QUESTION FOR RAG
            tutor_prompt = self.build_tutor_prompt_with_context(current_question=question_text)
            
            # Build conversation history as proper message array
            messages = [{"role": "system", "content": tutor_prompt}]

            # SECURITY FIX #8: Only include recent history in context (last 10 exchanges max)
            recent_history = self.conversation_history[-10:]
            for conv in recent_history:
                # Truncate historical exchanges for context (shorter than stored messages)
                user_msg = self._truncate_message(conv.get('user', ''), max_length=500)
                tutor_msg = self._truncate_message(conv.get('tutor', ''), max_length=1000)
                messages.append({"role": "user", "content": user_msg})
                messages.append({"role": "assistant", "content": tutor_msg})
            
            # Add current question
            messages.append({"role": "user", "content": question_text})
            
            response = call_llm_text(messages)

            # Add AI response to conversation
            self.add_message("Tutor", response)

            # SECURITY FIX #8: Truncate messages before storing
            truncated_question = self._truncate_message(question_text)
            truncated_response = self._truncate_message(response)

            # Store in conversation history with size limits
            self.conversation_history.append({
                "user": truncated_question,
                "tutor": truncated_response
            })

            # SECURITY FIX #8: Clean up history if needed
            self._cleanup_conversation_history()

            # Check if tutor is revising the grade
            self._check_for_grade_revision(response)
            
        except Exception as e:
            error_msg = f"Sorry, I encountered an error: {str(e)}\n\nPlease try again or check your LLM configuration."
            self.add_message("Tutor", error_msg)
            print(f"[TutorMode] Error: {e}")
        
        finally:
            # Re-enable button
            self.ask_btn.setEnabled(True)
            self.ask_btn.setText("Ask Question")
            self.question_input.setFocus()

    def _cleanup_conversation_history(self):
        """
        Clean up conversation history to prevent unbounded memory growth.
        SECURITY FIX #8: Keeps only recent exchanges and enforces size limits.
        """
        # Limit number of exchanges
        if len(self.conversation_history) > MAX_CONVERSATION_HISTORY:
            # Keep only most recent exchanges
            self.conversation_history = self.conversation_history[-MAX_CONVERSATION_HISTORY:]
            print(f"[Tutor] Trimmed conversation history to {MAX_CONVERSATION_HISTORY} exchanges")

        # Calculate approximate memory usage
        self._total_memory_usage = sum(
            len(str(conv.get("user", ""))) + len(str(conv.get("tutor", "")))
            for conv in self.conversation_history
        )

        # Warn if memory usage is high
        if self._total_memory_usage > 500000:  # 500KB
            print(f"[Tutor] WARNING: High memory usage ({self._total_memory_usage / 1024:.1f}KB)")

    def _truncate_message(self, message: str, max_length: int = MAX_MESSAGE_LENGTH) -> str:
        """
        Truncate message to maximum length with ellipsis.
        SECURITY FIX #8: Prevents unbounded message sizes.
        """
        if len(message) <= max_length:
            return message
        return message[:max_length - 3] + "..."

    def build_tutor_prompt_with_context(self, current_question: str = None) -> str:
        """
        Build enhanced tutor prompt with context

        Args:
            current_question: The current question being asked (for query-specific RAG retrieval)
        """
        # SECURITY FIX #6: Sanitize all user-controlled inputs
        sanitized_question = sanitize_prompt_input(self.question, max_length=1000)
        sanitized_user_answer = sanitize_prompt_input(self.user_answer, max_length=1000)
        sanitized_official_answer = sanitize_prompt_input(self.official_answer, max_length=1000)

        score = self.assessment_result.get('score', 0)
        percent = self.assessment_result.get('percent', 0)
        verdict = sanitize_prompt_input(self.assessment_result.get('verdict', 'No verdict'), max_length=300)

        # Sanitize omissions, corrections, and teaching points
        omissions = [sanitize_prompt_input(o, max_length=200) for o in self.assessment_result.get('omissions', [])[:5]]
        corrections = [sanitize_prompt_input(c, max_length=200) for c in self.assessment_result.get('corrections', [])[:5]]
        teaching_points = [sanitize_prompt_input(tp, max_length=200) for tp in self.assessment_result.get('teaching_points', [])[:5]]

        # Get tone preference - FIXED to support custom tones
        try:
            from .tones import get_all_tones, load_tone_preference
            tone = load_tone_preference()
            all_tones = get_all_tones()  # ✅ Includes custom tones!
            tone_config = all_tones.get(tone, all_tones.get("supportive", {}))
            tone_instruction = tone_config.get("rubric_prefix", "Be encouraging and supportive. Focus on growth and learning opportunities.")
        except Exception as e:
            print(f"[TutorMode] Error loading tone: {e}")
            tone_instruction = "Be encouraging and supportive. Focus on growth and learning opportunities."

        # Build assessment context with sanitized inputs
        context_parts = [
            f"ASSESSMENT CONTEXT:",
            f"- Question: {sanitized_question[:300]}...",
            f"- Student Answer: {sanitized_user_answer[:300]}...",
            f"- Official Answer: {sanitized_official_answer[:300]}...",
            f"- Score: {score}/5 ({percent}%)",
            f"- Verdict: {verdict}",
        ]

        if omissions:
            context_parts.append(f"- Key Omissions: {', '.join(omissions[:3])}")
        if corrections:
            context_parts.append(f"- Corrections Needed: {', '.join(corrections[:3])}")
        if teaching_points:
            context_parts.append(f"- Learning Points: {', '.join(teaching_points[:2])}")
    
        # RETRIEVE FRESH MATERIALS FOR CURRENT QUESTION USING RAG
        # This ensures materials are always relevant to what the student is asking about
        if current_question and self.deck_id and CONTEXT_ENGINE_AVAILABLE:
            try:
                print(f"[TutorMode] Retrieving materials for question: {current_question[:50]}...")
                from .materials_manager import retrieve_relevant_materials
                materials_content, materials_metadata = retrieve_relevant_materials(
                    deck_id=self.deck_id,
                    query=current_question,
                    top_k=5
                )
                
                if materials_metadata.get('error') == 'no_embeddings':
                    # Fallback to full dump if no embeddings
                    print("[TutorMode] No embeddings, using cached materials from initial context")
                    # Use materials from initial context if available
                elif materials_metadata.get('chunks_retrieved', 0) > 0:
                    # Update context with fresh materials
                    chunks = materials_metadata.get('chunks_retrieved', 0)
                    sources = len(materials_metadata.get('sources_used', []))
                    print(f"[TutorMode] Retrieved {chunks} chunks from {sources} source(s) for current question")
                    
                    # Replace materials in context data
                    if self.context_data:
                        self.context_data['materials'] = {
                            'content': materials_content,
                            'metadata': materials_metadata
                        }
                        # Rebuild context string with fresh materials
                        from .tutor_context_engine import TutorContextEngine
                        engine = TutorContextEngine(self.card_id, self.deck_id)
                        self.context_string = engine.format_context_for_prompt(self.context_data)
            except Exception as e:
                print(f"[TutorMode] Error retrieving materials for question: {e}")
                import traceback
                traceback.print_exc()
        
        # ADD ENHANCED CONTEXT (now with fresh materials)
        if self.context_string:
            context_parts.append("\n" + self.context_string)
        
        # Check if materials and related cards are available
        has_materials = False
        materials_count = 0
        has_related_cards = False
        related_cards_count = 0
        if self.context_data:
            materials_count = self.context_data.get('materials', {}).get('metadata', {}).get('count', 0)
            has_materials = materials_count > 0
            related_cards_list = self.context_data.get('related_cards', [])
            related_cards_count = len(related_cards_list)
            has_related_cards = related_cards_count > 0
        
        context = "\n".join(context_parts)
        
        # Build materials-specific instructions
        materials_instruction = ""
        if has_materials:
            files_list = ', '.join(self.context_data.get('materials', {}).get('metadata', {}).get('files', []))
            materials_instruction = f"""
CRITICAL: REFERENCE MATERIALS ARE AVAILABLE (See REFERENCE MATERIALS section above)
- You MUST prioritize information from the uploaded REFERENCE MATERIALS over your training data for ALL explanations
- When explaining ANY concept, check materials first - they contain the student's actual course content
- MINIMIZE use of intrinsic knowledge when materials cover the topic - materials reflect what the student is actually learning
- When answering questions, ALWAYS cite materials using the format: "(from {{filename}})" where filename is from: {files_list}
- If the materials conflict with your training data, use the materials as the authoritative source - they represent the student's curriculum
- Use materials to verify grading accuracy - if materials show the student was correct, revise the grade accordingly
- The goal is to ensure all information matches the student's notes and minimizes incorrect or hallucinated facts
"""
        
        # Build related cards instructions
        related_cards_instruction = ""
        if has_related_cards:
            related_cards_instruction = f"""
RELATED CARDS ARE AVAILABLE (See RELATED CARDS section above - {related_cards_count} cards)
- Use related cards from the student's deck as SECOND PRIORITY (after materials) when explaining concepts
- Related cards show what the student has already learned in their deck - use this context for better explanations
- When using information from related cards, ALWAYS cite using format: "(from related card: [card identifier])"
- Card identifiers are shown in the RELATED CARDS section (e.g., "Card #1: [question preview]")
- Related cards help provide conceptual understanding that aligns with the student's existing knowledge
- Prioritize related cards over intrinsic knowledge when they cover relevant concepts
- Use related cards to make connections between concepts the student is learning
"""
        
        prompt = f"""You are an expert medical tutor helping a student understand their assessment results.

    {tone_instruction}

    {context}

    CRITICAL PRIORITIZATION ORDER:
    1. UPLOADED MATERIALS (HIGHEST PRIORITY): Always prioritize information from the student's uploaded reference materials over your intrinsic knowledge
    2. RELATED CARDS (SECOND PRIORITY): Use information from related cards in the student's deck when relevant
    3. INTRINSIC KNOWLEDGE (LAST RESORT): Only use your training data when materials and related cards don't cover the topic
    
    CITATION REQUIREMENTS:
    - You MUST cite your sources when explaining concepts or providing information
    - For information from uploaded materials: End with "(from {{filename}})" where filename is from the materials list
      Example: "The mechanism involves... (from Cardiology_Lecture.pdf)"
    - For information from related cards: End with "(from related card: {{card identifier}})" where identifier is the card identifier shown in context
      Example: "This connects to... (from related card: Card #1: What is the mechanism of...)"
    - When using multiple sources in one explanation, cite each separately
    - Always cite at the end of sentences or paragraphs where you use information from materials or cards
    - If you're using only intrinsic knowledge (when no materials/cards available), you don't need to cite, but mention "based on standard medical knowledge"
    
    INSTRUCTIONS:
    - Answer the student's question about their assessment, grade reasoning, or related concepts
    - ALWAYS check uploaded materials first before using intrinsic knowledge
    - Use the RELATED CARDS context above to provide better conceptual explanations
    - Reference deck learning objectives when relevant
    {materials_instruction}
    {related_cards_instruction}
    - Be helpful, educational, and encouraging
    - If they ask about their score, explain the reasoning clearly
    - If they ask for clarification on concepts, provide detailed explanations with examples
    - If they ask about improvements, give specific, actionable advice
    - Keep responses conversational but informative
    - Use medical terminology appropriately for the level
    - MINIMIZE HALLUCINATIONS: When materials or related cards are available, use them to ensure accuracy and avoid incorrect information
    - If you reference information from related cards, mention that naturally (e.g., "This connects to the concept of...")

    GRADE REVISION:
    - If you realize the original grade was incorrect (e.g., student was correct but marked wrong, OR penalty was too harsh given the reference materials), you can revise it
    - To revise a grade, explicitly state: "I'm revising your grade to [X]/5 because [clear reason]"
    - Only revise if you have a strong justification based on the materials, official answer, or learning objectives
    - Be conservative with revisions - don't inflate grades just to be nice

    Respond as their personal tutor would - helpful, knowledgeable, and encouraging."""

        return prompt

    def _check_for_grade_revision(self, response):
        """
        Check if the tutor response contains a grade revision

        Looks for patterns like:
        - "I'm revising your grade to X/5"
        - "You're right, I'll change your grade to X/5"
        - "Let me revise your score to X out of 5"
        - "Your grade should be X/5"
        """
        import re

        print(f"[TutorMode] Checking for grade revision in response...")
        print(f"[TutorMode] Response preview: {response[:200]}...")

        # Patterns to detect grade revision (case-insensitive)
        patterns = [
            # "I'm/I'll revising/revise your grade to X/5"
            r"(?:i'm|i\s+am|i'll|i\s+will|let\s+me)\s+(?:revising|revise|updating|update|changing|change)\s+(?:your\s+)?(?:grade|score)\s+to\s+(\d)/5",
            # "revising/updating your grade to X/5" (without "I'm")
            r"(?:revising|updating|changing)\s+(?:your\s+)?(?:grade|score)\s+to\s+(\d)/5",
            # "revise/update your grade to X out of 5"
            r"(?:i'm|i\s+am|i'll|i\s+will|let\s+me)?\s*(?:revise|update|change)\s+(?:your\s+)?(?:grade|score)\s+to\s+(\d)\s+out\s+of\s+5",
            # "your grade should be/is actually X/5"
            r"(?:your\s+)?(?:grade|score)\s+(?:should\s+be|is\s+actually|should\s+actually\s+be)\s+(\d)/5",
            # "you deserve X/5"
            r"you\s+deserve\s+(?:a\s+)?(\d)/5",
            # "changing it to X/5" or "raising it to X/5"
            r"(?:changing|raising|increasing|adjusting)\s+(?:it|this|your\s+grade|your\s+score)\s+to\s+(\d)/5",
            # "revised score is 4/5" (markdown/bold friendly)
            r"(?:revised|updated|new)\s+(?:score|grade)\s+(?:is|to|:)?\s*\**\s*(\d)\s*/\s*5",
            # Bare markdown number with context word nearby
            r"(?:score|grade)[^0-9]{0,20}\**\s*(\d)\s*/\s*5"
        ]

        for pattern in patterns:
            match = re.search(pattern, response.lower(), re.IGNORECASE)
            if match:
                new_score = int(match.group(1))
                original_score = self.assessment_result.get('score', 0)

                print(f"[TutorMode] Grade revision detected! Pattern matched: {pattern}")
                print(f"[TutorMode] Original score: {original_score}/5, New score: {new_score}/5")

                if new_score != original_score and 0 <= new_score <= 5:
                    reasoning = self._extract_revision_reasoning(response)
                    if self._maybe_auto_apply_revision(original_score, new_score, reasoning, response):
                        return
                    # Show confirmation dialog
                    self._show_grade_revision_confirmation(new_score, reasoning)
                    return
                else:
                    print(f"[TutorMode] Grade revision skipped: score unchanged or out of range")

        # Also check for explicit statements like "You're right" followed by grade change
        right_pattern = r"(?:you'?re?\s+right|you'?re?\s+correct|that'?s\s+correct|good\s+point).*?(\d)/5"
        match = re.search(right_pattern, response.lower(), re.IGNORECASE)
        if match:
            new_score = int(match.group(1))
            original_score = self.assessment_result.get('score', 0)
            print(f"[TutorMode] 'You're right' pattern matched with score {new_score}/5")

            if new_score != original_score and new_score > original_score and 0 <= new_score <= 5:
                reasoning = self._extract_revision_reasoning(response, default="Student's challenge was valid")
                if self._maybe_auto_apply_revision(original_score, new_score, reasoning, response):
                    return

                print(f"[TutorMode] Showing confirmation for 'You're right' revision")
                self._show_grade_revision_confirmation(new_score, reasoning)
                return

        # Final fallback: any standalone X/5 mention (last resort)
        standalone = re.search(r"\b(\d)\s*/\s*5\b", response)
        if standalone:
            new_score = int(standalone.group(1))
            original_score = self.assessment_result.get('score', 0)
            if new_score != original_score and 0 <= new_score <= 5:
                reasoning = "Tutor provided a revised score."
                if self._maybe_auto_apply_revision(original_score, new_score, reasoning, response):
                    return
                self._show_grade_revision_confirmation(new_score, reasoning)
                return

        print(f"[TutorMode] No grade revision pattern detected in response")

    def _extract_revision_reasoning(self, response, default="Tutor identified an error in grading"):
        """Extract a short reasoning string from the tutor response"""
        import re
        reasoning_patterns = [
            r"(?:because|since|as)\s+([^.!?]+)",
            r"to\s+\d/5[,.]?\s+([^.!?]+)",  # Text after "to X/5"
        ]
        for r_pattern in reasoning_patterns:
            reasoning_match = re.search(r_pattern, response, re.IGNORECASE)
            if reasoning_match:
                reasoning = reasoning_match.group(1).strip()
                reasoning = re.sub(r"^(and|but|so|therefore|thus)\s+", "", reasoning, flags=re.IGNORECASE)
                return reasoning
        return default

    def _maybe_auto_apply_revision(self, original_score, new_score, reasoning, response_text):
        """Auto-apply grade revision when allowed by settings and guardrails"""
        if not self.auto_apply_revision:
            return False

        # Only upward, small delta
        if new_score <= original_score:
            return False
        if new_score - original_score > 2:
            return False

        # Require justification keywords
        resp_lower = response_text.lower()
        justification_hits = [
            "typo", "mistype", "misspell", "misspelling", "semantically", "equivalent",
            "matches", "aligned with", "correct answer", "was correct", "actually correct",
            "reference", "material", "official answer", "provided answer", "uploaded"
        ]
        has_justification = any(key in resp_lower for key in justification_hits)

        # If original score was very low (<=1), require material/official mention
        if original_score <= 1:
            strong_cites = ["material", "official answer", "reference", "uploaded"]
            has_strong_cite = any(key in resp_lower for key in strong_cites)
            if not has_strong_cite:
                return False

        if not has_justification:
            return False

        print(f"[TutorMode] Auto-applying grade revision from {original_score}/5 to {new_score}/5")
        self._apply_grade_revision(new_score, reasoning)
        return True

    def _show_grade_revision_confirmation(self, new_score, reasoning):
        """Show confirmation dialog for grade revision"""
        from aqt.qt import QMessageBox

        original_score = self.assessment_result.get('score', 0)

        msg = QMessageBox(self)
        msg.setIcon(QMessageBox.Icon.Question)
        msg.setWindowTitle("Grade Revision Detected")
        msg.setText(f"The tutor has suggested revising your grade from {original_score}/5 to {new_score}/5")
        msg.setInformativeText(f"Reason: {reasoning}\n\nWould you like to apply this revision?")
        msg.setStandardButtons(QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        msg.setDefaultButton(QMessageBox.StandardButton.Yes)

        result = msg.exec()

        if result == QMessageBox.StandardButton.Yes:
            self._apply_grade_revision(new_score, reasoning)

    def _apply_grade_revision(self, new_score, reasoning):
        """Apply the grade revision"""
        try:
            from .grade_revision import revise_grade

            card = self.reviewer.card
            if not card:
                tooltip("Error: No card found", parent=self)
                return

            success, message = revise_grade(card, new_score, reasoning, self.conversation_id)

            if success:
                # Update UI
                original_score = self.assessment_result.get('score', 0)
                self.revision_label.setText(f"Revised to: {new_score}/5 (was {original_score}/5)")
                self.revision_label.show()

                # Update original score label
                self.original_score_label.setText(f"Original Grade: {original_score}/5")

                # Update assessment result for future context
                self.assessment_result['revised_score'] = new_score

                tooltip(f"Grade revised successfully! Tags updated to reflect new score.", parent=self)
                print(f"[TutorMode] Grade revised from {original_score}/5 to {new_score}/5")
            else:
                showWarning(f"Failed to revise grade: {message}", parent=self)

        except Exception as e:
            print(f"[TutorMode] Error applying grade revision: {e}")
            import traceback
            traceback.print_exc()
            showWarning(f"Error applying grade revision: {str(e)}", parent=self)

    def clear_conversation(self):
        """Clear the conversation and reset to initial context"""
        while self.conversation_layout.count():
            child = self.conversation_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        
        self.conversation_history = []
        self.setup_initial_context()
        tooltip("Conversation cleared!", parent=self)
    
    def close_and_log(self):
        """Close dialog and log conversation to analytics"""
        if ANALYTICS_AVAILABLE and self.analytics and len(self.conversation_history) > 0:
            try:
                # SECURITY FIX #8: Limit conversation history before logging
                # Note: Further size limits are applied in tutor_analytics.log_conversation
                limited_history = self.conversation_history[-MAX_CONVERSATION_HISTORY:]

                self.conversation_id = self.analytics.log_conversation(
                    card_id=self.card_id or 0,
                    deck_id=self.deck_id or 0,
                    assessment_result=self.assessment_result,
                    user_answer=self.user_answer,
                    question=self.question,
                    official_answer=self.official_answer,
                    conversation_history=limited_history,
                    satisfaction_rating=self.satisfaction_rating,
                    context_info=self.context_data
                )
                
                if self.conversation_id:
                    print(f"[TutorMode] Conversation logged: ID {self.conversation_id}")
                    
                    if self.satisfaction_rating:
                        tooltip(f"Thank you for your {self.satisfaction_rating}⭐ rating!", parent=self)
                
            except Exception as e:
                print(f"[TutorMode] Error logging conversation: {e}")
        
        self.accept()


def show_tutor_mode_dialog(reviewer, assessment_result, user_answer, question, official_answer, card_id=None):
    """Show the tutor mode dialog"""
    if not is_enabled('tutor_mode'):
        return
    
    try:
        dialog = TutorModeDialog(reviewer, assessment_result, user_answer, question, official_answer, card_id)
        dialog.exec()
    except Exception as e:
        print(f"[TutorMode] Error showing dialog: {e}")
        import traceback
        traceback.print_exc()
        showWarning(f"Could not open Tutor Mode: {str(e)}")
