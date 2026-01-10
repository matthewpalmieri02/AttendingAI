"""
Statistics dashboard for AttendingAI
Displays learning progress and weak areas
"""

from aqt import mw
from aqt.qt import (QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox,
                    QPushButton, QTabWidget, QWidget, QTextEdit, QScrollArea)
from aqt.utils import tooltip
from .analytics import (get_statistics, get_weak_concepts, get_recent_assessments,
                        get_score_distribution)

class StatisticsDashboard(QDialog):
    """Dashboard showing learning progress and statistics"""
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AttendingAI Statistics Dashboard")
        self.setMinimumWidth(800)
        self.setMinimumHeight(600)
        self.setStyleSheet("background-color: #333333;")
        
        layout = QVBoxLayout(self)
        
        # Title
        title = QLabel("Learning Progress Dashboard")
        title.setStyleSheet("font-weight: bold; font-size: 14pt; color: white;")
        layout.addWidget(title)
        
        # Deck selector
        selector_layout = QHBoxLayout()
        selector_layout.addWidget(QLabel("Deck:"))
        
        self.deck_combo = QComboBox()
        self.deck_combo.setStyleSheet("background-color: #444; color: white; border: 1px solid #555;")
        self.deck_combo.addItem("All Decks", None)
        
        for deck in mw.col.decks.all():
            self.deck_combo.addItem(deck['name'], deck['id'])
        
        self.deck_combo.currentIndexChanged.connect(self.refresh_dashboard)
        selector_layout.addWidget(self.deck_combo)
        selector_layout.addStretch()
        
        layout.addLayout(selector_layout)
        
        # Tabs
        tabs = QTabWidget()
        tabs.setStyleSheet("""
            QTabWidget::pane { border: 1px solid #555; }
            QTabBar::tab { background-color: #444; color: white; padding: 5px 15px; }
            QTabBar::tab:selected { background-color: #3498db; }
        """)
        
        tabs.addTab(self._create_overview_tab(), "Overview")
        tabs.addTab(self._create_weak_areas_tab(), "Weak Areas")
        tabs.addTab(self._create_history_tab(), "Recent")
        
        layout.addWidget(tabs)
        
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
        
        self.overview_display = None
        self.weak_areas_display = None
        self.history_display = None
    
    def _create_overview_tab(self):
        """Create overview statistics tab"""
        tab = QWidget()
        tab.setStyleSheet("color: white;")
        layout = QVBoxLayout(tab)
        
        self.overview_display = QTextEdit()
        self.overview_display.setReadOnly(True)
        self.overview_display.setStyleSheet("""
            QTextEdit {
                background-color: #444;
                color: white;
                border: 1px solid #555;
                font-family: Courier, monospace;
            }
        """)
        layout.addWidget(self.overview_display)
        
        return tab
    
    def _create_weak_areas_tab(self):
        """Create weak areas/concepts tab"""
        tab = QWidget()
        tab.setStyleSheet("color: white;")
        layout = QVBoxLayout(tab)
        
        self.weak_areas_display = QTextEdit()
        self.weak_areas_display.setReadOnly(True)
        self.weak_areas_display.setStyleSheet("""
            QTextEdit {
                background-color: #444;
                color: white;
                border: 1px solid #555;
            }
        """)
        layout.addWidget(self.weak_areas_display)
        
        return tab
    
    def _create_history_tab(self):
        """Create assessment history tab"""
        tab = QWidget()
        tab.setStyleSheet("color: white;")
        layout = QVBoxLayout(tab)
        
        self.history_display = QTextEdit()
        self.history_display.setReadOnly(True)
        self.history_display.setStyleSheet("""
            QTextEdit {
                background-color: #444;
                color: white;
                border: 1px solid #555;
                font-family: Courier, monospace;
                font-size: 9pt;
            }
        """)
        layout.addWidget(self.history_display)
        
        return tab
    
    def refresh_dashboard(self):
        """Refresh all dashboard displays"""
        deck_id = self.deck_combo.currentData()
        
        # Update overview
        self._update_overview(deck_id)
        
        # Update weak areas
        self._update_weak_areas(deck_id)
        
        # Update history
        self._update_history(deck_id)
    
    def _update_overview(self, deck_id):
        """Update overview statistics"""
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
Improvement (7d):       {'+' if stats['improvement_trend'] > 0 else ''}{stats['improvement_trend']}%

SCORE DISTRIBUTION
{'='*50}
5 (Perfect):            {'█' * distribution.get(5, 0)} ({distribution.get(5, 0)})
4 (Excellent):          {'█' * distribution.get(4, 0)} ({distribution.get(4, 0)})
3 (Good):               {'█' * distribution.get(3, 0)} ({distribution.get(3, 0)})
2 (Fair):               {'█' * distribution.get(2, 0)} ({distribution.get(2, 0)})
1 (Poor):               {'█' * distribution.get(1, 0)} ({distribution.get(1, 0)})
0 (Fail):               {'█' * distribution.get(0, 0)} ({distribution.get(0, 0)})
"""
        
        self.overview_display.setPlainText(text)
    
    def _update_weak_areas(self, deck_id):
        """Update weak areas display"""
        if not deck_id:
            text = "Select a specific deck to see weak areas."
        else:
            weak_concepts = get_weak_concepts(deck_id, limit=15)
            
            if not weak_concepts:
                text = "No weak areas identified yet. Keep practicing!"
            else:
                text = "TOP PROBLEMATIC CONCEPTS\n"
                text += f"{'='*50}\n\n"
                
                for i, (concept, count, last_seen) in enumerate(weak_concepts, 1):
                    from datetime import datetime
                    try:
                        last_date = datetime.fromisoformat(last_seen).strftime("%m/%d")
                    except:
                        last_date = "?"
                    
                    text += f"{i:2d}. {concept}\n"
                    text += f"     Errors: {count} | Last: {last_date}\n\n"
        
        self.weak_areas_display.setPlainText(text)
    
    def _update_history(self, deck_id):
        """Update recent assessment history"""
        recent = get_recent_assessments(deck_id=deck_id, limit=20)
        
        if not recent:
            text = "No assessment history available."
        else:
            text = "RECENT ASSESSMENTS\n"
            text += f"{'='*70}\n"
            text += f"{'Time':<19} {'Score':<8} {'Percent':<10} {'Verdict':<35}\n"
            text += f"{'-'*70}\n"
            
            for assess in recent:
                from datetime import datetime
                try:
                    time_str = datetime.fromisoformat(assess['timestamp']).strftime("%m/%d %H:%M")
                except:
                    time_str = "?"
                
                score = f"{assess['score']}/5"
                percent = f"{assess['percent']}%"
                verdict = assess['verdict'][:32] + "..." if len(assess['verdict']) > 32 else assess['verdict']
                
                text += f"{time_str:<19} {score:<8} {percent:<10} {verdict:<35}\n"
        
        self.history_display.setPlainText(text)


def show_statistics_dashboard():
    """Show the statistics dashboard"""
    dialog = StatisticsDashboard(mw)
    dialog.exec()


def add_dashboard_to_settings_hub():
    """This will be called from settings_hub to add the dashboard tab"""
    pass  # Dashboard will be added directly to settings hub