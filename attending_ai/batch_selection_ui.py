"""
Card Selection UI for Batch Assessment
Allows users to select which cards to assess in batch mode
"""

from aqt.qt import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                    QComboBox, QSpinBox, QRadioButton, QButtonGroup, QGroupBox)
from aqt.utils import showInfo
from aqt import mw
from .batch_assessment import get_cards_by_criteria
from .batch_assessment_ui import show_batch_assessment_dialog

class BatchSelectionDialog(QDialog):
    """Dialog for selecting cards for batch assessment"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setup_ui()
    
    def setup_ui(self):
        """Setup the card selection UI"""
        self.setWindowTitle("Select Cards for Batch Assessment")
        self.setMinimumWidth(500)
        
        layout = QVBoxLayout(self)
        
        # Title
        title = QLabel("Select Cards for Batch Assessment")
        title.setStyleSheet("font-weight: bold; font-size: 14pt; padding-bottom: 10px;")
        layout.addWidget(title)
        
        # Selection method
        method_group = QGroupBox("Selection Method")
        method_layout = QVBoxLayout(method_group)
        
        self.method_group = QButtonGroup()
        
        self.due_radio = QRadioButton("Due cards")
        self.due_radio.setChecked(True)
        self.method_group.addButton(self.due_radio, 0)
        method_layout.addWidget(self.due_radio)
        
        self.tag_radio = QRadioButton("Cards with tag:")
        self.method_group.addButton(self.tag_radio, 1)
        tag_layout = QHBoxLayout()
        tag_layout.addWidget(self.tag_radio)
        self.tag_combo = QComboBox()
        self.tag_combo.setEnabled(False)
        self.populate_tags()
        tag_layout.addWidget(self.tag_combo)
        tag_layout.addStretch()
        method_layout.addLayout(tag_layout)
        
        self.deck_radio = QRadioButton("Cards from deck:")
        self.method_group.addButton(self.deck_radio, 2)
        deck_layout = QHBoxLayout()
        deck_layout.addWidget(self.deck_radio)
        self.deck_combo = QComboBox()
        self.deck_combo.setEnabled(False)
        self.populate_decks()
        deck_layout.addWidget(self.deck_combo)
        deck_layout.addStretch()
        method_layout.addLayout(deck_layout)
        
        # Connect radio buttons to enable/disable combos
        self.tag_radio.toggled.connect(lambda checked: self.tag_combo.setEnabled(checked))
        self.deck_radio.toggled.connect(lambda checked: self.deck_combo.setEnabled(checked))
        
        layout.addWidget(method_group)
        
        # Limit
        limit_layout = QHBoxLayout()
        limit_layout.addWidget(QLabel("Maximum cards:"))
        self.limit_spin = QSpinBox()
        self.limit_spin.setMinimum(1)
        self.limit_spin.setMaximum(500)
        self.limit_spin.setValue(25)
        limit_layout.addWidget(self.limit_spin)
        limit_layout.addStretch()
        layout.addLayout(limit_layout)
        
        # Preview count
        self.preview_label = QLabel("")
        self.preview_label.setStyleSheet("color: #666; font-style: italic; padding: 10px;")
        layout.addWidget(self.preview_label)
        
        preview_btn = QPushButton("Preview Selection")
        preview_btn.clicked.connect(self.preview_selection)
        layout.addWidget(preview_btn)
        
        # Action buttons
        btn_layout = QHBoxLayout()
        
        start_btn = QPushButton("Start Batch Assessment")
        start_btn.setStyleSheet("""
            QPushButton {
                background-color: #27ae60;
                color: white;
                border: none;
                padding: 10px 20px;
                font-weight: bold;
            }
            QPushButton:hover {
                background-color: #229954;
            }
        """)
        start_btn.clicked.connect(self.start_batch)
        btn_layout.addWidget(start_btn)
        
        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)
        
        layout.addLayout(btn_layout)
        
        # Initial preview
        self.preview_selection()
    
    def populate_tags(self):
        """Populate tag combo with available tags"""
        try:
            # Add AI tags
            self.tag_combo.addItem("ai_weak", "ai_weak")
            self.tag_combo.addItem("ai_review", "ai_review")
            self.tag_combo.addItem("ai_good", "ai_good")
            self.tag_combo.addItem("ai_excellent", "ai_excellent")
            
            # Add other common tags
            all_tags = mw.col.tags.all()
            for tag in sorted(all_tags):
                if not tag.startswith('ai_'):
                    self.tag_combo.addItem(tag, tag)
        except Exception as e:
            print(f"[BatchSelection] Error populating tags: {e}")
    
    def populate_decks(self):
        """Populate deck combo with available decks"""
        try:
            decks = mw.col.decks.all()
            for deck in sorted(decks, key=lambda d: d['name']):
                self.deck_combo.addItem(deck['name'], deck['id'])
        except Exception as e:
            print(f"[BatchSelection] Error populating decks: {e}")
    
    def get_selected_criteria(self):
        """Get the currently selected criteria"""
        checked_id = self.method_group.checkedId()
        limit = self.limit_spin.value()
        
        if checked_id == 0:  # Due cards
            return 'due', None, limit
        elif checked_id == 1:  # Tag
            tag = self.tag_combo.currentData()
            return 'tag', tag, limit
        elif checked_id == 2:  # Deck
            deck_id = self.deck_combo.currentData()
            return 'deck', deck_id, limit
        
        return None, None, None
    
    def preview_selection(self):
        """Preview how many cards will be selected"""
        criteria_type, criteria_value, limit = self.get_selected_criteria()
        
        if criteria_type:
            card_ids = get_cards_by_criteria(criteria_type, criteria_value, limit)
            count = len(card_ids)
            
            if count == 0:
                self.preview_label.setText("⚠️  No cards found with these criteria")
            elif count < limit:
                self.preview_label.setText(f"✓ Found {count} cards (less than limit)")
            else:
                self.preview_label.setText(f"✓ Will assess {count} cards")
        else:
            self.preview_label.setText("")
    
    def start_batch(self):
        """Start batch assessment with selected cards"""
        criteria_type, criteria_value, limit = self.get_selected_criteria()
        
        if not criteria_type:
            showInfo("Please select a criteria method.")
            return
        
        # Get cards
        card_ids = get_cards_by_criteria(criteria_type, criteria_value, limit)
        
        if not card_ids:
            showInfo("No cards found with the selected criteria.")
            return
        
        # Close this dialog
        self.accept()
        
        # Show batch assessment dialog
        show_batch_assessment_dialog(card_ids, parent=self.parent())


def show_batch_selection_dialog(parent=None):
    """Show the batch selection dialog"""
    # Handle case where parent might be a boolean from Qt signal
    if not isinstance(parent, (type(None), object)) or parent is True or parent is False:
        parent = None
    dialog = BatchSelectionDialog(parent)
    dialog.exec()