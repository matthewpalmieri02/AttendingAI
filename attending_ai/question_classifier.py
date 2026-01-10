"""
Question type classifier for adaptive rubric grading
SESSION 1.5.1 - CRITICAL FIX: Added missing list patterns

Detects 8 question types for medical school flashcards:
1. Factual Recall
2. Mechanism/Process
3. Calculation
4. List/Enumeration
5. Comparison
6. Clinical Reasoning
7. Differential Diagnosis
8. Interpretation

Detection is FAST (0ms) using regex/keyword matching.
LLM can override if heuristic is wrong (folded into grading prompt).
"""

import re
from typing import Dict, List, Tuple

# Question type constants
FACTUAL_RECALL = "factual_recall"
MECHANISM_PROCESS = "mechanism_process"
CALCULATION = "calculation"
LIST_ENUM = "list_enumeration"
COMPARISON = "comparison"
CLINICAL_REASONING = "clinical_reasoning"
DIFFERENTIAL_DX = "differential_diagnosis"
INTERPRETATION = "interpretation"

def classify_question(question_text: str, answer_text: str = "") -> Tuple[str, float]:
    """
    Classify question type using fast heuristic rules
    
    Args:
        question_text: The flashcard question
        answer_text: The expected answer (optional, improves accuracy)
    
    Returns:
        (question_type, confidence): Type string and confidence (0.0-1.0)
    
    Examples:
        >>> classify_question("What are the 5 causes of hypercalcemia?")
        ('list_enumeration', 0.9)
        
        >>> classify_question("Calculate the anion gap given...")
        ('calculation', 0.95)
    """
    if not question_text:
        return FACTUAL_RECALL, 0.5  # Default fallback
    
    q_lower = question_text.lower()
    a_lower = answer_text.lower() if answer_text else ""
    
    # Priority order matters - more specific types first
    
    # 1. CALCULATION (highest priority - very distinctive)
    calc_indicators = [
        r'\bcalculate\b', r'\bcompute\b', r'\bsolve for\b',
        r'\bhow many\b.*\b(mg|ml|units|mmol|meq)\b',
        r'\bdose\b', r'\bdosage\b', r'\bgfr\b',
        r'\b\d+.*\+.*\d+\b',  # Contains arithmetic
        r'\bformula\b.*\bfor\b',
        r'given.*calculate', r'what is the.*\(in (mg|ml|units)\)'
    ]
    if any(re.search(pattern, q_lower) for pattern in calc_indicators):
        return CALCULATION, 0.95
    
    # 2. DIFFERENTIAL DIAGNOSIS
    ddx_indicators = [
        r'\bddx\b', r'\bdifferential\b.*\bdiagnosis\b',
        r'\bdifferentials\b', r'\bpossible diagnoses\b',
        r'\bwhat.*causing\b.*\bsymptoms\b',
        r'\bcauses of\b.*\b(chest pain|fever|headache|dyspnea)\b',
        r'\bdiagnostic possibilities\b'
    ]
    if any(re.search(pattern, q_lower) for pattern in ddx_indicators):
        return DIFFERENTIAL_DX, 0.9
    
    # 3. CLINICAL REASONING (next step, management, treatment)
    clinical_indicators = [
        r'\bnext.*step\b', r'\bmost appropriate\b',
        r'\bfirst.*step\b', r'\binitial.*management\b',
        r'\btreatment\b', r'\bmanagement\b',
        r'\bbest.*action\b', r'\bwhat.*should.*do\b',
        r'\bemergency\b', r'\bacute\b.*\bsetting\b',
        r'\bpatient presents\b', r'\bcase\b.*\bscenario\b'
    ]
    if any(re.search(pattern, q_lower) for pattern in clinical_indicators):
        return CLINICAL_REASONING, 0.85
    
    # 4. INTERPRETATION (read, interpret, identify from image/data)
    interp_indicators = [
        r'\binterpret\b', r'\bread\b.*\b(ecg|ekg|xray|ct|mri)\b',
        r'\bidentify\b.*\b(on|from)\b.*\b(image|scan|film)\b',
        r'\bwhat.*see\b.*\b(on|in)\b.*\b(image|radiograph)\b',
        r'\bfindings\b.*\b(on|from)\b',
        r'\blab results show\b', r'\binterpret.*values\b'
    ]
    if any(re.search(pattern, q_lower) for pattern in interp_indicators):
        return INTERPRETATION, 0.85
    
    # 5. COMPARISON (compare, contrast, difference, vs)
    comparison_indicators = [
        r'\bcompare\b', r'\bcontrast\b',
        r'\bdifference.*between\b', r'\bversus\b', r'\bvs\.?\b',
        r'\bhow.*differ\b', r'\bdistinguish\b',
        r'\btype\s+\d+\s+(vs|versus)\s+type\s+\d+\b'
    ]
    if any(re.search(pattern, q_lower) for pattern in comparison_indicators):
        return COMPARISON, 0.9
    
    # 6. LIST/ENUMERATION (SESSION 1.5.1 FIX - EXPANDED PATTERNS)
    list_indicators = [
        # Original patterns
        r'\blist\b', r'\bname\b.*\b\d+\b', r'\benumerate\b',
        r'\b\d+\s+(causes|types|categories|stages|phases|steps)\b',
        r'\bwhat are the\b.*\b(causes|types|features|signs|symptoms)\b',
        r'\b(5|four|five|six|seven)\s+(causes|reasons|types)\b',
        # NEW PATTERNS (Session 1.5.1) - These were missing!
        r'\binclude.*following\b',  # "include the following substrates"
        r'\bfollowing\s+(are|include)\b',  # "following are" or "following include"
        r'\bsubstrates\s+include\b',  # "substrates include"
        r'\binclude.*\bsubstrates\b',  # "include substrates"
        r'\bthe following\b.*\b(substrates|items|features|causes|types)\b',  # "the following X"
        r'\bfollowing\b.*\b(substrates|items|features|causes|types)\b',  # "following X"
    ]
    # Also check if answer contains numbered list or slash-separated items
    has_numbered_list = bool(re.search(r'^\d+[\.\)]\s', a_lower, re.MULTILINE))
    has_slash_separated = bool(re.search(r'\w+\s*/\s*\w+', a_lower))  # "A / B / C"
    
    if any(re.search(pattern, q_lower) for pattern in list_indicators) or has_numbered_list or has_slash_separated:
        return LIST_ENUM, 0.9  # Higher confidence now
    
    # 7. MECHANISM/PROCESS (explain, describe mechanism/pathway/process)
    mechanism_indicators = [
        r'\bexplain\b.*\b(mechanism|process|pathway)\b',
        r'\bhow does\b', r'\bdescribe.*how\b',
        r'\bmechanism of action\b', r'\bpathophysiology\b',
        r'\bprocess of\b', r'\bsequence of\b',
        r'\bsteps in\b', r'\bpathway\b'
    ]
    if any(re.search(pattern, q_lower) for pattern in mechanism_indicators):
        return MECHANISM_PROCESS, 0.85
    
    # 8. FACTUAL RECALL (default - name, define, what is)
    # This is the fallback category
    factual_indicators = [
        r'^what is\b', r'^define\b', r'^name\b',
        r'\bwhat.*called\b', r'\bwhich\b.*\bis\b',
        r'\btrue or false\b', r'\bcorrect\b.*\bstatement\b'
    ]
    if any(re.search(pattern, q_lower) for pattern in factual_indicators):
        return FACTUAL_RECALL, 0.8
    
    # Default fallback with lower confidence
    return FACTUAL_RECALL, 0.6


