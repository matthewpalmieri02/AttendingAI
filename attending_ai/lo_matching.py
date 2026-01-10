"""
Learning Objective matching with LLM - IMPROVED VERSION (Task 1.2)
Identifies which learning objectives are relevant to a card with strict semantic matching
"""

import json
import re

STOPWORDS = {
    "the", "and", "or", "but", "for", "with", "from", "that", "this", "these", "those",
    "into", "onto", "about", "above", "below", "over", "under", "again", "further",
    "then", "once", "here", "there", "when", "where", "why", "how", "all", "any",
    "both", "each", "few", "more", "most", "other", "some", "such", "no", "nor",
    "not", "only", "own", "same", "so", "than", "too", "very", "can", "will", "just"
}


def _clean_text(text: str) -> str:
    """Remove control characters and strip whitespace without truncating content."""
    if not isinstance(text, str):
        return ""
    # Remove control chars (keep full content otherwise)
    cleaned = re.sub(r"[\x00-\x1f\x7f]", " ", text)
    return cleaned.strip()


def _tokenize(text: str):
    """Tokenize to lowercase words (>=3 chars) without stopwords."""
    if not text:
        return []
    tokens = re.findall(r"\b\w{3,}\b", text.lower())
    return [t for t in tokens if t not in STOPWORDS]


def _fallback_match(card_question, learning_objectives, desired_answer=None, max_matches=2, min_score=0.2):
    """Heuristic fallback LO matcher using token overlap."""
    qa_text = " ".join(part for part in [card_question, desired_answer] if part)
    q_tokens = set(_tokenize(qa_text))
    if not q_tokens:
        return {"matching_los": [], "explanation": ""}

    scored = []
    for lo in learning_objectives:
        lo_tokens = set(_tokenize(lo))
        if not lo_tokens:
            continue
        overlap = q_tokens & lo_tokens
        score = len(overlap) / max(len(lo_tokens), 1)
        if score >= min_score:
            scored.append((score, lo, overlap))

    scored.sort(key=lambda x: x[0], reverse=True)
    top = scored[:max_matches]
    if not top:
        return {"matching_los": [], "explanation": ""}

    matching = [lo for _, lo, _ in top]
    details = "; ".join(
        f"Matched tokens: {', '.join(sorted(list(overlap)))}"
        for _, _, overlap in top if overlap
    )
    explanation = "Fallback keyword/semantic match based on overlap. " + (details if details else "")
    return {"matching_los": matching, "explanation": explanation}


