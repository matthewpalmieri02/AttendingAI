"""
Assessment history logging for cards

This module provides a simple interface to retrieve card assessment history
for use in grading prompts. It wraps the analytics module to provide
backward compatibility with the expected data format.
"""

def get_card_history(card_id, limit=3):
    """
    Get recent assessment history for a card

    Args:
        card_id (int): The card ID to retrieve history for
        limit (int): Maximum number of assessments to retrieve (default: 3)

    Returns:
        list of tuples: List of (score, verdict) tuples from most recent to oldest
        Returns empty list if no history or on error

    Example:
        >>> history = get_card_history(1234567890, limit=3)
        >>> history
        [(4, 'Good answer with minor gaps'), (3, 'Partially correct'), (5, 'Perfect')]
    """
    try:
        from .analytics import get_card_assessment_history

        # Get full assessment history from analytics
        assessments = get_card_assessment_history(card_id, limit=limit)

        if not assessments:
            return []

        # Convert to (score, verdict) tuples format expected by grader
        history = []
        for assessment in assessments:
            score = assessment.get('score', 0)
            verdict = assessment.get('verdict', 'No verdict available')
            history.append((score, verdict))

        return history

    except ImportError as e:
        print(f"[AssessmentLog] Could not import analytics module: {e}")
        return []
    except Exception as e:
        print(f"[AssessmentLog] Error retrieving card history: {e}")
        return []
