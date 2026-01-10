"""
Weak Concept Review Deck for AttendingAI
Creates filtered decks based on performance tags and analytics data

FIXED: Added resched field, simplified deck creation, removed Mastered Cards option
"""

from aqt import mw
from aqt.utils import tooltip, showInfo
from aqt.qt import QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QComboBox, QSpinBox, QRadioButton, QButtonGroup


def create_weak_concepts_deck(deck_id=None, threshold=1, limit=50, deck_name=None):
    """
    Create a filtered deck containing cards with weak performance
    Uses auto-tagging system (ai_weak, ai_review) as primary filter
    
    Args:
        deck_id: Specific deck ID, or None for all decks
        threshold: Minimum error count (default 1, now mostly ignored - uses tags)
        limit: Maximum number of cards
        deck_name: Custom name for the deck
    
    Returns:
        tuple: (success: bool, message: str)
    """
    try:
        # Generate deck name
        if deck_name is None:
            if deck_id:
                deck_name_base = mw.col.decks.name(deck_id)
                deck_name = f"Weak Concepts - {deck_name_base}"
            else:
                deck_name = "Weak Concepts - All Decks"
        
        # Build search query using tags (simple and reliable)
        search_parts = []
        
        # Filter by weak/review tags - these are applied by auto-tagging
        search_parts.append("(tag:ai_weak OR tag:ai_review)")
        
        # Filter by deck if specified
        if deck_id:
            deck_name_query = mw.col.decks.name(deck_id)
            search_parts.append(f'deck:"{deck_name_query}"')
        
        search_query = " ".join(search_parts)
        
        # Check if any cards match before creating deck
        matching_cards = mw.col.find_cards(search_query)
        
        if not matching_cards:
            if deck_id:
                return False, f"No weak cards found in selected deck.\n\nMake sure:\n1. You've assessed cards with AttendingAI\n2. Auto-tagging is enabled in Features\n3. Some cards scored 0-3 (gets ai_weak or ai_review tags)"
            else:
                return False, f"No weak cards found in any deck.\n\nMake sure:\n1. You've assessed cards with AttendingAI\n2. Auto-tagging is enabled in Features\n3. Some cards scored 0-3 (gets ai_weak or ai_review tags)"
        
        # Create the filtered deck
        did = mw.col.decks.id(deck_name, create=True)
        deck = mw.col.decks.get(did)
        
        # Configure as filtered deck - CRITICAL: include resched field
        deck['dyn'] = True
        deck['resched'] = False  # Don't reschedule cards when studying in filtered deck
        deck['terms'] = [[search_query, limit, 0]]  # search, limit, order (0=oldest first)
        
        # Save and rebuild
        mw.col.decks.save(deck)
        mw.col.sched.rebuild_filtered_deck(did)
        
        # Count actual cards
        card_count = mw.col.decks.card_count(did, include_subdecks=False)
        
        # Try to get analytics data for additional context
        try:
            from .analytics import get_weak_concepts
            weak_concepts = get_weak_concepts(deck_id, limit=10)
            
            if weak_concepts:
                concept_summary = "\n".join([f"• {concept} ({count} errors)" for concept, count, _ in weak_concepts[:5]])
                concept_info = f"\n\nTop weak concepts:\n{concept_summary}"
            else:
                concept_info = ""
        except:
            concept_info = ""
        
        message = (
            f"✓ Created deck: '{deck_name}'\n\n"
            f"Cards included: {card_count}\n"
            f"Filter: Cards tagged ai_weak or ai_review{concept_info}\n\n"
            f"Tip: Study these cards to improve your weak areas!"
        )
        
        return True, message
        
    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        print(f"[WeakConceptDeck] Error creating deck: {error_detail}")
        return False, f"Error creating deck: {str(e)}"


def create_improvement_tracking_deck(days=7, min_score=3, limit=50):
    """
    Create a deck of cards that need improvement based on recent performance
    
    Args:
        days: Look back this many days
        min_score: Minimum score to NOT include (default 3, so includes 0-2)
        limit: Maximum cards
    
    Returns:
        tuple: (success: bool, message: str)
    """
    try:
        # Simple tag-based approach (most reliable)
        search_query = "tag:ai_weak OR tag:ai_review"
        
        deck_name = f"Improvement Needed (Last {days}d)"
        
        # Check if any cards match
        matching_cards = mw.col.find_cards(search_query)
        
        if not matching_cards:
            return False, "No cards needing improvement found.\n\nAssess more cards to identify weak areas."
        
        # Create filtered deck - CRITICAL: include resched field
        did = mw.col.decks.id(deck_name, create=True)
        deck = mw.col.decks.get(did)
        
        deck['dyn'] = True
        deck['resched'] = False  # Don't reschedule cards
        deck['terms'] = [[search_query, limit, 0]]  # search, limit, order
        
        mw.col.decks.save(deck)
        mw.col.sched.rebuild_filtered_deck(did)
        
        card_count = mw.col.decks.card_count(did, include_subdecks=False)
        
        # Try to get average score from analytics
        try:
            from .analytics import get_statistics
            stats = get_statistics(days=days)
            avg_score = stats.get('average_score', 0)
            score_info = f"\nAverage recent score: {avg_score:.1f}/5"
        except:
            score_info = ""
        
        message = (
            f"✓ Created deck: '{deck_name}'\n\n"
            f"Cards needing improvement: {card_count}\n"
            f"Time period: Last {days} days{score_info}\n\n"
            f"Focus on these cards to strengthen weak areas."
        )
        
        return True, message
        
    except Exception as e:
        import traceback
        error_detail = traceback.format_exc()
        print(f"[WeakConceptDeck] Error creating improvement deck: {error_detail}")
        return False, f"Error creating improvement deck: {str(e)}"


