"""
Adaptive rubric templates for different question types
SESSION 1 - Item 3: Type-specific grading guidance

Each question type gets specialized grading criteria that emphasize
what matters most for that type of question.
"""

from typing import Dict

# Import question type constants (handle both relative and absolute imports)
try:
    from .question_classifier import (
        FACTUAL_RECALL, MECHANISM_PROCESS, CALCULATION, LIST_ENUM,
        COMPARISON, CLINICAL_REASONING, DIFFERENTIAL_DX, INTERPRETATION
    )
except ImportError:
    # Fallback for standalone testing
    from question_classifier import (
        FACTUAL_RECALL, MECHANISM_PROCESS, CALCULATION, LIST_ENUM,
        COMPARISON, CLINICAL_REASONING, DIFFERENTIAL_DX, INTERPRETATION
    )


def get_adaptive_rubric(question_type: str, confidence: float = 0.8) -> str:
    """
    Get type-specific rubric guidance
    
    Args:
        question_type: One of the question type constants
        confidence: Confidence in the classification (0.0-1.0)
    
    Returns:
        Rubric guidance string to inject into grading prompt
    """
    templates = {
        FACTUAL_RECALL: _factual_recall_rubric(),
        MECHANISM_PROCESS: _mechanism_process_rubric(),
        CALCULATION: _calculation_rubric(),
        LIST_ENUM: _list_enum_rubric(),
        COMPARISON: _comparison_rubric(),
        CLINICAL_REASONING: _clinical_reasoning_rubric(),
        DIFFERENTIAL_DX: _differential_dx_rubric(),
        INTERPRETATION: _interpretation_rubric()
    }
    
    rubric = templates.get(question_type, templates[FACTUAL_RECALL])
    
    # Add classifier confidence note if low
    confidence_note = ""
    if confidence < 0.7:
        confidence_note = f"\n(Note: Question type classification has moderate confidence ({confidence:.2f}). Use your judgment if this rubric doesn't fit.)"
    
    return rubric + confidence_note


def _factual_recall_rubric() -> str:
    """Rubric for factual recall questions"""
    return """
FORMAT RULES (Apply to ALL answers):
- Ignore: order, grammar, capitalization, punctuation, spelling
- Compare: content/concepts only
- Extra context is optional information, NOT required
- Format differences are NOT incorrectness - they're presentation differences
- Deck context/LOs are for teaching only, NOT scoring
- Evaluate only this specific question, not broader knowledge
- If student answer expresses same facts as desired answer → Score 5/5 (ignore wording differences)

ADAPTIVE RUBRIC: FACTUAL RECALL
This question tests memorization of specific facts, terms, or concepts.

Grading Emphasis:
- **Accuracy**: Is the core fact correct?
- **Completeness**: Did they include all key components?
- **Precision**: Are technical terms used correctly?

Partial Credit Guidelines:
- 5: Complete and precise
- 4: Correct but missing minor details
- 3: Correct concept but imprecise terminology
- 2: Partially correct, missing key components
- 1: Mostly wrong or vague
- 0: Completely wrong or off-topic

Be generous - core concept right but wording differs should score well.
"""


def _mechanism_process_rubric() -> str:
    """Rubric for mechanism/process questions"""
    return """
FORMAT RULES (Apply to ALL answers):
- Ignore: order, grammar, capitalization, punctuation, spelling
- Compare: content/concepts only
- Extra context is optional information, NOT required
- Format differences are NOT incorrectness - they're presentation differences
- Deck context/LOs are for teaching only, NOT scoring
- Evaluate only this specific question, not broader knowledge
- If student answer expresses same facts as desired answer → Score 5/5 (ignore wording differences)

ADAPTIVE RUBRIC: MECHANISM/PROCESS EXPLANATION
This question requires explaining HOW or WHY something works.

Grading Emphasis:
- **Logical Flow**: Are steps in correct sequence?
- **Causal Links**: Are cause-effect relationships clear?
- **Completeness**: All major steps included?
- **Conceptual Accuracy**: Core mechanism correct?

Partial Credit Guidelines:
- 5: Complete process with clear causal links
- 4: Good flow, minor steps missing
- 3: Key steps present but sequence/links unclear
- 2: Some correct elements, major gaps in logic
- 1: Fundamental misunderstanding of mechanism
- 0: Completely wrong or incoherent

Prioritize understanding over wording - score well if they grasp the concept.
"""