def get_lo_matcher_prompt(card_question, learning_objectives, desired_answer=None):
    """
    Create a strict prompt that identifies relevant LOs for a card
    
    IMPROVEMENTS (Task 1.2):
    - Emphasizes SEMANTIC similarity over keyword matching
    - Adds confidence threshold requirement
    - Provides explicit examples of good vs bad matches
    - Makes it clear that 0 matches is better than irrelevant matches
    
    Args:
        card_question: The question text from the card
        learning_objectives: List of learning objective strings
        desired_answer: The target/official answer for the card
        
    Returns:
        Prompt string for LLM
    """
    if not learning_objectives:
        return None
    
    desired_answer_clean = _clean_text(desired_answer) if desired_answer else ""
    los_text = "\n".join(f"{i}. {lo}" for i, lo in enumerate(learning_objectives))
    
    prompt = f"""You are a strict learning objective matcher. Identify ONLY the learning objectives that are DIRECTLY and SEMANTICALLY relevant to this specific card question AND desired answer.

CARD QUESTION:
{card_question}

DESIRED ANSWER (for alignment):
{desired_answer_clean or "[Not provided]"}

LEARNING OBJECTIVES:
{los_text}

Respond with ONLY a JSON object:
{{
  "matching_lo_indices": [<list of 0-indexed LO numbers>],
  "relevance_explanation": "<1-2 sentence explanation of SPECIFIC semantic overlap>",
  "confidence_per_lo": {{"<index>": "<High/Medium/Low>"}}
}}

CRITICAL MATCHING RULES:
1. **HIGH CONFIDENCE ONLY**: Only return LOs where you have HIGH confidence of direct semantic relevance
2. **SEMANTIC SIMILARITY**: Match based on meaning/concepts, NOT just shared keywords
3. **SPECIFIC > GENERAL**: Prioritize LOs that specifically address the question's core concept
4. **BE STRICT**: Return 0-3 LOs typically. Returning 0 is BETTER than returning irrelevant LOs
5. **DIRECT RELEVANCE**: The LO must directly relate to what the question is testing AND align with the desired answer
6. **IF UNSURE, RETURN []**: Do NOT guess. If no LO clearly aligns, return an empty list.

EXAMPLES OF GOOD MATCHES:
- Question: "Define randomization in clinical trials"
  → Match: "Understand methods to reduce selection bias in study design" ✓ (direct semantic overlap)
  → Match: "Explain randomization techniques and their purposes" ✓ (exactly what question asks)
  
EXAMPLES OF BAD MATCHES (DO NOT DO THIS):
- Question: "Define randomization in clinical trials"
  → DON'T Match: "Understand statistical significance" ✗ (keyword 'statistical' present but not semantically relevant)
  → DON'T Match: "Analyze clinical trial outcomes" ✗ (shares 'clinical trial' but tests different concept)
  → DON'T Match: "Describe patient recruitment strategies" ✗ (related domain but different focus)

KEYWORD MATCHING IS NOT ENOUGH:
- Shared medical terminology does NOT equal semantic relevance
- "Study design" appearing in both the question and LO does NOT mean they match
- Focus on whether the LO addresses the SPECIFIC CONCEPT being tested

CONFIDENCE THRESHOLD:
- High: LO directly addresses the question's core concept (>90% overlap)
- Medium: LO is related but not the primary focus (50-90% overlap)
- Low: LO shares domain/keywords but tests different concept (<50% overlap)
→ **ONLY return High and occasionally Medium confidence matches**

OUTPUT REQUIREMENTS:
- matching_lo_indices: Array of 0-indexed integers (empty array [] if no high-confidence matches)
- relevance_explanation: Explain WHY each LO matches (be specific about semantic overlap)
- confidence_per_lo: Dict mapping each returned index to confidence level
- Return ONLY valid JSON, no other text

REMEMBER: It is BETTER to return [] than to return loosely related LOs!"""
    
    return prompt

