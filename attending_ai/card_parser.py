"""
Card Parser for AttendingAI - Task 1.3
Extracts and separates card content for improved grading consistency
FIXED: Corrected Anki Note field access (no .get() method)
"""

import re
from html import unescape
import logging

logger = logging.getLogger("AttendingAI.CardParser")

def strip_html(html_text, exclude_ui_elements=True):
    """
    Strip HTML tags and convert to plain text

    Args:
        html_text: HTML string
        exclude_ui_elements: If True, removes button/nav/input elements and
                            elements with UI-related classes (fixes M1 "Toggle Masks" bug)

    Returns:
        Plain text string
    """
    if not html_text:
        return ""

    try:
        from bs4 import BeautifulSoup
        soup = BeautifulSoup(html_text, "html.parser")

        # Remove script and style elements
        for script in soup(["script", "style"]):
            script.decompose()

        # M1 FIX: Remove UI elements that shouldn't be part of answer content
        # This prevents "Toggle Masks" button text from being captured as the answer
        if exclude_ui_elements:
            # Remove interactive UI element tags
            ui_tags = ["button", "nav", "input", "select", "textarea", "form"]
            for tag in ui_tags:
                for elem in soup(tag):
                    elem.decompose()

            # Remove elements with UI-related CSS classes
            # Common in image occlusion and interactive card templates
            ui_class_patterns = ["mask", "toggle", "button", "nav", "ui-", "control", "toolbar", "menu"]
            for elem in soup.find_all(True):
                elem_classes = elem.get("class", [])
                if elem_classes:
                    classes_str = " ".join(elem_classes).lower()
                    if any(pattern in classes_str for pattern in ui_class_patterns):
                        elem.decompose()

        # Get text and clean up whitespace
        text = soup.get_text(separator="\n")
        lines = (line.strip() for line in text.splitlines())
        text = "\n".join(line for line in lines if line)

        return unescape(text).strip()

    except ImportError:
        # Fallback: simple regex-based HTML stripping
        text = re.sub(r'<script[^>]*>.*?</script>', '', html_text, flags=re.DOTALL | re.IGNORECASE)
        text = re.sub(r'<style[^>]*>.*?</style>', '', html_text, flags=re.DOTALL | re.IGNORECASE)

        # M1 FIX: Also remove button tags in regex fallback
        if exclude_ui_elements:
            text = re.sub(r'<button[^>]*>.*?</button>', '', text, flags=re.DOTALL | re.IGNORECASE)
            text = re.sub(r'<nav[^>]*>.*?</nav>', '', text, flags=re.DOTALL | re.IGNORECASE)
            text = re.sub(r'<input[^>]*>', '', text, flags=re.IGNORECASE)

        text = re.sub(r'<[^>]+>', '', text)
        text = unescape(text)

        # Clean up whitespace
        lines = (line.strip() for line in text.splitlines())
        text = "\n".join(line for line in lines if line)

        return text.strip()


def detect_cloze_card(card):
    """
    Detect if card is a cloze card and identify which cloze is being tested
    
    Args:
        card: Anki card object
        
    Returns:
        dict: {
            'is_cloze': bool,
            'cloze_number': int or None (1, 2, 3, etc.),
            'note_type': str
        }
    """
    try:
        note = card.note()
        note_type = note.note_type()['name']
        is_cloze = 'cloze' in note_type.lower()
        
        cloze_number = None
        if is_cloze:
            # The card's ordinal tells us which cloze is being tested
            # Card ord is 0-indexed, so ord=0 means c1, ord=1 means c2, etc.
            cloze_number = card.ord + 1
        
        return {
            'is_cloze': is_cloze,
            'cloze_number': cloze_number,
            'note_type': note_type
        }
    except Exception as e:
        logger.error(f"Error detecting cloze: {e}")
        return {
            'is_cloze': False,
            'cloze_number': None,
            'note_type': 'Unknown'
        }


def extract_cloze_answer(text, cloze_number):
    """
    Extract the specific cloze answer from text
    
    Args:
        text: Text containing cloze deletions (e.g., "{{c1::answer1}} and {{c2::answer2}}")
        cloze_number: Which cloze to extract (1, 2, 3, etc.)
        
    Returns:
        str: The answer text for the specified cloze, or empty string if not found
    """
    if not text or not cloze_number:
        return ""
    
    # Pattern to match {{cN::answer}} or {{cN::answer::hint}}
    pattern = rf'\{{\{{c{cloze_number}::([^:}}]+)(?:::([^}}]+))?\}}\}}'
    
    matches = re.findall(pattern, text)
    
    if matches:
        # Return the answer part (first group), ignoring hint (second group)
        answers = [match[0].strip() for match in matches]
        return " / ".join(answers)  # Join multiple clozes with same number
    
    return ""