def _calculation_rubric() -> str:
    """Rubric for calculation questions"""
    return """
FORMAT RULES (Apply to ALL answers):
- Ignore: order, grammar, capitalization, punctuation, spelling
- Compare: content/concepts only
- Extra context is optional information, NOT required
- Format differences are NOT incorrectness - they're presentation differences
- Deck context/LOs are for teaching only, NOT scoring
- Evaluate only this specific question, not broader knowledge
- If student answer expresses same facts as desired answer → Score 5/5 (ignore wording differences)

ADAPTIVE RUBRIC: CALCULATION/QUANTITATIVE
This question requires mathematical computation.

Grading Emphasis (in order of importance):
1. **Final Answer**: Is the numeric result correct?
2. **Units**: Are units specified and correct?
3. **Safety**: Is the answer clinically safe?
4. **Method**: Was the right formula/approach used?

Partial Credit Guidelines:
- 5: Correct answer with units
- 4: Correct answer, missing/wrong units
- 3: Right method, minor calculation error
- 2: Right approach, significant calculation error
- 1: Wrong method or dangerous value
- 0: Completely wrong or off-topic

⚠️ CRITICAL: Flag ANY answer that could be clinically dangerous (e.g., 10x overdose).
Be strict on calculations - near-misses can harm patients.
"""


def _list_enum_rubric() -> str:
    """Rubric for list/enumeration questions"""
    return """
FORMAT RULES (Apply to ALL answers):
- Ignore: order, grammar, capitalization, punctuation, spelling
- Compare: content/concepts only
- Extra context is optional information, NOT required
- Format differences are NOT incorrectness - they're presentation differences
- Deck context/LOs are for teaching only, NOT scoring
- Evaluate only this specific question, not broader knowledge
- If student answer expresses same facts as desired answer → Score 5/5 (ignore wording differences)

ADAPTIVE RUBRIC: LIST/ENUMERATION
This question asks for multiple items (causes, types, components, features, etc.).

Process:
1. Extract items from both answers (ignore formatting)
2. Compare items semantically (not text-matching)
3. If student has all items → SCORE = 5/5

Example - These are ALL 5/5:
  Desired: "1) Actin 2) Tropomyosin 3) Troponin"
  Student: "Troponin, Tropomyosin, and Actin"
  → SCORE: 5/5 (all items present, different order OK)

Partial Credit (proportional):
- 5: All items (≥90%)
- 4: Most items (70-89%)
- 3: Majority (50-69%)
- 2: Some (30-49%)
- 1: Few (<30%)
- 0: None

Focus on completeness, not format/order/grammar.
"""

def _comparison_rubric() -> str:
    """Rubric for comparison questions"""
    return """
FORMAT RULES (Apply to ALL answers):
- Ignore: order, grammar, capitalization, punctuation, spelling
- Compare: content/concepts only
- Extra context is optional information, NOT required
- Format differences are NOT incorrectness - they're presentation differences
- Deck context/LOs are for teaching only, NOT scoring
- Evaluate only this specific question, not broader knowledge
- If student answer expresses same facts as desired answer → Score 5/5 (ignore wording differences)

ADAPTIVE RUBRIC: COMPARISON/CONTRAST
This question asks to compare or contrast two or more things.

Grading Emphasis:
- **Key Differences**: Core distinguishing features identified?
- **Parallelism**: Both/all items addressed equally?
- **Accuracy**: Are contrasts correct?
- **Clinical Relevance**: Most important differences mentioned?

Partial Credit Guidelines:
- 5: Clear, accurate comparison of all key differences
- 4: Good comparison, minor differences missed
- 3: Some key differences, but incomplete
- 2: Vague or partially incorrect contrasts
- 1: Mostly confused or wrong
- 0: Completely wrong or off-topic

Award points for correct differences, even if not perfectly worded.
"""