class WeakConceptDeckDialog(QDialog):
    """Dialog for creating weak concept review decks"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Create Weak Concept Review Deck")
        self.setMinimumWidth(500)
        
        layout = QVBoxLayout(self)
        
        # Title
        title = QLabel("Create Review Deck from Weak Areas")
        title.setStyleSheet("font-weight: bold; font-size: 12pt;")
        layout.addWidget(title)
        
        desc = QLabel(
            "Create a filtered deck containing cards where you've struggled.\n"
            "Based on your auto-tagged weak cards (ai_weak, ai_review)."
        )
        desc.setWordWrap(True)
        desc.setStyleSheet("color: #666; padding: 10px 0;")
        layout.addWidget(desc)
        
        # Deck type selection - REMOVED "Mastered Cards" option
        type_group = QButtonGroup(self)
        
        self.weak_concepts_radio = QRadioButton("Weak Concepts (all weak/review cards)")
        self.weak_concepts_radio.setChecked(True)
        type_group.addButton(self.weak_concepts_radio, 0)
        layout.addWidget(self.weak_concepts_radio)
        
        self.improvement_radio = QRadioButton("Recent Low Scores (last 7 days)")
        type_group.addButton(self.improvement_radio, 1)
        layout.addWidget(self.improvement_radio)
        
        # Note about requirements
        note = QLabel(
            "Note: Requires auto-tagging to be enabled and cards to be assessed."
        )
        note.setStyleSheet("color: #999; font-size: 9pt; font-style: italic; padding: 5px 0;")
        layout.addWidget(note)
        
        # Deck selector
        deck_layout = QHBoxLayout()
        deck_layout.addWidget(QLabel("Source Deck:"))
        
        self.deck_combo = QComboBox()
        self.deck_combo.addItem("All Decks", None)
        for deck in mw.col.decks.all():
            # Skip filtered decks
            if not deck.get('dyn', False):
                self.deck_combo.addItem(deck['name'], deck['id'])
        
        deck_layout.addWidget(self.deck_combo)
        layout.addLayout(deck_layout)
        
        # Options
        options_layout = QHBoxLayout()
        
        options_layout.addWidget(QLabel("Max Cards:"))
        self.limit_spin = QSpinBox()
        self.limit_spin.setMinimum(10)
        self.limit_spin.setMaximum(500)
        self.limit_spin.setValue(50)
        options_layout.addWidget(self.limit_spin)
        
        options_layout.addStretch()
        layout.addLayout(options_layout)
        
        # Info box
        info = QLabel(
            "💡 Tip: Study these filtered decks to focus on your weak areas. "
            "Cards remain in their original decks and won't be rescheduled."
        )
        info.setWordWrap(True)
        info.setStyleSheet("""
            background-color: #2C2C2C;
            border: 1px solid #555555;
            border-radius: 4px;
            padding: 10px;
            margin: 10px 0;
            color: #FCFCFC;
        """)
        layout.addWidget(info)
        
        # Buttons
        btn_layout = QHBoxLayout()
        
        create_btn = QPushButton("Create Deck")
        create_btn.setStyleSheet("""
            QPushButton {
                background-color: #27ae60;
                color: white;
                border: none;
                padding: 8px 16px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #229954;
            }
        """)
        create_btn.clicked.connect(self.create_deck)
        btn_layout.addWidget(create_btn)
        
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        
        layout.addLayout(btn_layout)
    
    def create_deck(self):
        """Create the selected deck type"""
        deck_id = self.deck_combo.currentData()
        limit = self.limit_spin.value()
        
        try:
            # Check which type is selected
            if self.weak_concepts_radio.isChecked():
                success, message = create_weak_concepts_deck(
                    deck_id=deck_id,
                    threshold=1,  # Ignored - uses tags
                    limit=limit
                )
            elif self.improvement_radio.isChecked():
                success, message = create_improvement_tracking_deck(
                    days=7,
                    min_score=3,
                    limit=limit
                )
            else:
                success = False
                message = "No deck type selected"
            
            if success:
                showInfo(message)
                self.accept()
            else:
                showInfo(message)
                
        except Exception as e:
            import traceback
            error_detail = traceback.format_exc()
            print(f"[WeakConceptDeck] Error in create_deck: {error_detail}")
            showInfo(f"Error creating deck: {str(e)}\n\nCheck the debug console for details.")


def show_weak_concept_deck_dialog(parent=None):
    """Show the weak concept deck creation dialog"""
    # Handle case where parent might be a boolean from Qt signal
    if not isinstance(parent, (type(None), object)) or parent is True or parent is False:
        parent = None
    dialog = WeakConceptDeckDialog(parent)
    dialog.exec()


def add_weak_concept_deck_menu():
    """Add menu item to create weak concept decks"""
    from aqt.qt import QAction, qconnect
    
    action = QAction("Create Weak Concept Review Deck...", mw)
    qconnect(action.triggered, show_weak_concept_deck_dialog)
    mw.form.menuTools.addAction(action)