def match_learning_objectives(card_question, learning_objectives, call_llm_func, desired_answer=None):
    """
    Use LLM to match card to learning objectives with strict semantic filtering
    
    IMPROVEMENTS (Task 1.2):
    - Stricter prompt that emphasizes semantic similarity
    - Post-filtering to remove low-confidence matches
    - Better logging for debugging over-matching
    
    Args:
        card_question: Question text from card
        learning_objectives: List of LO strings
        call_llm_func: Function to call LLM (from grader module)
        desired_answer: Official/desired answer text (optional, improves alignment)
        
    Returns:
        Dict with matching_los (list of LO strings) and explanation
    """
    # Sanitize inputs (no truncation)
    card_question = _clean_text(card_question)
    desired_answer_clean = _clean_text(desired_answer) if desired_answer else ""
    sanitized_los = [_clean_text(lo) for lo in learning_objectives or []]

    if not sanitized_los or not any(sanitized_los) or not card_question:
        return {"matching_los": [], "explanation": ""}
    
    prompt = get_lo_matcher_prompt(card_question, sanitized_los, desired_answer_clean)
    if not prompt:
        return {"matching_los": [], "explanation": ""}
    
    messages = [
        {"role": "system", "content": "You are a strict learning outcomes analyzer. Only match LOs with HIGH semantic relevance. Prefer precision over recall."},
        {"role": "user", "content": prompt}
    ]
    
    try:
        response = call_llm_func(messages)
        try:
            result = json.loads(response)
        except Exception:
            print(f"[LO Matching] Error parsing LLM response (not JSON). Trying fallback matcher.")
            return _fallback_match(card_question, sanitized_los, desired_answer_clean)

        if not isinstance(result, dict):
            print("[LO Matching] LLM response is not an object. Using fallback matcher.")
            return _fallback_match(card_question, sanitized_los, desired_answer_clean)
        
        # Extract matching LOs
        raw_indices = result.get("matching_lo_indices", [])
        explanation_raw = result.get("relevance_explanation", "")
        explanation = explanation_raw if isinstance(explanation_raw, str) else ""
        confidence_per_lo = result.get("confidence_per_lo", {})

        # Normalize indices (handle strings, floats, and possible 1-based outputs)
        normalized_indices = []
        for raw_idx in raw_indices:
            try:
                idx_int = int(str(raw_idx).strip())
            except Exception:
                print(f"[LO Matching] Skipping non-numeric LO index: {raw_idx}")
                continue

            if idx_int < 0:
                continue

            adjusted_idx = idx_int
            if idx_int >= len(sanitized_los) and 0 <= idx_int - 1 < len(sanitized_los):
                adjusted_idx = idx_int - 1  # convert 1-based to 0-based if that fits

            if adjusted_idx >= len(sanitized_los):
                print(f"[LO Matching] Skipping out-of-range LO index: {idx_int}")
                continue

            normalized_indices.append((raw_idx, adjusted_idx))

        def _resolve_confidence(raw_idx, adjusted_idx):
            candidates = [raw_idx, adjusted_idx, str(raw_idx), str(adjusted_idx)]
            for key in candidates:
                try:
                    if key in confidence_per_lo:
                        return confidence_per_lo[key]
                except Exception:
                    continue
            return "Low"

        # STRICT FILTERING (Task 1.2): Only keep High and Medium confidence matches
        filtered_indices = []
        for raw_idx, idx in normalized_indices:
            confidence = _resolve_confidence(raw_idx, idx)
            confidence_normalized = str(confidence).strip().title()
            if confidence_normalized in ["High", "Medium"]:
                if idx not in filtered_indices:
                    filtered_indices.append(idx)
            else:
                print(f"[LO Matching] Filtered out LO index {raw_idx} (normalized to {idx}) (confidence: {confidence})")

        # Build final list of matching LOs
        matching_los = [learning_objectives[idx] for idx in filtered_indices]
        
        # Debugging: Log if too many LOs matched
        if len(matching_los) > 5:
            print(f"[LO Matching] WARNING: {len(matching_los)} LOs matched. This may indicate over-inclusive matching.")
            print(f"[LO Matching] Question: {card_question[:100]}...")
            print(f"[LO Matching] Matched indices: {filtered_indices}")
        
        # Additional sanity check: Require some overlap with the question/answer context
        if matching_los and explanation:
            try:
                focus_tokens = set(_tokenize(f"{card_question} {desired_answer_clean}"))
                exp_tokens = set(_tokenize(explanation))
                if len(explanation.split()) < 8 or (focus_tokens and not (exp_tokens & focus_tokens)):
                    print("[LO Matching] WARNING: Explanation too weak; tightening matches")
                    matching_los = matching_los[:1]
            except Exception:
                pass

        # If no matches, fall back to heuristic matching
        if not matching_los:
            return _fallback_match(card_question, sanitized_los, desired_answer_clean)
        
        return {
            "matching_los": matching_los,
            "explanation": explanation
        }
        
    except Exception as e:
        print(f"[LO Matching] Error matching LOs: {e}")
        return _fallback_match(card_question, sanitized_los, desired_answer_clean)

def format_lo_display(matching_los, explanation):
    """
    Format matched LOs for display in feedback
    
    Args:
        matching_los: List of matched LO strings
        explanation: Explanation text
        
    Returns:
        Formatted string for display
    """
    if not matching_los:
        return ""
    
    lo_text = "\n".join(f"• {lo}" for lo in matching_los)
    return f"Relevant Learning Objective(s):\n{lo_text}\n\nHow your answer aligns: {explanation}"