def _clinical_reasoning_rubric() -> str:
    """Rubric for clinical reasoning questions"""
    return """
FORMAT RULES (Apply to ALL answers):
- Ignore: order, grammar, capitalization, punctuation, spelling
- Compare: content/concepts only
- Extra context is optional information, NOT required
- Format differences are NOT incorrectness - they're presentation differences
- Deck context/LOs are for teaching only, NOT scoring
- Evaluate only this specific question, not broader knowledge
- If student answer expresses same facts as desired answer → Score 5/5 (ignore wording differences)

ADAPTIVE RUBRIC: CLINICAL REASONING
This question tests clinical judgment, next steps, or management decisions.

Grading Emphasis (CRITICAL - patient safety matters):
1. **Safety First**: Would this harm the patient?
2. **Appropriateness**: Is this the right next step?
3. **Urgency**: Did they prioritize correctly?
4. **Justification**: Is reasoning sound?

Partial Credit Guidelines:
- 5: Correct next step, appropriate urgency, safe
- 4: Correct step but could prioritize better
- 3: Reasonable but not optimal choice
- 2: Suboptimal, could delay care
- 1: Dangerous or seriously incorrect
- 0: Would likely harm patient

Flag anything unsafe - patient safety is paramount.
"""


def _differential_dx_rubric() -> str:
    """Rubric for differential diagnosis questions"""
    return """
FORMAT RULES (Apply to ALL answers):
- Ignore: order, grammar, capitalization, punctuation, spelling
- Compare: content/concepts only
- Extra context is optional information, NOT required
- Format differences are NOT incorrectness - they're presentation differences
- Deck context/LOs are for teaching only, NOT scoring
- Evaluate only this specific question, not broader knowledge
- If student answer expresses same facts as desired answer → Score 5/5 (ignore wording differences)

ADAPTIVE RUBRIC: DIFFERENTIAL DIAGNOSIS
This question asks for possible diagnoses given symptoms/findings.

Grading Emphasis:
1. **Must-Not-Miss**: Life-threatening diagnoses included?
2. **Most Likely**: Common diagnoses mentioned?
3. **Breadth**: Reasonable differential coverage?
4. **Accuracy**: Are diagnoses plausible?

Partial Credit Guidelines:
- 5: Comprehensive, includes must-not-miss + likely diagnoses
- 4: Good differential, minor must-not-miss omission
- 3: Reasonable list but missing key diagnoses
- 2: Limited differential, major gaps
- 1: Mostly implausible or missed critical diagnoses
- 0: Completely wrong or off-topic

Flag missing life-threatening diagnoses - prioritize must-not-miss over rare zebras.
"""


def _interpretation_rubric() -> str:
    """Rubric for interpretation questions"""
    return """
FORMAT RULES (Apply to ALL answers):
- Ignore: order, grammar, capitalization, punctuation, spelling
- Compare: content/concepts only
- Extra context is optional information, NOT required
- Format differences are NOT incorrectness - they're presentation differences
- Deck context/LOs are for teaching only, NOT scoring
- Evaluate only this specific question, not broader knowledge
- If student answer expresses same facts as desired answer → Score 5/5 (ignore wording differences)

ADAPTIVE RUBRIC: INTERPRETATION/ANALYSIS
This question asks to interpret data, images, or findings.

Grading Emphasis:
- **Key Findings**: Most important abnormalities identified?
- **Accuracy**: Are interpretations correct?
- **Clinical Significance**: Did they explain what it means?
- **Systematic Approach**: Thorough vs haphazard?

Partial Credit Guidelines:
- 5: All key findings correctly interpreted
- 4: Main findings correct, minor details missed
- 3: Some findings identified, incomplete
- 2: Partially correct, significant omissions
- 1: Mostly wrong interpretation
- 0: Completely wrong or off-topic

Prioritize critical findings over minor details - score ≥4 if key abnormality correct.
"""


def get_all_rubric_templates() -> Dict[str, str]:
    """Get all rubric templates for testing/debugging"""
    return {
        FACTUAL_RECALL: _factual_recall_rubric(),
        MECHANISM_PROCESS: _mechanism_process_rubric(),
        CALCULATION: _calculation_rubric(),
        LIST_ENUM: _list_enum_rubric(),
        COMPARISON: _comparison_rubric(),
        CLINICAL_REASONING: _clinical_reasoning_rubric(),
        DIFFERENTIAL_DX: _differential_dx_rubric(),
        INTERPRETATION: _interpretation_rubric()
    }


# Example usage
if __name__ == "__main__":
    try:
        from .question_classifier import classify_question, get_question_type_description
    except ImportError:
        from question_classifier import classify_question, get_question_type_description
    
    test_q = "What are the 5 causes of hypercalcemia?"
    q_type, conf = classify_question(test_q)
    
    print(f"Question: {test_q}")
    print(f"Type: {get_question_type_description(q_type)} (confidence: {conf:.2f})")
    print("\nAdaptive Rubric:")
    print(get_adaptive_rubric(q_type, conf))