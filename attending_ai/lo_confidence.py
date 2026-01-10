"""
Learning Objective Confidence System for AttendingAI - UPDATED (Task 1.2)
Calculates how well an answer aligns with learning objectives
"""

import json

def calculate_lo_confidence(score, matching_los, total_los, lo_explanation):
    """
    Calculate confidence score for LO alignment
    
    Args:
        score: Assessment score (0-5)
        matching_los: List of matched learning objectives
        total_los: Total number of LOs for the deck
        lo_explanation: Explanation of how answer aligns with LOs
    
    Returns:
        dict: {
            'confidence_score': float (0.0-1.0),
            'confidence_level': str ('High', 'Medium', 'Low', 'None'),
            'details': str (explanation)
        }
    """
    # Base confidence from assessment score
    score_confidence = score / 5.0
    
    # LO coverage factor (adjusted for Task 1.2 - fewer LOs is now expected)
    if total_los > 0:
        # Changed: Don't penalize for low coverage since we're now stricter about matching
        # Focus on quality over quantity
        coverage = min(len(matching_los) / 3.0, 1.0)  # Normalize to 3 LOs as ideal
    else:
        coverage = 0.0
    
    # Explanation quality factor (rough heuristic)
    explanation_quality = 0.0
    if lo_explanation:
        # Longer, more detailed explanations suggest better alignment
        word_count = len(lo_explanation.split())
        if word_count > 50:
            explanation_quality = 1.0
        elif word_count > 20:
            explanation_quality = 0.7
        elif word_count > 5:
            explanation_quality = 0.4
        else:
            explanation_quality = 0.1
    
    # Combined confidence (weighted)
    if not matching_los:
        # No LOs matched
        confidence_score = 0.0
        confidence_level = 'None'
        details = "No learning objectives matched to this answer."
    else:
        # Weighted combination: 60% score, 20% coverage, 20% explanation
        confidence_score = (
            score_confidence * 0.6 +
            coverage * 0.2 +
            explanation_quality * 0.2
        )
        
        # Determine confidence level
        if confidence_score >= 0.75:
            confidence_level = 'High'
            details = f"Strong alignment with {len(matching_los)} objective(s). Your answer demonstrates solid understanding."
        elif confidence_score >= 0.5:
            confidence_level = 'Medium'
            details = f"Moderate alignment with {len(matching_los)} objective(s). Consider reviewing related concepts."
        elif confidence_score >= 0.25:
            confidence_level = 'Low'
            details = f"Weak alignment with {len(matching_los)} objective(s). Review is recommended."
        else:
            confidence_level = 'Very Low'
            details = f"Minimal alignment with {len(matching_los)} objective(s). Significant review needed."
    
    return {
        'confidence_score': round(confidence_score, 2),
        'confidence_level': confidence_level,
        'details': details,
        'matched_count': len(matching_los),
        'total_los': total_los
    }

