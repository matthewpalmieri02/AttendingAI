"""
LLM grading logic and API integration
UPDATED: Session 1 - Items 1 & 2: Extract reasoning + confidence
"""

import os
import re
import json
from html import unescape

# Try to import requests (should be bundled with Anki)
try:
    import requests
except ImportError:
    raise ImportError("requests library not found. This add-on requires requests.")

# Load configuration (environment variables override config file)
def get_config():
    """Get current configuration"""
    try:
        from .config import load_config
        cfg = load_config()
        return cfg
    except (ImportError, AttributeError, KeyError, FileNotFoundError) as e:
        # Fallback to environment variables only if config loading fails
        from .logging_config import get_logger, LOGGER_GRADER
        logger = get_logger(LOGGER_GRADER)
        logger.warning(f"Config loading failed, using environment variables: {e}")
        return {
            "llm_url": os.environ.get("LLM_URL", "http://localhost:11434/v1/chat/completions"),
            "llm_model": os.environ.get("LLM_MODEL", "gpt-4o-mini"),
            "api_key": os.environ.get("LLM_API_KEY", "")
        }

# Grading rubric for the LLM (dynamic based on tone)
def get_rubric():
    """Get the rubric based on selected tone"""
    try:
        from .tones import get_rubric_for_tone
        return get_rubric_for_tone()
    except (ImportError, AttributeError, KeyError) as e:
        # Fallback to default rubric if tones module unavailable
        from .logging_config import get_logger, LOGGER_GRADER
        logger = get_logger(LOGGER_GRADER)
        logger.info(f"Tones module unavailable, using default rubric: {e}")
        return """You are an expert medical educator grading a free-form answer.

Return ONLY valid JSON with these exact keys:
{
  "reasoning": "<2-4 sentences explaining your step-by-step thought process>",
  "confidence": <float 0.0-1.0 representing certainty in your assessment>,
  "score": <integer 0-5>,
  "percent": <integer 0-100>,
  "verdict": "<~2 sentence summary of what was correct vs incorrect and the key corrections/omissions that drove the outcome; do NOT restate the numeric score - refer to it only generally>",
  "omissions": ["<optional - concepts that could be added for deeper understanding (teaching only, NOT for scoring)>"],
  "corrections": ["<inaccurate statement that needs correcting>"],
  "teaching_points": ["<key learning 1>", "<key learning 2>"],
  "flags": []
}

SCORING RUBRIC:
5 = All information provided is CORRECT. Answer correctly addresses the question asked.
   → If student answer expresses same factual content as desired answer (semantic equivalence) → MUST be 5/5
4 = Information is CORRECT but may be incomplete. No incorrect information.
   → Only use 4/5 if student is MISSING factual information from desired answer
   → Do NOT use 4/5 for wording/style differences when facts are the same
3 = Mostly CORRECT with minor inaccuracies. Some incorrect information present.
2 = Partially CORRECT. Significant incorrect information.
1 = Largely INCORRECT. Mostly incorrect information.
0 = Completely INCORRECT or off-topic (gibberish, unrelated content, or joke answers).

CRITICAL: Score based on CORRECTNESS, not completeness. 
A complete answer with wrong facts scores lower than an incomplete answer with correct facts.

CRITICAL: If student answer expresses the same facts as desired answer (semantic equivalence), score MUST be 5/5.
Do NOT use score 4/5 for semantically equivalent answers - that's for answers missing factual information.

CRITICAL REQUIREMENTS:
- VERDICT: Synthesize the reasoning + corrections + omissions into ~2 sentences that summarize why the student earned the outcome. Do NOT restate the numeric score; refer to it only generally (e.g., "You received this score because you omitted..."). Mention what was correct/incorrect and any key omissions/corrections that influenced the score.
- Focus on: correctness (NOT completeness), clinical prioritization, patient safety
- Keep teaching_points concise (2-3 sentences max each)
- Flag any dangerous clinical reasoning
- **OMISSIONS**: Optional - concepts that could be added for deeper understanding (teaching only, NOT for scoring). Do NOT deduct points for omissions.
- **CORRECTIONS**: Errors, misconceptions, or inaccurate statements in the student's answer that need fixing. Only CORRECTIONS affect the score.
- Distinguish clearly: omissions = missing information (for teaching only, no score penalty), corrections = wrong information (affects score)
- If the answer is nonsensical, joke content, or completely unrelated to the question, it MUST receive a score of 0
- Compare the student answer to the official answer - if they share NO relevant content, score must be 0 or 1"""

def _is_keyword_negated(text: str, keyword: str) -> bool:
    """
    Check if a negative keyword is preceded by negation words, making it positive.

    Detects negation patterns (e.g., "no error", "not incorrect") to avoid false positives
    in keyword matching for assessment omissions. When a keyword is negated, it should be
    skipped rather than triggering a downgrade.

    Args:
        text: The text to search in (e.g., verdict or feedback)
        keyword: The keyword to check for negation

    Returns:
        True if keyword is negated (should be skipped), False otherwise
    """
    # Negation phrases that flip the meaning
    negation_patterns = [
        r'\bno\s+(?:\w+\s+){0,3}' + re.escape(keyword),      # "no error", "no factual errors"
        r'\bnot\s+(?:\w+\s+){0,2}' + re.escape(keyword),     # "not incorrect", "not an error"
        r'\bwithout\s+(?:\w+\s+){0,2}' + re.escape(keyword), # "without errors"
        r'\bfree\s+(?:of|from)\s+' + re.escape(keyword),     # "free of errors"
        r'\bno\s+' + re.escape(keyword),                      # "no error" (exact)
        r'\bdoesn\'?t\s+(?:\w+\s+){0,2}' + re.escape(keyword), # "doesn't contain errors"
        r'\baren\'?t\s+(?:\w+\s+){0,2}' + re.escape(keyword),  # "aren't any errors"
        r'\bisn\'?t\s+' + re.escape(keyword),                  # "isn't incorrect"
    ]

    for pattern in negation_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            return True  # Keyword is negated, skip it

    return False  # Keyword is NOT negated, should trigger detection