def get_note_field(note, field_name):
    """
    Safely get a field value from an Anki note

    Args:
        note: Anki Note object
        field_name: Name of the field

    Returns:
        Field value or empty string if not found
    """
    try:
        # Anki notes support 'in' operator and dict-style access
        if field_name in note:
            return note[field_name]
        return ""
    except (KeyError, AttributeError, TypeError) as e:
        logger.warning(f"Field '{field_name}' not accessible: {e}")
        return ""
    except Exception as e:
        logger.error(f"Unexpected error accessing field '{field_name}': {e}")
        return ""


def parse_card_content(card):
    """
    Parse card content to separate desired answer from extra context
    
    CRITICAL FOR TASK 1.3:
    - For cloze cards: Extract only the cloze answer being tested
    - Separate "extra notes" (context/teaching material) from the answer itself
    - This enables accurate grading based on what the card is ACTUALLY testing
    
    Args:
        card: Anki card object
        
    Returns:
        dict: {
            'question': str - The question text,
            'desired_answer': str - What the user should provide,
            'extra_context': str - Additional teaching/context (NOT for scoring),
            'is_cloze': bool,
            'cloze_number': int or None,
            'note_type': str
        }
    """
    try:
        note = card.note()
        cloze_info = detect_cloze_card(card)
        
        # Get question using compatibility layer
        from .compat import get_card_question, get_card_answer
        question_html = get_card_question(card)
        answer_html = get_card_answer(card)
        
        question = strip_html(question_html)
        
        # Parse based on card type
        if cloze_info['is_cloze']:
            # For cloze cards
            # The "Text" field contains the full text with all cloze deletions
            text_field = get_note_field(note, 'Text')
            if not text_field:
                text_field = get_note_field(note, 'Front')
            
            # Extract only the specific cloze being tested
            desired_answer = extract_cloze_answer(text_field, cloze_info['cloze_number'])
            
            # Everything else is extra context
            # Common fields: "Extra", "Back Extra", "Remarks", "Lecture Notes", etc.
            extra_context_parts = []
            
            for field_name in ['Extra', 'Back Extra', 'Remarks', 'Lecture Notes', 'Notes']:
                field_value = get_note_field(note, field_name)
                if field_value:
                    extra_context_parts.append(strip_html(field_value))
            
            extra_context = "\n\n".join(extra_context_parts)

            logger.debug(f"Cloze card detected (c{cloze_info['cloze_number']})")
            logger.debug(f"Desired answer: '{desired_answer[:100]}'")
            logger.debug(f"Extra context length: {len(extra_context)} chars")
            
        else:
            # For non-cloze cards (Basic, Basic-Reverse, etc.)
            # Use the standard answer field
            desired_answer = strip_html(answer_html)
            
            # Check for "Extra" field or similar for context
            extra_context_parts = []
            for field_name in ['Extra', 'Notes', 'Remarks']:
                field_value = get_note_field(note, field_name)
                if field_value:
                    extra_context_parts.append(strip_html(field_value))
            
            extra_context = "\n\n".join(extra_context_parts)

            logger.debug(f"Non-cloze card detected")
            logger.debug(f"Desired answer length: {len(desired_answer)} chars")
        
        return {
            'question': question,
            'desired_answer': desired_answer,
            'extra_context': extra_context,
            'is_cloze': cloze_info['is_cloze'],
            'cloze_number': cloze_info['cloze_number'],
            'note_type': cloze_info['note_type']
        }
        
    except Exception as e:
        logger.error(f"Error parsing card content: {e}", exc_info=True)
        # Fallback to basic parsing
        from .compat import get_card_question, get_card_answer
        return {
            'question': strip_html(get_card_question(card)),
            'desired_answer': strip_html(get_card_answer(card)),
            'extra_context': '',
            'is_cloze': False,
            'cloze_number': None,
            'note_type': 'Unknown'
        }


def format_context_for_llm(extra_context):
    """
    Format extra context for inclusion in LLM prompt
    
    Args:
        extra_context: String containing extra teaching material
        
    Returns:
        Formatted string for prompt, or empty if no context
    """
    if not extra_context or len(extra_context.strip()) < 5:
        return ""
    
    # Truncate if very long
    if len(extra_context) > 1500:
        extra_context = extra_context[:1500] + "..."
    
    return f"""
EXTRA TEACHING CONTEXT (for reference only, NOT for scoring):
{extra_context}

IMPORTANT: Use this context to inform teaching points and explanations, but DO NOT use it to calculate the score. The score should be based ONLY on how well the user's answer matches the desired answer above."""