def get_question_type_description(question_type: str) -> str:
    """Get human-readable description of question type"""
    descriptions = {
        FACTUAL_RECALL: "Factual Recall",
        MECHANISM_PROCESS: "Mechanism/Process Explanation",
        CALCULATION: "Calculation/Quantitative",
        LIST_ENUM: "List/Enumeration",
        COMPARISON: "Comparison/Contrast",
        CLINICAL_REASONING: "Clinical Reasoning",
        DIFFERENTIAL_DX: "Differential Diagnosis",
        INTERPRETATION: "Interpretation/Analysis"
    }
    return descriptions.get(question_type, "Unknown")


def get_all_question_types() -> List[str]:
    """Get list of all supported question types"""
    return [
        FACTUAL_RECALL,
        MECHANISM_PROCESS,
        CALCULATION,
        LIST_ENUM,
        COMPARISON,
        CLINICAL_REASONING,
        DIFFERENTIAL_DX,
        INTERPRETATION
    ]


# Example usage and testing
if __name__ == "__main__":
    test_questions = [
        "What are the 5 causes of hypercalcemia?",
        "Calculate the anion gap given Na=140, Cl=100, HCO3=24",
        "Explain the mechanism of action of ACE inhibitors",
        "Compare Type 1 vs Type 2 diabetes mellitus",
        "What is the next best step for a patient with chest pain?",
        "Interpret this ECG showing ST elevation in leads II, III, aVF",
        "List the differential diagnosis for acute dyspnea",
        "What is the capital of France?",  # Should be factual recall
        "Non-microsomal oxidation reactions include the following substrates...",  # NEW TEST
    ]
    
    print("Question Classifier Test Results:")
    print("=" * 80)
    for q in test_questions:
        q_type, confidence = classify_question(q)
        desc = get_question_type_description(q_type)
        print(f"\nQ: {q[:60]}...")
        print(f"Type: {desc} (confidence: {confidence:.2f})")