def get_enhanced_lo_matching(card_question, learning_objectives, call_llm_func):
    """
    Enhanced LO matching that also returns confidence information
    
    IMPROVEMENTS (Task 1.2):
    - Stricter prompt matching lo_matching.py improvements
    - Only returns high-confidence matches
    - Better semantic similarity emphasis
    
    Args:
        card_question: Question text from card
        learning_objectives: List of LO strings
        call_llm_func: Function to call LLM
    
    Returns:
        dict: Enhanced matching info with confidence
    """
    if not learning_objectives or not card_question:
        return {
            "matching_los": [],
            "explanation": "",
            "confidence": {
                'confidence_score': 0.0,
                'confidence_level': 'None',
                'details': 'No learning objectives available.'
            }
        }
    
    # Format LOs for the prompt
    los_text = "\n".join(f"{i+1}. {lo}" for i, lo in enumerate(learning_objectives))
    
    # IMPROVED PROMPT (Task 1.2): Much stricter matching criteria
    prompt = f"""You are a strict learning objective matcher. Identify ONLY the learning objectives that are DIRECTLY and SEMANTICALLY relevant to this specific card question.

CARD QUESTION:
{card_question}

LEARNING OBJECTIVES:
{los_text}

Respond with ONLY a JSON object:
{{
  "matching_lo_indices": [<list of 0-indexed LO numbers>],
  "relevance_explanation": "<1-2 sentence explanation of SPECIFIC semantic overlap>",
  "confidence": "<High/Medium/Low - overall confidence in matches>",
  "reasoning": "<brief explanation of confidence level>",
  "confidence_per_lo": {{"<index>": "<High/Medium/Low>"}}
}}

CRITICAL RULES:
1. Match based on SEMANTIC SIMILARITY, not just shared keywords
2. Only return LOs where you have HIGH or MEDIUM confidence
3. Typical result: 0-3 LOs (returning 0 is better than returning irrelevant ones)
4. Prioritize LOs that SPECIFICALLY address the question's core concept
5. Keyword overlap ≠ semantic relevance

CONFIDENCE LEVELS:
- High: LO directly addresses the question's core concept (>90% semantic overlap)
- Medium: LO is related to the concept being tested (50-90% semantic overlap)
- Low: LO shares keywords/domain but tests different concept (<50% overlap)
→ ONLY return High and Medium confidence matches

Return ONLY valid JSON."""
    
    messages = [
        {"role": "system", "content": "You are a strict learning outcomes analyzer with confidence assessment. Prioritize precision over recall."},
        {"role": "user", "content": prompt}
    ]
    
    try:
        response = call_llm_func(messages)
        result = json.loads(response)
        
        # Extract data
        indices = result.get("matching_lo_indices", [])
        explanation = result.get("relevance_explanation", "")
        llm_confidence = result.get("confidence", "Medium")
        reasoning = result.get("reasoning", "")
        confidence_per_lo = result.get("confidence_per_lo", {})
        
        # STRICT FILTERING (Task 1.2): Only keep High and Medium confidence matches
        filtered_indices = []
        for idx in indices:
            if isinstance(idx, int) and 0 <= idx < len(learning_objectives):
                confidence = confidence_per_lo.get(str(idx), "Low")
                if confidence in ["High", "Medium"]:
                    filtered_indices.append(idx)
                else:
                    print(f"[Enhanced LO Matching] Filtered out LO index {idx} (confidence: {confidence})")
        
        # Validate indices and get matching LOs
        matching_los = [learning_objectives[idx] for idx in filtered_indices]
        
        # Build confidence info
        confidence_info = {
            'confidence_level': llm_confidence,
            'details': reasoning if reasoning else explanation,
            'matched_count': len(matching_los),
            'total_los': len(learning_objectives)
        }
        
        # Calculate numeric confidence score
        if llm_confidence == 'High':
            confidence_info['confidence_score'] = 0.85
        elif llm_confidence == 'Medium':
            confidence_info['confidence_score'] = 0.60
        elif llm_confidence == 'Low':
            confidence_info['confidence_score'] = 0.35
        else:
            confidence_info['confidence_score'] = 0.50
        
        # Debugging: Warn if too many matches
        if len(matching_los) > 5:
            print(f"[Enhanced LO Matching] WARNING: {len(matching_los)} LOs matched (may indicate over-matching)")
        
        return {
            "matching_los": matching_los,
            "explanation": explanation,
            "confidence": confidence_info
        }
        
    except Exception as e:
        print(f"[Enhanced LO Matching] Error: {e}")
        return {
            "matching_los": [],
            "explanation": "",
            "confidence": {
                'confidence_score': 0.0,
                'confidence_level': 'Unknown',
                'details': f'Error calculating confidence: {str(e)}'
            }
        }

def format_lo_confidence_display(matching_los, confidence_info, explanation):
    """
    Format LO confidence information for display in feedback
    
    Args:
        matching_los: List of matched LO strings
        confidence_info: Confidence dict from calculate_lo_confidence
        explanation: Explanation text
    
    Returns:
        Formatted string for display
    """
    if not matching_los:
        return ""

    lines = []

    # Add clear visual separator to distinguish from grade
    lines.append("\n" + "─" * 60)
    lines.append("📚 LEARNING OBJECTIVE ALIGNMENT (Separate from Grade)")
    lines.append("─" * 60)
    lines.append("\nMatched Course Objectives:")

    for lo in matching_los:
        lines.append(f"  • {lo}")

    # Add confidence indicator
    confidence_level = confidence_info.get('confidence_level', 'Unknown')
    confidence_score = confidence_info.get('confidence_score', 0.0)

    # Visual indicator
    if confidence_level == 'High':
        indicator = "🟢 High Confidence"
    elif confidence_level == 'Medium':
        indicator = "🟡 Medium Confidence"
    elif confidence_level == 'Low':
        indicator = "🟠 Low Confidence"
    elif confidence_level == 'Very Low':
        indicator = "🔴 Very Low Confidence"
    else:
        indicator = "⚪ Unknown Confidence"

    lines.append(f"\n  Objective Alignment: {indicator} ({confidence_score:.0%})")

    # Add details
    details = confidence_info.get('details', '')
    if details:
        lines.append(f"  {details}")

    # Add explanation if available
    if explanation:
        lines.append(f"\n  How this aligns: {explanation}")

    # Add clarification note
    lines.append("\n  ℹ️  Note: This measures how well your answer aligns with course")
    lines.append("     objectives. It is NOT your grade - your grade is shown above.")

    return "\n".join(lines)