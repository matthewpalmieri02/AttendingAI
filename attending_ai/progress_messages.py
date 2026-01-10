"""
Random progress messages to entertain users during LLM grading
Shows a random message while waiting for the AI to respond
"""

import random

# Medical/educational themed progress messages
PROGRESS_MESSAGES = [
    "Grading your answer…",
    "Finding a physician…",
    "Consulting with attending…",
    "Reviewing differential diagnosis…",
    "Evaluating clinical reasoning…",
    "Assessing patient safety…",
    "Cross-referencing medical literature…",
    "Analyzing your response…",
    "Reassessing patient stability…",
    "Calculating renal dose adjustment…",
    "Verifying IV compatibility…",
    "Arguing with pharmacists…",
    "Refreshing the EMR until something loads…",
    "Integrating pathophysiology…",
    "Identifying cognitive bias…",
    "Cross-checking guidelines vs. real life…",
    "Considering zebras, but listening for horses…",
    "Referencing Grey’s Anatomy…",
    "Debugging the human body…",
    "Refilling coffee levels...",
    "Performing emotional triage...",
    "Typing notes (aggressively)...",
    "Correlating with prior medical records...",
    "Cross-referencing evidence-based guidelines...",
    "Reassessing vitals and trends...",
    "Googling: weird rash after antibiotics...",
    "Ordering every test, just in case...",
    "Arguing with yourself over whether it’s sepsis or dehydration...",
    "Starting broad-spectrum antibiotics because of panic...",
    "Calling pharmacy to un-mess the order...",
    "Administering fluids until kidneys forgive us...",
    "Checking on the patient who 'doesn’t look good'...",
    "Reassessing life choices...",
    "Running on caffeine and cortisol...",
    "Searching for the last functioning stethoscope...",
    "Performing emotional CPR...",
    "Still waiting for coffee to reach steady-state levels...",
    "Correlating symptoms with lab findings...",
    "Integrating pathophysiologic mechanisms...",
    "Selecting first-line therapy...",
    "Calculating renal and hepatic dosing...",
    "Consulting Dr.Google...",
    "Reassuring yourself it’s not sepsis (it’s always sepsis)...",
    "Waiting for the troponin to drop so you can go home...",
    "Starting broad-spectrum antibiotics for vibes...",
    "Calculating fluids by pure emotional instinct...",
    "Debating whether this is a 20 mg or 40 mg problem...",
    "Refilling dopamine with stale coffee...",
    "Reassessing life choices in real time...",
    "Entering the 'hope it’s benign' stage of fatigue...",
    "Integrating knowledge and caffeine levels...",
    "Adjusting confidence interval (mostly downward)...",
    "Reassessing prior assumptions and imposter syndrome levels...",
    "Ordering every lab that sounds vaguely relevant...",
    "Interpreting imaging like it’s a Rorschach test...",
    "Distinguishing ‘normal variant' from 'career-ending miss'...",
    "Consulting with pharmacist before causing renal harm...",
    "Starting fluids and praying it’s the right kind...",
    "Administering Tylenol (the true panacea)...",
    "Pretending to understand vancomycin kinetics...",
    "Reviewing vital signs and existential dread...",
    "Running on adrenaline and protein bars...",
    "Adjusting circadian rhythm to 'hospital standard time'...",
    "Calculating time until next nap opportunity...",
    "Scrubbing in (mentally and spiritually)...",
    "Feeding into your anxieties...",
    "Establishing rapport, or trauma-bonding (still deciding)...",
    "Reassessing insight, judgment, and my own sanity...",
    "Translating 'I’m fine' into DSM-5 criteria...",
    "Diagnosing your burnout...",
    "Resuscitating your will to live...",
    "Attempting to restore work-life balance...",
    "Coding for motivation...", 
    "Charting your descent into madness...",
    "Performing risk assessment and existential reflection simultaneously...",
    "Converting weight to kilograms...",
    "Guessing Tylenol dose with the precision of NASA...",
    "Guessing last meal time with surgical precision...",
    "Performing CPR on your last nerve...",
    "Rechecking vitals and your will to continue...",
    "Whispering a prayer to the EKG gods...",
    "Wake up! None of this is real (just kidding)...", 
    "Is any of this real?...",
    "Doing cool AI stuff, you wouldn’t understand…",

]

class RandomProgressDialog:
    """A progress dialog that displays a random message"""
    
    def __init__(self, parent=None, messages=None):
        """
        Args:
            parent: Parent widget
            messages: List of messages to choose from
        """
        from aqt.qt import QDialog, QVBoxLayout, QLabel
        
        self.parent = parent
        self.messages = messages or PROGRESS_MESSAGES
        
        # Pick a random message
        self.message = random.choice(self.messages)
        
        # Create dialog
        self.dialog = QDialog(parent)
        self.dialog.setWindowTitle("AttendingAI")
        self.dialog.setMinimumWidth(350)
        self.dialog.setMinimumHeight(120)
        
        layout = QVBoxLayout(self.dialog)
        
        # Message label
        self.label = QLabel(self.message)
        self.label.setStyleSheet("""
            font-size: 12pt;
            padding: 20px;
            text-align: center;
            color: #ffffff;
        """)
        self.label.setAlignment(self._get_alignment())
        layout.addWidget(self.label)
        
        # Set modality
        try:
            from aqt.qt import Qt
            try:
                self.dialog.setWindowModality(Qt.WindowModality.WindowModal)
            except AttributeError:
                self.dialog.setWindowModality(Qt.WindowModal)
        except:
            pass
    
    def _get_alignment(self):
        """Get center alignment in a compatible way"""
        try:
            from aqt.qt import Qt
            try:
                return Qt.AlignmentFlag.AlignCenter
            except AttributeError:
                return Qt.AlignCenter
        except:
            return 4  # AlignCenter enum value
    
    def show(self):
        """Show the dialog"""
        self.dialog.show()
        
        # Force UI update
        from aqt.qt import QApplication
        QApplication.processEvents()
    
    def close(self):
        """Close the dialog"""
        try:
            self.dialog.close()
        except:
            pass


# Helper function for quick usage
def create_rotating_progress_dialog(parent=None, messages=None, interval=None):
    """
    Create and return a random progress dialog
    
    Args:
        parent: Parent widget
        messages: Optional list of custom messages
        interval: Ignored (for backwards compatibility)
        
    Returns:
        RandomProgressDialog instance
    """
    if messages is None:
        messages = PROGRESS_MESSAGES
    
    return RandomProgressDialog(parent, messages)