def strip_html(html_text):
    """Strip HTML tags and decode entities"""
    if not html_text:
        return ""

    text = str(html_text)
    
    # Remove scripts and styles
    text = re.sub(r'<script[^>]*>.*?</script>', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<style[^>]*>.*?</style>', '', text, flags=re.DOTALL | re.IGNORECASE)
    text = re.sub(r'<[^>]+>', '', text)
    text = unescape(text)
    
    # Clean up whitespace
    lines = (line.strip() for line in text.splitlines())
    text = "\n".join(line for line in lines if line)
    
    return text.strip()

def build_prompt(question, official_answer, user_answer, rubric_context="", extra_context="", assessment_history="", adaptive_rubric_guidance="", materials_context=""):
    """
    Build the prompt messages for the LLM

    SESSION 1.5.3 NUCLEAR LIST FIX:
    - Added CRITICAL section specifically for list questions
    - Made format tolerance even more explicit
    - Added specific examples matching user's failing scenarios

    RAG INTEGRATION:
    - Added materials_context parameter for uploaded reference materials
    - Materials are prioritized over LLM training data for grading accuracy
    """
    q_text = strip_html(question) if question else ""
    official_text = strip_html(official_answer) if official_answer else ""
    user_text = strip_html(user_answer) if user_answer else ""
    extra_text = strip_html(extra_context) if extra_context else ""
    
    # Truncate if too long (safety measure)
    if len(q_text) > 2000:
        q_text = q_text[:2000] + "..."
    if len(official_text) > 2000:
        official_text = official_text[:2000] + "..."
    if len(user_text) > 1500:
        user_text = user_text[:1500] + "..."
    if len(extra_text) > 1500:
        extra_text = extra_text[:1500] + "..."
    
    # Build the content JSON
    content = {
        "question": q_text,
        "desired_answer": official_text,
        "student_answer": user_text
    }
    
    # Add extra context if present (for teaching only, NOT for scoring)
    if extra_text:
        content["optional_background_info"] = extra_text
    
    # Build system message components
    rubric_note = ""
    if rubric_context:
        rubric_note = f"""

DECK-SPECIFIC CONTEXT (FOR TEACHING ONLY - NOT FOR SCORING):
{rubric_context}

CRITICAL: This context describes general deck expectations. 
Use it ONLY for teaching_points and explanations. 
Do NOT use it to determine the score. 
The score must be based SOLELY on correctness of the student's answer to this specific question."""
    
    history_note = ""
    if assessment_history:
        history_note = f"\n\n{assessment_history}"
    
    # Add adaptive rubric guidance
    adaptive_note = ""
    if adaptive_rubric_guidance:
        adaptive_note = f"\n\n{adaptive_rubric_guidance}"

    # RAG INTEGRATION: Add materials section
    materials_note = ""
    if materials_context:
        materials_note = f"""

{'='*60}
REFERENCE MATERIALS (HIGHEST PRIORITY FOR GRADING)
{'='*60}

The student has uploaded reference materials for this deck. These represent the AUTHORITATIVE
SOURCE for what was taught. Use them to verify grading accuracy:

GRADING PROTOCOL WHEN MATERIALS ARE AVAILABLE:
1. MATERIALS = GROUND TRUTH: Materials represent what the student was actually taught
2. MATERIAL MATCH = FULL CREDIT: If student answer aligns with materials → Score 5/5
3. CONFLICT RESOLUTION: If materials contradict your training data → TRUST MATERIALS
4. CITE IN REASONING: Reference materials when using them (e.g., "matches Lecture_Notes.pdf")
5. FALLBACK ONLY: Use training data only if materials don't cover this specific question
6. Do NOT add new requirements beyond the desired answer. Materials verify correctness; do not invent extra rubric items.
7. Do NOT claim the student wrote content they did not provide. Missing points are omissions, not hallucinations.
6. Do NOT add new requirements beyond the desired answer. Materials are for verification, not for inventing extra rubric items.

MATERIALS CONTENT:
{materials_context}

{'='*60}

EXAMPLE REASONING WITH MATERIALS:
"The student states [X]. Checking reference materials... Found match in Cardiology_Lecture.pdf:
'[X]'. Although this differs from standard guidelines, the materials are authoritative.
Score: 5/5. Confidence: 0.95. Reasoning: Student correctly recalls material from uploaded notes."
"""
    else:
        # PHASE 3: Simplified to reduce prompt size
        materials_note = "\n\nNote: No external materials available for this card. Grading based on desired answer and standard knowledge."

    # Add question-type evaluation guidance if question type was detected
    question_type_note = ""
    try:
        from .question_classifier import classify_question, get_question_type_description
        q_type, q_conf = classify_question(q_text, official_text)
        q_type_desc = get_question_type_description(q_type)

        # PHASE 3: Only include question type note if confidence >= 0.7
        if q_conf >= 0.7:
            evaluation_focus = {
                "factual_recall": "accuracy of specific facts/details",
                "mechanism_process": "accuracy of the process/sequence (how things happen)",
                "calculation": "accuracy of the numeric result and method",
                "list_enumeration": "accuracy of items listed",
                "comparison": "accuracy of differences/similarities",
                "clinical_reasoning": "accuracy of clinical judgment",
                "differential_diagnosis": "accuracy of diagnoses listed",
                "interpretation": "accuracy of findings identified"
            }

            focus = evaluation_focus.get(q_type, "accuracy of the information")
            question_type_note = f"""

QUESTION TYPE ANALYSIS:
This question asks for: {q_type_desc}

Evaluation Focus:
- Focus on {focus}
- Only evaluate what the question SPECIFICALLY asks for
"""
    except (ImportError, AttributeError, KeyError) as e:
        # Non-fatal - continue without question type note
        print(f"[Grader] Question classification unavailable: {e}")
    
    # Core grading instructions - simplified for clarity
    system_content = get_rubric() + materials_note + rubric_note + history_note + adaptive_note + question_type_note + """

CRITICAL GRADING INSTRUCTIONS:

1. THINK STEP-BY-STEP:
   - FIRST: Check semantic equivalence (RULE #0) - does student answer express same facts as desired answer?
   - If semantically equivalent → Score 5/5, proceed to reasoning field
   - If NOT semantically equivalent, continue with detailed evaluation:
   - What core concept is tested?
   - Is the student's answer factually CORRECT (not complete)?
   - Are there any INCORRECT facts, concepts, or reasoning?
   - Missing required information (especially in list/recall questions) should reduce the score; do NOT invent or assume content the student did not provide

2. REASONING FIELD:
   Explain your thought process - why this score? What's CORRECT? What's INCORRECT?
   Focus on correctness, not completeness. Mention omissions only if needed for teaching, but they don't affect score.

3. CONFIDENCE FIELD:
   Rate 0.0-1.0: 0.9-1.0 = very certain, 0.7-0.9 = confident, 0.5-0.7 = moderate, <0.5 = low (flag)

4. BE FAIR:
   - Award partial credit for partially correct answers
   - Focus on understanding, not exact wording
   - Be encouraging but honest

5. SAFETY FIRST:
   - Flag clinically dangerous answers
   - Be strict on calculations
"""

    # Load tone preference
    try:
        from .tones import load_tone_preference, get_all_tones
        tone_name = load_tone_preference()
        all_tones = get_all_tones()
        tone = all_tones.get(tone_name, all_tones.get("supportive", {}))
        tone_instruction = tone.get("rubric_prefix", "")
        if tone_instruction:
            system_content += f"\n\nTONE GUIDANCE:\n{tone_instruction}"
    except Exception as e:
        print(f"[Grader] Could not load tone: {e}")

    content_str = json.dumps(content, indent=2)
    user_message = f"""Please grade the following student answer:

{content_str}

CRITICAL: Respond with ONLY a valid JSON object with these EXACT keys (no other fields):
{{
  "reasoning": "<your explanation>",
  "confidence": <0.0-1.0>,
  "score": <0-5>,
  "percent": <0-100>,
  "verdict": "<summary>",
  "omissions": ["<optional>"],
  "corrections": ["<if needed>"],
  "teaching_points": ["<key learning 1>", "<key learning 2>"],
  "flags": []
}}

Do NOT use keys like "student_answer_grade", "student_answer", "feedback", "correct_elements", etc.
Use ONLY the keys listed above."""

    messages = [
        {"role": "system", "content": system_content},
        {"role": "user", "content": user_message}
    ]
    
    return messages

def _model_candidates(raw_model: str):
    """
    Return model name candidates. For Ollama, we need the full name with tag.
    Only use the full name as-is - don't strip tags as Ollama requires them.
    """
    if not raw_model:
        return []
    # Use the model name exactly as provided (with tag if present)
    # Ollama needs full names like "llama3.2:3b", not just "llama3.2"
    return [raw_model]


def _is_ollama_url(url: str) -> bool:
    lowered = url.lower()
    return "11434" in url or "ollama" in lowered


def _ollama_native_url(url: str) -> str:
    if "/v1/chat/completions" in url:
        return url.replace("/v1/chat/completions", "/api/chat")
    return url.rstrip("/") + "/api/chat"


def _ollama_base_url(url: str) -> str:
    if "/v1/chat/completions" in url:
        return url.split("/v1/chat/completions")[0]
    if "/api/chat" in url:
        return url.split("/api/chat")[0]
    return url.rstrip("/")


def _try_ollama_native(url: str, model_name: str, messages):
    try:
        native_url = _ollama_native_url(url)
        payload = {
            "model": model_name,
            "messages": messages,
            "stream": False,
            "format": "json",  # Ollama's JSON mode - enforces JSON output
            "options": {"temperature": 0.0, "num_predict": 1500}
        }
        response = requests.post(native_url, json=payload, timeout=120)
        response.raise_for_status()
        data = response.json()
        if "message" in data:
            return data["message"]["content"]
    except Exception:
        return None
    return None


def _describe_ollama_models(url: str) -> str:
    try:
        base_url = _ollama_base_url(url)
        models_url = f"{base_url}/api/tags"
        response = requests.get(models_url, timeout=5)
        response.raise_for_status()
        payload = response.json()
        models = [m.get("name", "") for m in payload.get("models", []) if m.get("name")]
        if models:
            preview = "\n".join(f"  • {name}" for name in models[:10])
            if len(models) > 10:
                preview += f"\n  ... and {len(models) - 10} more"
            return preview
    except Exception:
        pass
    return ""


def call_llm(messages):
    """Make API call to LLM endpoint for JSON responses (grading)"""
    config = get_config()
    llm_url = config.get("llm_url", "").strip()
    raw_model = config.get("llm_model", "").strip()
    llm_temperature = float(config.get("llm_temperature", 0.0))
    llm_max_tokens = int(config.get("llm_max_tokens", 1500))

    if not llm_url or not raw_model:
        raise Exception(
            "LLM configuration incomplete. Please set both the endpoint and model in "
            "Tools → AttendingAI Settings → LLM Config."
        )

    headers = {
        "Content-Type": "application/json"
    }
    
    if config["api_key"]:
        headers["Authorization"] = f"Bearer {config['api_key']}"
    
    model_candidates = _model_candidates(raw_model)
    if not model_candidates:
        raise Exception("No valid model configured for the LLM request.")
    
    def payload_variants(model_name: str):
        base = {
            "model": model_name,
            "messages": messages,
            "temperature": llm_temperature,
            "max_tokens": llm_max_tokens,
            "response_format": {"type": "json_object"},
            "seed": 42
        }
        yield base
    
    last_error = None
    
    for model_index, model_name in enumerate(model_candidates):
        for payload_index, payload in enumerate(payload_variants(model_name)):
            try:
                response = requests.post(
                    llm_url,
                    headers=headers,
                    json=payload,
                    timeout=60
                )
                response.raise_for_status()
                
                result = response.json()
                return result["choices"][0]["message"]["content"]
            
            except requests.exceptions.HTTPError as e:
                status_code = e.response.status_code if hasattr(e, 'response') else None
                error_text = e.response.text if hasattr(e, 'response') and hasattr(e.response, 'text') else str(e)
                last_error = (status_code, error_text)
                
                # 404: try the next model candidate
                if status_code == 404:
                    break
                
                # 405: try native Ollama endpoint as final fallback
                if (
                    status_code == 405
                    and _is_ollama_url(llm_url)
                    and model_index == len(model_candidates) - 1
                    and payload_index == 0  # minimal payload already failing
                ):
                    native_response = _try_ollama_native(llm_url, model_name, messages)
                    if native_response:
                        return native_response
                
            except requests.exceptions.Timeout:
                raise Exception("LLM request timed out. Check your connection and try again.")
            except requests.exceptions.ConnectionError:
                raise Exception(
                    f"Cannot connect to LLM at {llm_url}. "
                    "Make sure your LLM server is running."
                )
            except KeyError:
                raise Exception("Unexpected response format from LLM")
            except Exception as e:
                last_error = ("unknown", str(e))
                continue
    
    if last_error and last_error[0] == 404 and _is_ollama_url(llm_url):
        model_list = _describe_ollama_models(llm_url)
        if model_list:
            raise Exception(
                f"LLM API error: 404 - Model '{raw_model}' not found.\n\n"
                f"Available Ollama models:\n{model_list}"
            )
    
    if last_error:
        status, message = last_error
        raise Exception(f"LLM API error: {status} - {message[:200]}")
    
    raise Exception("All connection attempts failed")


def call_llm_text(messages):
    """
    Make API call to LLM endpoint for TEXT responses (tutor mode, conversations)
    """
    config = get_config()
    llm_url = config.get("llm_url", "").strip()
    raw_model = config.get("llm_model", "").strip()
    
    if not llm_url or not raw_model:
        raise Exception(
            "LLM configuration incomplete. Please set both the endpoint and model in "
            "Tools → AttendingAI Settings → LLM Config."
        )
    
    headers = {
        "Content-Type": "application/json"
    }
    
    if config["api_key"]:
        headers["Authorization"] = f"Bearer {config['api_key']}"
    
    model_candidates = _model_candidates(raw_model)
    if not model_candidates:
        raise Exception("No valid model configured for the LLM request.")
    
    last_error = None
    
    for model_name in model_candidates:
        payload = {
            "model": model_name,
            "messages": messages,
            "temperature": 0.7,
            "max_tokens": 2000
        }
        
        try:
            response = requests.post(
                llm_url,
                headers=headers,
                json=payload,
                timeout=120
            )
            response.raise_for_status()
            
            result = response.json()
            return result["choices"][0]["message"]["content"]
        except requests.exceptions.HTTPError as e:
            status_code = e.response.status_code if hasattr(e, 'response') else None
            if status_code == 405 and _is_ollama_url(llm_url):
                native_response = _try_ollama_native(llm_url, model_name, messages)
                if native_response:
                    return native_response
            last_error = e
            continue
        except requests.exceptions.Timeout:
            raise Exception("LLM request timed out. Check your connection and try again.")
        except requests.exceptions.ConnectionError:
            raise Exception(
                f"Cannot connect to LLM at {llm_url}. "
                "Make sure your LLM server is running."
            )
        except KeyError:
            raise Exception("Unexpected response format from LLM")
        except Exception as e:
            last_error = e
            continue
    
    if isinstance(last_error, requests.exceptions.HTTPError):
        status_code = last_error.response.status_code if hasattr(last_error, 'response') else None
        error_text = last_error.response.text if hasattr(last_error, 'response') and hasattr(last_error.response, 'text') else str(last_error)
        raise Exception(f"LLM API error: {status_code} - {error_text[:200]}")
    
    if last_error:
        raise Exception(f"LLM error: {str(last_error)}")
    
    raise Exception("LLM error: Unable to obtain response from model.")

def parse_json_response(text):
    """
    Parse JSON from LLM response, handling common issues.
    """
    # Try direct parsing first
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    
    # Try to extract JSON from markdown code blocks
    json_match = re.search(r'```(?:json)?\s*(\{.*?\})\s*```', text, re.DOTALL)
    if json_match:
        try:
            return json.loads(json_match.group(1))
        except json.JSONDecodeError:
            pass
    
    # Try to find any JSON object in the text (greedy match for complete object)
    first_brace = text.find('{')
    if first_brace != -1:
        brace_count = 0
        for i in range(first_brace, len(text)):
            if text[i] == '{':
                brace_count += 1
            elif text[i] == '}':
                brace_count -= 1
                if brace_count == 0:
                    try:
                        return json.loads(text[first_brace:i+1])
                    except json.JSONDecodeError:
                        pass
                    break
    
    # Try cleaning up common issues
    cleaned = text.strip()
    if '{' in cleaned and '}' in cleaned:
        start = cleaned.index('{')
        end = cleaned.rindex('}') + 1
        try:
            return json.loads(cleaned[start:end])
        except json.JSONDecodeError:
            pass
    
    # If all parsing fails, return error with sample of response
    sample = text[:200] if len(text) > 200 else text
    raise ValueError(f"Could not parse JSON. Response started with: {sample}")

def validate_and_sanitize_result(obj):
    """
    Validate and sanitize the grading result
    
    UPDATED FOR SESSION 1 (Items 1 & 2):
    - Now extracts "reasoning" field (chain-of-thought)
    - Now extracts "confidence" field (0.0-1.0)
    - Adds confidence warnings for low-confidence grades
    """
    result = {}
    
    # NEW: Extract reasoning (chain-of-thought)
    reasoning = obj.get("reasoning", "")
    if isinstance(reasoning, str):
        result["reasoning"] = reasoning[:1500]  # Max 1500 chars
    else:
        result["reasoning"] = ""

    # PHASE 1B: Map old "reason" field to "reasoning" if needed (llama3.2 compatibility)
    if not result["reasoning"] and "reason" in obj:
        result["reasoning"] = str(obj.get("reason", ""))[:1500]
        print("[Grader] WARNING: Mapped 'reason' to 'reasoning' - LLM using old schema")

    # NEW: Extract confidence (0.0-1.0)
    try:
        confidence = float(obj.get("confidence", 0.7))  # Default to 0.7 if missing
        result["confidence"] = max(0.0, min(1.0, confidence))  # Clamp to [0, 1]
    except (ValueError, TypeError):
        result["confidence"] = 0.7  # Safe default

    # PHASE 1C: Extract explanation field (additional context beyond verdict/reasoning)
    explanation = obj.get("explanation", "")
    if isinstance(explanation, str):
        result["explanation"] = explanation[:500]  # Max 500 chars
    else:
        result["explanation"] = ""

    # Score (0-5)
    # RAG FIX: Handle both "score" field and "grade" field (with letter grade conversion)
    try:
        # First try to get "score" field (preferred)
        if "score" in obj:
            score = int(obj["score"])
            result["score"] = max(0, min(5, score))
        # Fallback: Check for "grade" field (handle letter grades)
        elif "grade" in obj:
            grade_value = obj["grade"]

            # If it's a letter grade, convert to number
            if isinstance(grade_value, str):
                grade_map = {
                    'A': 5, 'A+': 5, 'A-': 5,
                    'B': 4, 'B+': 4, 'B-': 4,
                    'C': 3, 'C+': 3, 'C-': 3,
                    'D': 2, 'D+': 2, 'D-': 2,
                    'F': 0
                }
                result["score"] = grade_map.get(grade_value.upper(), 0)
            else:
                # If it's already a number
                score = int(grade_value)
                result["score"] = max(0, min(5, score))
        else:
            # No score or grade field found
            result["score"] = 0
    except (ValueError, TypeError):
        result["score"] = 0
    
    # Percent (0-100)
    try:
        percent = int(obj.get("percent", result["score"] * 20))
        result["percent"] = max(0, min(100, percent))
    except (ValueError, TypeError):
        result["percent"] = result["score"] * 20
    
    # Verdict (string, max 800 chars) - PHASE 1C: Increased limit for full feedback
    # Try multiple old schema field names in priority order
    verdict = obj.get("verdict")
    if not verdict:
        # Enhanced fallback chain: feedback → reason → summary → comment
        for fallback_field in ["feedback", "reason", "summary", "comment"]:
            if fallback_field in obj and obj.get(fallback_field):
                verdict = obj.get(fallback_field)
                print(f"[Grader] WARNING: Using old '{fallback_field}' field for verdict - LLM using outdated schema")
                break
        # If still no verdict found, use default message
        if not verdict:
            verdict = "No verdict provided"
    result["verdict"] = str(verdict)[:800]  # Increased from 300 to 800 chars

    # Omissions (array of strings, max 8 items, 200 chars each)
    # PHASE 2: Add backward compatibility AND strict type checking
    omissions = obj.get("omissions", [])
    if not omissions and "missing_info" in obj:
        omissions = obj.get("missing_info", [])
        print("[Grader] WARNING: Using 'missing_info' field for omissions - LLM using old schema")

    if isinstance(omissions, list):
        validated_omissions = []
        for i, o in enumerate(omissions[:8]):
            # STRICT TYPE CHECK: Only accept strings
            if isinstance(o, str):
                # Skip if it looks like serialized dict/object
                cleaned = o.strip()
                if cleaned.startswith('{') or 'question' in cleaned or 'student_answer' in cleaned or 'desired_answer' in cleaned:
                    print(f"[Grader] WARNING: Skipping malformed omission #{i+1} (appears to be dict/object)")
                    continue

                # Clean and validate
                if len(cleaned) > 0:
                    validated_omissions.append(cleaned[:200])
            else:
                print(f"[Grader] WARNING: Skipping non-string omission #{i+1}: {type(o).__name__}")

        result["omissions"] = validated_omissions
        if result["omissions"]:
            print(f"[Grader] Extracted {len(result['omissions'])} valid omission(s) from LLM response")
    else:
        result["omissions"] = []

    # Corrections (array of strings, max 8 items, 200 chars each)
    # PHASE 2: Add strict type checking to prevent malformed corrections
    corrections = obj.get("corrections", [])

    if isinstance(corrections, list):
        validated_corrections = []
        for i, c in enumerate(corrections[:8]):
            # STRICT TYPE CHECK: Only accept strings
            if isinstance(c, str):
                # Skip if it looks like serialized dict/object
                cleaned = c.strip()
                if cleaned.startswith('{') or 'question' in cleaned or 'student_answer' in cleaned or 'desired_answer' in cleaned:
                    print(f"[Grader] WARNING: Skipping malformed correction #{i+1} (appears to be dict/object)")
                    continue

                # Clean and validate
                if len(cleaned) > 0:
                    validated_corrections.append(cleaned[:200])
            else:
                print(f"[Grader] WARNING: Skipping non-string correction #{i+1}: {type(c).__name__}")

        result["corrections"] = validated_corrections
        if result["corrections"]:
            print(f"[Grader] Extracted {len(result['corrections'])} valid correction(s) from LLM response")
    else:
        result["corrections"] = []

    # BACKWARD COMPATIBILITY: Check for old "corrected_answer" field
    if not result["corrections"] and "corrected_answer" in obj:
        corrected_answer = obj.get("corrected_answer", "")
        if corrected_answer and isinstance(corrected_answer, str):
            cleaned = corrected_answer.strip()
            # Apply same validation
            if not (cleaned.startswith('{') or 'question' in cleaned or 'student_answer' in cleaned):
                result["corrections"] = [cleaned[:200]]
                print("[Grader] WARNING: Converted old 'corrected_answer' field to 'corrections' - LLM using outdated schema")

    # Debug: Log if both omissions and corrections are empty for low scores
    if result["score"] < 4 and not result["omissions"] and not result["corrections"]:
        print(f"[Grader] WARNING: Score is {result['score']}/5 but LLM returned no omissions or corrections")
        print("[Grader] This may indicate the LLM is not following the schema properly")

        # PHASE 2: Optional fallback comparison when LLM fails
        # Attempt simple keyword matching as backup
        desired_answer_raw = obj.get("desired_answer", "")
        student_answer_raw = obj.get("student_answer", "")

        if desired_answer_raw and student_answer_raw:
            print("[Grader] Attempting fallback keyword analysis...")

            # Extract key terms from desired answer (4+ character words)
            import re
            desired_lower = desired_answer_raw.lower()
            student_lower = student_answer_raw.lower()

            # Find words 4+ characters, excluding common words
            common_words = {'this', 'that', 'with', 'from', 'have', 'they', 'been', 'were', 'what', 'when', 'where', 'which'}
            desired_keywords = set(re.findall(r'\b\w{4,}\b', desired_lower)) - common_words
            student_keywords = set(re.findall(r'\b\w{4,}\b', student_lower)) - common_words

            # Find missing keywords from desired answer
            missing = desired_keywords - student_keywords

            if missing and len(missing) <= 5:  # Only if reasonable number
                missing_sorted = sorted(missing)[:3]  # Max 3 keywords
                omission_text = f"[Auto-detected] Desired answer mentions: {', '.join(missing_sorted)}"
                result["omissions"] = [omission_text[:200]]
                print(f"[Grader] Generated fallback omission: {missing_sorted}")

    # Teaching points (array of strings, max 8 items, 250 chars each)
    teaching_points = obj.get("teaching_points", [])
    if isinstance(teaching_points, list):
        result["teaching_points"] = [str(t)[:250] for t in teaching_points[:8]]
    else:
        result["teaching_points"] = []

    # Penalize omissions for high scores only in strict profile
    try:
        prof = get_config().get("grading_profile", "balanced").lower()
    except Exception:
        prof = "balanced"
    if prof == "strict" and result["omissions"] and result["score"] >= 4:
        result["score"] = max(0, result["score"] - 1)
        result["percent"] = result["score"] * 20
        print("[Grader] Omissions detected — reducing score by 1 tier (strict profile).")
    
    # Flags (array of strings, max 5 items, 100 chars each)
    flags = obj.get("flags", [])
    if isinstance(flags, list):
        result["flags"] = [str(f)[:100] for f in flags[:5]]
    else:
        result["flags"] = []
    
    # NEW: Add confidence warning flag if confidence is low
    if result["confidence"] < 0.5:
        confidence_warning = f"⚠️ Low Confidence ({result['confidence']:.2f}) - Grade may need review"
        if confidence_warning not in result["flags"]:
            result["flags"].insert(0, confidence_warning)

    # PHASE 2B: Bidirectional contradiction detection
    # Check BOTH high scores with negative feedback AND low scores with positive feedback
    verdict_lower = result["verdict"].lower()

    # ==============================================================================
    # DIRECTION 1: High Score (4-5) with Negative Feedback → DOWNGRADE
    # ==============================================================================
    if result["score"] >= 4:
        negative_keywords = [
            # Strong negative indicators
            "incorrect", "wrong", "error", "not correct", "not accurate",
            "inaccurate", "mistaken", "false", "not right", "not entirely accurate",
            "not fully accurate", "flawed", "erroneous",
            # Mild negative indicators (incomplete/imprecise)
            "could be more specific", "could be more detailed", "could include",
            "lacks", "missing", "incomplete", "partial",
            "would have been better", "should include", "needs more",
            "omits", "omitted", "left out", "not specific enough"
        ]

        # Filter out keywords that are negated (e.g., "no error" should NOT trigger)
        found_negative = [
            kw for kw in negative_keywords
            if kw in verdict_lower and not _is_keyword_negated(verdict_lower, kw)
        ]

        # Guardrails: if perfect score, no corrections, no flags → don't downgrade on mild negatives
        if result["score"] == 5 and not result.get("corrections") and not result.get("flags"):
            # Allow strong negatives to still trigger (but only if NOT negated)
            strong_neg = any(
                kw in verdict_lower and not _is_keyword_negated(verdict_lower, kw)
                for kw in ["incorrect", "wrong", "false", "not correct"]
            )
            if not strong_neg:
                found_negative = []

        if found_negative:
            print(f"[Grader] ⚠️  HIGH SCORE CONTRADICTION: Score {result['score']}/5 but verdict contains: {found_negative}")
            print("[Grader] Downgrading score based on negative feedback")

            # Downgrade based on severity (check negation for each keyword)
            major_error_kws = ["wrong", "incorrect", "false"]
            moderate_error_kws = ["not accurate", "inaccurate", "not entirely accurate"]
            mild_error_kws = ["could be more", "lacks", "missing", "incomplete", "partial", "omits", "omitted", "left out"]

            has_major = any(kw in verdict_lower and not _is_keyword_negated(verdict_lower, kw) for kw in major_error_kws)
            has_moderate = any(kw in verdict_lower and not _is_keyword_negated(verdict_lower, kw) for kw in moderate_error_kws)
            has_mild = any(kw in verdict_lower and not _is_keyword_negated(verdict_lower, kw) for kw in mild_error_kws)

            if has_major:
                result["score"] = min(result["score"], 2)  # Major error = max 2/5
                print("[Grader] Major error detected → max score 2/5")
            elif has_moderate:
                result["score"] = min(result["score"], 3)  # Moderate error = max 3/5
                print("[Grader] Moderate error detected → max score 3/5")
            elif has_mild:
                result["score"] = min(result["score"], 3)  # Incomplete/imprecise = max 3/5
                print("[Grader] Incomplete/imprecise answer detected → max score 3/5")
            else:
                result["score"] = min(result["score"], 4)  # Minor issue = max 4/5
                print("[Grader] Minor issue detected → max score 4/5")

            # Recalculate percent
            result["percent"] = result["score"] * 20
            print(f"[Grader] ✓ Adjusted score to {result['score']}/5 ({result['percent']}%)")

    # ==============================================================================
    # DIRECTION 2: Low Score (0-2) with Positive Feedback → UPGRADE
    # ==============================================================================
    elif result["score"] <= 2:
        # Strong positive indicators (should be 3+)
        strong_positive = ["mostly correct", "largely correct", "substantially correct",
                          "generally correct", "strong understanding", "good understanding"]
        # Medium positive indicators (should be 2+)
        medium_positive = ["partially correct", "some correct", "some good points",
                          "valid explanation", "reasonable approach", "correct approach"]
        # Weak positive indicators (should be at least 1)
        weak_positive = ["acceptable", "adequate", "clear", "organized", "attempted"]

        # Check for strong positive indicators
        strong_matches = [kw for kw in strong_positive if kw in verdict_lower]
        if strong_matches:
            print(f"[Grader] ⚠️  LOW SCORE CONTRADICTION: Score {result['score']}/5 but verdict contains STRONG positive: {strong_matches}")
            print("[Grader] Upgrading score based on positive feedback")
            result["score"] = max(result["score"], 3)  # "mostly correct" = at least 3/5
            result["percent"] = result["score"] * 20
            print(f"[Grader] ✓ Adjusted score to {result['score']}/5 ({result['percent']}%)")
        else:
            # Check for medium positive indicators
            medium_matches = [kw for kw in medium_positive if kw in verdict_lower]
            if medium_matches:
                print(f"[Grader] ⚠️  LOW SCORE CONTRADICTION: Score {result['score']}/5 but verdict contains positive: {medium_matches}")
                print("[Grader] Upgrading score based on positive feedback")
                result["score"] = max(result["score"], 2)  # "partially correct" = at least 2/5
                result["percent"] = result["score"] * 20
                print(f"[Grader] ✓ Adjusted score to {result['score']}/5 ({result['percent']}%)")
            else:
                # Check for weak positive (at least attempt was made)
                weak_matches = [kw for kw in weak_positive if kw in verdict_lower]
                if weak_matches and result["score"] == 0:
                    print(f"[Grader] ⚠️  ZERO SCORE CONTRADICTION: Score 0/5 but verdict suggests effort: {weak_matches}")
                    print("[Grader] Upgrading from 0 to 1 (student attempted answer)")
                    result["score"] = 1
                    result["percent"] = 20
                    print(f"[Grader] ✓ Adjusted score to 1/5 (20%)")

    # ==============================================================================
    # DIRECTION 3: Mid Score (3) - Check both directions
    # ==============================================================================
    elif result["score"] == 3:
        # Check if strongly negative (should be lower)
        strong_negative = ["completely wrong", "entirely incorrect", "fundamentally flawed"]
        strong_neg_matches = [kw for kw in strong_negative if kw in verdict_lower]

        if strong_neg_matches:
            print(f"[Grader] ⚠️  MID SCORE CONTRADICTION: Score 3/5 but verdict strongly negative: {strong_neg_matches}")
            result["score"] = 1
            result["percent"] = 20
            print(f"[Grader] ✓ Adjusted score to 1/5 (20%)")

        # Check if strongly positive (should be higher)
        strong_positive_mid = ["excellent", "perfect", "completely correct", "fully accurate"]
        strong_pos_matches = [kw for kw in strong_positive_mid if kw in verdict_lower]

        if strong_pos_matches:
            print(f"[Grader] ⚠️  MID SCORE CONTRADICTION: Score 3/5 but verdict strongly positive: {strong_pos_matches}")
            result["score"] = 5
            result["percent"] = 100
            print(f"[Grader] ✓ Adjusted score to 5/5 (100%)")

    return result

def grade_freeform(question, official_answer, user_answer, deck_id=None, card=None):
    """
    Main grading function
    
    UPDATED FOR SESSION 1:
    - Extracts and stores reasoning + confidence
    - Will integrate adaptive rubric (Item 3)
    
    Args:
        question: Card question text (fallback if card not provided)
        official_answer: Official answer text (fallback if card not provided)
        user_answer: User's typed answer
        deck_id: Optional deck ID to load custom rubric context and LOs
        card: Optional Anki card object for advanced parsing
    
    Returns:
        dict with: score, percent, verdict, omissions, corrections, teaching_points, flags, 
                   matching_los, reasoning (NEW), confidence (NEW)
    """
    try:
        rubric_context = ""
        extra_context = ""
        assessment_history = ""
        matching_los_info = {"matching_los": [], "explanation": ""}
        
        # TASK 1.3: Enhanced card parsing
        if card:
            try:
                from .card_parser import parse_card_content
                parsed = parse_card_content(card)
                
                # Use parsed content for more accurate grading
                question = parsed.get('question', question)
                official_answer = parsed.get('desired_answer', official_answer)
                extra_context = parsed.get('extra_context', '')
                
                print(f"[Grader] Parsed card: Q len={len(question)}, A len={len(official_answer)}, Extra len={len(extra_context)}")
            except Exception as e:
                print(f"[Grader] Card parsing failed, using raw fields: {e}")
        
        # Load assessment history for this card if available
        if card:
            try:
                from .assessment_log import get_card_history
                history = get_card_history(card.id, limit=3)
                if history:
                    # PHASE 3: Condense format to reduce prompt size
                    history_parts = [f"Prev #{i+1}: {score}/5 - {verdict[:50]}"
                                   for i, (score, verdict) in enumerate(history)]
                    assessment_history = "\n".join(history_parts)
                    print(f"[Grader] Loaded {len(history)} previous assessments for card {card.id}")
            except Exception as e:
                print(f"[Grader] Error loading assessment history: {e}")
        
        # Check if learning objectives are enabled
        try:
            from .feature_toggles import is_enabled
            lo_enabled = is_enabled('learning_objectives')
        except (ImportError, AttributeError) as e:
            # Feature toggles not available, default to enabled
            print(f"[Grader] Feature toggles unavailable, defaulting LO to enabled: {e}")
            lo_enabled = True
        
        if deck_id and lo_enabled:
            try:
                from .deck_config import get_rubric_context, get_learning_objectives
                from .lo_matching import match_learning_objectives
                
                rubric_context = get_rubric_context(deck_id)
                learning_objectives = get_learning_objectives(deck_id)
                print(f"[Grader] Loaded {len(learning_objectives)} LOs for deck {deck_id}")
                
                if learning_objectives:
                    print(f"[Grader] Attempting to match LOs...")
                    matching_los_info = match_learning_objectives(
                        question, 
                        learning_objectives, 
                        call_llm,
                        desired_answer=official_answer
                    )
                    print(f"[Grader] Matched {len(matching_los_info['matching_los'])} LOs")
                
            except Exception as e:
                print(f"[Grader] Error loading deck config: {e}")
        
        # SESSION 1 ITEM 3: Adaptive rubric integration
        adaptive_rubric_guidance = ""
        try:
            from .question_classifier import classify_question, get_question_type_description
            from .rubric_templates import get_adaptive_rubric
            
            # Detect question type using heuristics
            q_type, q_confidence = classify_question(question, official_answer)
            q_type_desc = get_question_type_description(q_type)
            
            # Get type-specific rubric guidance
            adaptive_rubric_guidance = get_adaptive_rubric(q_type, q_confidence)
            
            print(f"[Grader] Question type: {q_type_desc} (confidence: {q_confidence:.2f})")
            
        except Exception as e:
            print(f"[Grader] Adaptive rubric error (non-fatal): {e}")
            # Continue without adaptive rubric if it fails

        # RAG INTEGRATION: Load materials for this deck with intelligent fallback
        materials_context = ""
        has_materials = False
        rag_metadata = {}
        short_fact = len((official_answer or "")) <= 20 and len((question or "")) <= 200

        if deck_id:
            try:
                # Try RAG first (semantic retrieval)
                from .materials_manager import retrieve_relevant_materials, get_materials_content

                query = f"{question} {user_answer}"
                from .config import load_config
                rag_cfg = load_config()
                rag_top_k = int(rag_cfg.get("rag_top_k", 3))
                rag_max_chars = int(rag_cfg.get("rag_max_chars", 15000))
                rag_min_rel = float(rag_cfg.get("rag_min_relevance", 0.25))

                materials_context, metadata = retrieve_relevant_materials(
                    deck_id=deck_id,
                    query=query,
                    top_k=rag_top_k,  # configurable
                    min_similarity=rag_min_rel
                )
                rag_metadata = metadata or {}

                # Check if RAG succeeded
                if metadata.get('error') == 'no_embeddings':
                    # Fallback to current approach (dump first 50K)
                    print("[Grader] No embeddings found, falling back to current approach")
                    content, metadata = get_materials_content(deck_id, max_chars=rag_max_chars)
                    materials_context = content
                    has_materials = metadata.get('count', 0) > 0
                    rag_metadata = metadata or {}

                    if has_materials:
                        files_count = metadata.get('count', 0)
                        total_chars = metadata.get('total_chars', 0)
                        truncated = metadata.get('truncated', False)
                        print(f"[Grader] FALLBACK: Loaded {files_count} material(s): {len(materials_context):,} chars" +
                              (f" (truncated from {total_chars:,})" if truncated else ""))
                elif metadata.get('error'):
                    # Other error - no materials
                    print(f"[Grader] Error loading materials: {metadata.get('error')}")
                else:
                    # RAG succeeded!
                    has_materials = metadata.get('chunks_retrieved', 0) > 0
                    if has_materials:
                        chunks = metadata.get('chunks_retrieved', 0)
                        sources = len(metadata.get('sources_used', []))
                        avg_rel = metadata.get('avg_relevance', 0)
                        print(f"[Grader] RAG: Retrieved {chunks} chunks ({len(materials_context):,} chars) " +
                              f"from {sources} source(s), avg relevance: {avg_rel:.3f}")
                    else:
                        print("[Grader] No materials available for this deck")

            except Exception as e:
                print(f"[Grader] Error loading materials: {e}")

        # For short factual recall, avoid RAG noise
        if short_fact:
            materials_context = ""
            rag_metadata = {}
            has_materials = False

        # Build prompt with all context
        messages = build_prompt(
            question,
            official_answer,
            user_answer,
            rubric_context=rubric_context,
            extra_context=extra_context,
            assessment_history=assessment_history,
            adaptive_rubric_guidance=adaptive_rubric_guidance,
            materials_context=materials_context  # NEW
        )

        # Monitor prompt size to detect potential model limit issues
        total_chars = sum(len(str(msg.get("content", ""))) for msg in messages)
        total_tokens_estimate = total_chars // 4  # Rough estimate: 1 token ≈ 4 chars

        print(f"[Grader] Prompt size: {total_chars:,} chars (~{total_tokens_estimate:,} tokens)")

        # Warn if prompt is very large (may cause issues with some models)
        if total_tokens_estimate > 100000:  # 100K tokens
            print(f"[Grader] ⚠️  WARNING: Prompt is very large ({total_tokens_estimate:,} tokens)")
            print("[Grader] Large prompts may cause:")
            print("[Grader]   - Increased latency")
            print("[Grader]   - Higher API costs")
            print("[Grader]   - Schema compliance issues with some models")
            print("[Grader] Consider reducing materials context or rubric size")
        elif total_tokens_estimate > 50000:  # 50K tokens
            print(f"[Grader] ℹ️  Prompt is moderately large ({total_tokens_estimate:,} tokens)")

        # Call LLM (deterministic JSON request)
        raw_response = call_llm(messages)
        
        # Log the raw response for debugging
        print(f"[Grader] FULL Raw LLM response:\n{raw_response}\n[END RESPONSE]")
        
        # Parse JSON
        try:
            parsed = parse_json_response(raw_response)
        except ValueError as e:
            # If parsing failed, try one more time with a cleaner prompt
            print(f"[Grader] First parse failed: {e}")
            print("[Grader] Retrying with simpler prompt...")
            
            # Simplified retry
            retry_messages = [
                {"role": "system", "content": "Respond with ONLY a JSON object. No other text."},
                {"role": "user", "content": f"""Grade this answer and respond with JSON only:

Question: {question[:500] if question else ""}
Desired Answer: {official_answer[:500] if official_answer else ""}
Student Answer: {user_answer[:500] if user_answer else ""}

JSON format:
{{"reasoning": "brief analysis", "confidence": 0.8, "score": 0-5, "percent": 0-100, "verdict": "text", "omissions": [], "corrections": [], "teaching_points": [], "flags": []}}"""}
            ]
            
            raw_response = call_llm(retry_messages)
            print(f"[Grader] Retry response: {raw_response[:200]}...")
            parsed = parse_json_response(raw_response)

        # Validate that LLM followed the expected schema
        expected_fields = ["score", "verdict", "omissions", "corrections", "teaching_points", "flags"]
        optional_fields = ["reasoning", "confidence", "percent"]

        # Ensure verdict exists for compliance
        parsed.setdefault("verdict", "No verdict provided")

        # Allow perfect scores to omit correction-style fields by defaulting them to empty
        try:
            parsed_score = int(parsed.get("score", 0))
        except Exception:
            parsed_score = parsed.get("score", 0)
        if parsed_score == 5:
            parsed.setdefault("omissions", [])
            parsed.setdefault("corrections", [])
            parsed.setdefault("teaching_points", [])
            parsed.setdefault("flags", [])

        # Check for presence of expected fields
        present_fields = [field for field in expected_fields if field in parsed]
        missing_fields = [field for field in expected_fields if field not in parsed]

        # Check for old/wrong schema fields
        wrong_schema_fields = []
        if "grade" in parsed and "score" not in parsed:
            wrong_schema_fields.append("'grade' (should be 'score')")
        if "feedback" in parsed and "verdict" not in parsed:
            wrong_schema_fields.append("'feedback' (should be 'verdict')")
        if "reason" in parsed and "reasoning" not in parsed:
            wrong_schema_fields.append("'reason' (should be 'reasoning')")

        # Log schema compliance
        compliance_score = len(present_fields) / len(expected_fields) * 100
        print(f"[Grader] Schema compliance: {compliance_score:.0f}% ({len(present_fields)}/{len(expected_fields)} required fields)")

        if missing_fields:
            print(f"[Grader] ⚠️  Missing required fields: {', '.join(missing_fields)}")

        if wrong_schema_fields:
            print(f"[Grader] ⚠️  LLM used OLD SCHEMA format: {', '.join(wrong_schema_fields)}")
            print("[Grader] This indicates:")
            print("[Grader]   - Model may not support JSON mode properly")
            print("[Grader]   - Prompt may be too long (causing schema truncation)")
            print("[Grader]   - Model may have limited instruction-following capability")
            print("[Grader] Recommendation: Try a different model or reduce prompt size")

        # Validate and sanitize (now extracts reasoning + confidence)
        result = validate_and_sanitize_result(parsed)
        # Attach RAG metadata for UI (sources, counts, etc.)
        result["rag_metadata"] = rag_metadata

        # Add matching learning objectives to result
        result["matching_los"] = matching_los_info["matching_los"]
        result["lo_explanation"] = matching_los_info["explanation"]
        
        # Log reasoning and confidence for debugging
        print(f"[Grader] Grade result: score={result['score']}, confidence={result['confidence']:.2f}")
        print(f"[Grader] Reasoning: {result['reasoning'][:100]}...")
        
        return result
        
    except ValueError as e:
        error_msg = str(e)
        print(f"[Grader] Parse error: {error_msg}")
        return {
            "error": f"Failed to parse LLM response: {error_msg}",
            "score": 0,
            "percent": 0,
            "verdict": "Grading failed - could not parse response",
            "reasoning": "Parse error occurred",
            "confidence": 0.0,
            "omissions": [],
            "corrections": [],
            "teaching_points": [
                "The AI returned an invalid response format.",
                "Try again, or check your LLM configuration.",
                "If this persists, try a different model (e.g., gpt-4o-mini)."
            ],
            "flags": ["⚠️ Parse Error"],
            "matching_los": [],
            "lo_explanation": ""
        }
    except Exception as e:
        print(f"[Grader] Unexpected error: {str(e)}")
        return {
            "error": str(e),
            "score": 0,
            "percent": 0,
            "verdict": "Grading failed",
            "reasoning": f"Error: {str(e)}",
            "confidence": 0.0,
            "omissions": [],
            "corrections": [],
            "teaching_points": [
                f"Error: {str(e)}",
                "Check that your LLM is running and properly configured."
            ],
            "flags": ["⚠️ Grading Error"],
            "matching_los": [],
            "lo_explanation": ""
        }
