# Field Map Script - Hidden Label Extraction

**Last Updated:** 2025-12-11
**Version:** 2.3 (with LLM-assisted OCR correction + validation)

---

## Overview

This script batch-processes Anki cards to extract hidden labels from masked images. It:

1. Scans all notes with both `Image` and `Question Mask` fields
2. Detects red mask boxes (#FF7E7E) in the Question Mask
3. Crops corresponding regions from the source Image (where labels are visible)
4. Runs multi-pass OCR with preprocessing optimizations
5. **NEW:** Uses LLM to correct garbled OCR output (intrinsic knowledge)
6. Saves extracted labels to the `Hidden Labels` field

---

## Key Features (v2.3)

| Feature | Description |
|---------|-------------|
| **DPI 300** | Optimal resolution for Tesseract OCR |
| **Multi-PSM** | Uses PSM 6 (block) and PSM 7 (single line) |
| **Multi-threshold** | Binarization at 170 and 200 for different lighting |
| **Red desaturation** | Removes red channel interference from anatomy images |
| **Quality heuristics** | Detects suspicious OCR output |
| **LLM correction** | Uses lightweight LLM to fix garbled text |
| **Markdown stripping** | Removes `**bold**`, `*italic*`, quotes from LLM output |
| **Artifact cleaning** | Removes leading/trailing dashes, fixes missing spaces |
| **Word splitting** | Splits concatenations like `planeof` → `plane of` |
| **Noise removal** | Removes trailing OCR noise like `ee`, `SIS 7` |
| **Post-correction validation** | Quality scoring ensures LLM corrections are improvements |
| **LLM warmup** | Pre-loads model into memory to prevent cold start timeouts |
| **Retry logic** | Automatic retries with increasing timeout (60s, 120s, 180s) |
| **Narrower tolerance** | TOL=12 avoids matching anatomy reds |

---

## Script to Paste in Anki Debug Console

```python
import re, collections, json
from io import BytesIO
from pathlib import Path
from aqt import mw
from PIL import Image, ImageOps, ImageEnhance
import pytesseract, cairosvg

# ============================================================================
# CONFIGURATION
# ============================================================================
IMAGE_FIELD = "Image"
QUESTION_MASK_FIELD = "Question Mask"
HIDDEN_LABEL_FIELD = "Hidden Labels"
TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"

# OCR Settings
TOL = 12            # Narrower tolerance (avoids anatomy reds)
PAD = 24            # Padding around detected box
UPSCALE = 4.0       # Scale factor for OCR
DPI = 300           # Optimal DPI for Tesseract
RED = (255, 126, 126)  # #FF7E7E mask color

# LLM Correction Settings
ENABLE_LLM_CORRECTION = True
LLM_URL = "http://localhost:11434/v1/chat/completions"  # Ollama default
LLM_MODEL = "#(LLM MODEL NAME GOES HERE)"  # Lightweight model for correction
# Alternative: LLM_URL = "https://api.openai.com/v1/chat/completions"
# Alternative: LLM_MODEL = "gpt-4o-mini"
LLM_API_KEY = ""  # Set if using OpenAI/Anthropic

# ============================================================================
# SETUP
# ============================================================================
pytesseract.pytesseract.tesseract_cmd = TESSERACT_CMD
media_dir = Path(mw.col.media.dir())

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

def first_src(html_or_path: str):
    """Extract first image source from HTML or return path as-is."""
    if not html_or_path: return None
    m = re.search(r'src=["\']([^"\']+)["\']', html_or_path, flags=re.IGNORECASE)
    return m.group(1) if m else html_or_path.strip()

def within_tol(rgb, target, tol=TOL):
    """Check if RGB color is within tolerance of target."""
    return all(abs(int(rgb[i]) - target[i]) <= tol for i in range(3))

def find_boxes(img: Image.Image, target_color):
    """Find connected regions of target color using flood-fill."""
    pix = img.convert("RGB"); w, h = pix.size; p = pix.load()
    visited = [[False]*h for _ in range(w)]; boxes = []
    for x in range(w):
        for y in range(h):
            if visited[x][y]: continue
            if not within_tol(p[x,y], target_color):
                visited[x][y] = True; continue
            q = collections.deque(); q.append((x,y)); visited[x][y] = True
            minx=maxx=x; miny=maxy=y
            while q:
                cx,cy=q.popleft()
                for dx,dy in ((1,0),(-1,0),(0,1),(0,-1)):
                    nx,ny=cx+dx, cy+dy
                    if 0<=nx<w and 0<=ny<h and not visited[nx][ny]:
                        visited[nx][ny]=True
                        if within_tol(p[nx,ny], target_color):
                            minx=min(minx,nx); maxx=max(maxx,nx)
                            miny=min(miny,ny); maxy=max(maxy,ny)
                            q.append((nx,ny))
            if (maxx-minx+1)>=5 and (maxy-miny+1)>=5:
                boxes.append((minx,miny,maxx,maxy))
    return boxes

def pad_box(box, pad, w, h):
    """Add padding to bounding box, clamped to image bounds."""
    x1,y1,x2,y2 = box
    return (max(0,x1-pad), max(0,y1-pad), min(w-1,x2+pad), min(h-1,y2+pad))

def prep_crop(img: Image.Image, box):
    """Preprocess cropped region for OCR with red desaturation."""
    crop = img.crop(box)

    # Red channel desaturation for anatomy images (M9 fix)
    if crop.mode == "RGB":
        r, g, b = crop.split()
        # Weighted grayscale emphasizing blue/green channels
        crop = Image.merge('RGB', (g, g, b)).convert('L')
    else:
        crop = crop.convert("L")

    # Contrast enhancement
    crop = ImageEnhance.Contrast(crop).enhance(2.0)

    # Upscale for better OCR
    if UPSCALE != 1.0:
        new_w = max(1, int(crop.width * UPSCALE))
        new_h = max(1, int(crop.height * UPSCALE))
        crop = crop.resize((new_w, new_h), Image.LANCZOS)

    return crop

def binarize(img: Image.Image, thresh):
    """Convert to binary image at given threshold."""
    return img.point(lambda x: 255 if x > thresh else 0, mode="1").convert("L")

def ocr_multi(img: Image.Image):
    """Multi-pass OCR with PSM 6/7, multiple thresholds, DPI 300."""
    whitelist = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-()[] "
    cfgs = [
        f"--psm 6 --dpi {DPI} -c tessedit_char_whitelist={whitelist}",
        f"--psm 7 --dpi {DPI} -c tessedit_char_whitelist={whitelist}",
    ]
    thresholds = [170, 200]
    candidates = []

    for cfg in cfgs:
        # Raw image
        candidates.append((pytesseract.image_to_string(img, config=cfg) or "").strip())
        for th in thresholds:
            # Binarized
            b = binarize(img, th)
            candidates.append((pytesseract.image_to_string(b, config=cfg) or "").strip())
            # Inverted binarized
            ib = ImageOps.invert(b)
            candidates.append((pytesseract.image_to_string(ib, config=cfg) or "").strip())

    candidates = [c for c in candidates if c]
    if not candidates:
        return ""
    return max(candidates, key=len)

def clean_text(txt: str):
    """Clean OCR output text."""
    txt = txt or ""
    txt = re.sub(r'[:\|]+', ' ', txt)
    txt = txt.strip().strip("`'\"""''")
    txt = re.sub(r'\s+', ' ', txt)

    # Remove leading/trailing dashes and whitespace artifacts
    txt = re.sub(r'^[-–—\s]+', '', txt)
    txt = re.sub(r'[-–—\s]+$', '', txt)

    # Fix missing spaces between camelCase words (e.g., "MedianPlane" -> "Median Plane")
    txt = re.sub(r'([a-z])([A-Z])', r'\1 \2', txt)

    # Fix missing spaces before parentheses (e.g., "Abduction(protraction)" -> "Abduction (protraction)")
    txt = re.sub(r'(\w)\(', r'\1 (', txt)

    # Split common word concatenations (e.g., "planeof" -> "plane of", "nerveof" -> "nerve of")
    txt = re.sub(r'(plane|nerve|vein|artery|muscle|bone|ligament|tendon|joint|fossa|canal|foramen)(of|and|the|to)\b', r'\1 \2', txt, flags=re.IGNORECASE)

    # Remove trailing short artifacts (1-3 chars after space, often OCR noise)
    txt = re.sub(r'\s+[a-zA-Z]{1,2}\s*$', '', txt)  # e.g., "Supine ee" -> "Supine"
    txt = re.sub(r'\s+[A-Z]{2,4}\s+\d+\s*$', '', txt)  # e.g., "Prone SIS 7" -> "Prone"
    txt = re.sub(r'\s+[a-z]\s+', ' ', txt)  # e.g., "Transverse a plane" -> "Transverse plane"

    return txt.strip()

# ============================================================================
# OCR QUALITY DETECTION (Heuristics)
# ============================================================================

def ocr_quality_score(text: str) -> int:
    """
    Score OCR output quality (higher = better).
    Used to compare original vs. LLM-corrected text.
    """
    if not text:
        return 0

    score = 100  # Start with perfect score

    # Penalize bracket artifacts
    bracket_count = sum(1 for c in text if c in '[]{}|')
    score -= bracket_count * 10

    # Penalize low letter ratio
    letters = sum(1 for c in text if c.isalpha())
    if len(text) > 0:
        letter_ratio = letters / len(text)
        if letter_ratio < 0.7:
            score -= int((0.7 - letter_ratio) * 50)

    # Penalize mixed case artifacts (like "AdD")
    mixed_case = len(re.findall(r'[a-z][A-Z][a-z]|[A-Z][a-z][A-Z]', text))
    score -= mixed_case * 15

    # Penalize digit-letter mixing
    digit_letter_mix = len(re.findall(r'\d[a-zA-Z]|[a-zA-Z]\d', text))
    score -= digit_letter_mix * 10

    # Penalize very short results
    if len(text.strip()) < 3:
        score -= 30

    # Penalize leading/trailing brackets
    if re.match(r'^[\]\[\}\{]', text) or re.search(r'[\]\[\}\{]$', text):
        score -= 20

    return max(0, score)

def is_suspicious_ocr(text: str) -> tuple[bool, list[str]]:
    """
    Detect if OCR output looks suspicious/garbled.
    Returns (is_suspicious, list_of_reasons).
    """
    if not text:
        return True, ["empty"]

    reasons = []

    # Check for bracket artifacts (common OCR error)
    bracket_count = sum(1 for c in text if c in '[]{}|')
    if bracket_count > 2:
        reasons.append(f"excess_brackets({bracket_count})")

    # Check letter ratio (should be mostly letters for anatomical terms)
    letters = sum(1 for c in text if c.isalpha())
    if len(text) > 3 and letters < len(text) * 0.5:
        reasons.append(f"low_letter_ratio({letters}/{len(text)})")

    # Check for digit-letter mixing patterns like "AdD" or "0CR"
    mixed_case_pattern = re.findall(r'[a-z][A-Z][a-z]|[A-Z][a-z][A-Z]', text)
    if len(mixed_case_pattern) > 1:
        reasons.append(f"mixed_case_artifacts({mixed_case_pattern})")

    # Check for unlikely character sequences
    unlikely_patterns = [
        r'\d[a-zA-Z]\d',  # digit-letter-digit like "3a4"
        r'[a-zA-Z]\d[a-zA-Z]',  # letter-digit-letter like "a3b"
        r'^[\]\[\}\{]+',  # starts with brackets
        r'[\]\[\}\{]+$',  # ends with brackets
    ]
    for pattern in unlikely_patterns:
        if re.search(pattern, text):
            reasons.append(f"unlikely_pattern({pattern})")

    # Very short results are suspicious
    if len(text.strip()) < 3:
        reasons.append("too_short")

    # Very long single "words" without spaces
    words = text.split()
    for word in words:
        if len(word) > 30:
            reasons.append(f"word_too_long({len(word)})")

    return len(reasons) > 0, reasons

# ============================================================================
# LLM CORRECTION (Intrinsic Knowledge Only for Batch Script)
# ============================================================================

LLM_TIMEOUT = 60  # Increased timeout for model loading
LLM_MAX_RETRIES = 2  # Number of retries on timeout

def warmup_llm():
    """
    Send a simple request to pre-load the model into memory.
    This prevents timeout on the first real correction request.
    """
    if not ENABLE_LLM_CORRECTION:
        return True

    try:
        import requests
        print("[LLM] Warming up model (this may take 30-60 seconds on first run)...")

        headers = {"Content-Type": "application/json"}
        if LLM_API_KEY:
            headers["Authorization"] = f"Bearer {LLM_API_KEY}"

        payload = {
            "model": LLM_MODEL,
            "messages": [{"role": "user", "content": "Reply with just 'OK'"}],
            "temperature": 0.1,
            "max_tokens": 10
        }

        response = requests.post(LLM_URL, json=payload, headers=headers, timeout=120)

        if response.status_code == 200:
            print("[LLM] Model loaded and ready!")
            return True
        else:
            print(f"[LLM] Warning: Warmup failed with status {response.status_code}")
            return False

    except Exception as e:
        print(f"[LLM] Warning: Warmup failed - {e}")
        print("[LLM] LLM correction will be skipped. Check if Ollama is running.")
        return False

def call_llm_correction(garbled_text: str, context_hint: str = "anatomical/medical") -> str:
    """
    Use lightweight LLM to correct garbled OCR text.
    Uses only intrinsic knowledge (no RAG) for batch processing.
    Includes retry logic for timeout handling.
    """
    if not ENABLE_LLM_CORRECTION:
        return garbled_text

    try:
        import requests

        prompt = f"""You are correcting OCR errors from {context_hint} image labels.

The OCR extracted this garbled text: "{garbled_text}"

This is likely an anatomical or medical term that was poorly recognized.
Common OCR errors include:
- Brackets [] appearing as letters or at start/end
- Mixed case like "AdD" instead of "Add"
- Numbers mixed with letters like "0" for "O" or "1" for "l"
- Missing spaces between words

What is the most likely correct term? Reply with ONLY the corrected label (1-4 words max), nothing else. If you cannot determine the term, reply with the original text."""

        headers = {"Content-Type": "application/json"}
        if LLM_API_KEY:
            headers["Authorization"] = f"Bearer {LLM_API_KEY}"

        payload = {
            "model": LLM_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.1,  # Low temperature for deterministic correction
            "max_tokens": 50
        }

        # Retry logic with increasing timeout
        last_error = None
        for attempt in range(LLM_MAX_RETRIES + 1):
            try:
                timeout = LLM_TIMEOUT * (attempt + 1)  # 60s, 120s, 180s
                response = requests.post(LLM_URL, json=payload, headers=headers, timeout=timeout)

                if response.status_code == 200:
                    result = response.json()
                    corrected = result.get("choices", [{}])[0].get("message", {}).get("content", "").strip()

                    # Strip markdown formatting that LLMs sometimes add
                    corrected = re.sub(r'\*\*([^*]+)\*\*', r'\1', corrected)  # Remove **bold**
                    corrected = re.sub(r'\*([^*]+)\*', r'\1', corrected)      # Remove *italic*
                    corrected = corrected.strip('"\'`""''')                   # Remove quotes

                    # Validate correction isn't garbage
                    if corrected and len(corrected) < 100 and not corrected.startswith("I "):
                        return corrected

                return garbled_text

            except requests.exceptions.Timeout:
                last_error = f"Timeout (attempt {attempt + 1}/{LLM_MAX_RETRIES + 1})"
                if attempt < LLM_MAX_RETRIES:
                    print(f"  [LLM] {last_error}, retrying...")
                continue
            except Exception as e:
                last_error = str(e)
                break

        if last_error:
            print(f"[LLM Correction] Error: {last_error}")
        return garbled_text

    except Exception as e:
        print(f"[LLM Correction] Error: {e}")
        return garbled_text

# ============================================================================
# LABEL POST-PROCESSING
# ============================================================================

def postprocess_labels(labels: list[str]) -> list[str]:
    """Clean and validate extracted labels, with LLM correction if needed."""
    cleaned = []

    for lab in labels:
        # Basic cleaning
        lab = re.split(r"['''\""",;]", lab)[0].strip()

        if len(lab) < 2: continue   # discard tiny
        if len(lab) > 50: continue  # discard long

        # Check if OCR looks suspicious
        suspicious, reasons = is_suspicious_ocr(lab)

        if suspicious and ENABLE_LLM_CORRECTION:
            print(f"  [OCR] Suspicious: '{lab}' - {reasons}")
            original_score = ocr_quality_score(lab)
            corrected = call_llm_correction(lab)

            if corrected != lab:
                corrected_score = ocr_quality_score(corrected)

                # Only accept correction if it's actually better
                if corrected_score > original_score:
                    print(f"  [LLM] Corrected: '{lab}' -> '{corrected}' (score: {original_score} -> {corrected_score})")
                    lab = corrected
                else:
                    print(f"  [LLM] Rejected correction: '{lab}' -> '{corrected}' (score: {original_score} -> {corrected_score})")

        # Final quality check - reject if still too many numbers/symbols
        letters = sum(1 for c in lab if c.isalpha())
        if letters < len(lab) * 0.4 and len(lab) > 3:
            print(f"  [OCR] Rejected (low letter ratio): '{lab}'")
            continue

        cleaned.append(lab)

    return cleaned

# ============================================================================
# NOTE PROCESSING
# ============================================================================

def ensure_field(note):
    """Ensure Hidden Labels field exists on note type."""
    mm = mw.col.models
    m = note.note_type()
    if HIDDEN_LABEL_FIELD not in [f["name"] for f in m["flds"]]:
        new_field = mm.new_field(HIDDEN_LABEL_FIELD)
        mm.add_field(m, new_field)
        mm.save(m)
        return True
    return False

def process_note(note):
    """Process a single note to extract hidden labels."""
    qmask_path = first_src(note[QUESTION_MASK_FIELD]) if QUESTION_MASK_FIELD in note else None
    image_path = first_src(note[IMAGE_FIELD]) if IMAGE_FIELD in note else None

    if not qmask_path or not image_path:
        return False, "missing image/mask"

    qmask_file = media_dir / qmask_path
    image_file = media_dir / image_path

    if not qmask_file.exists() or not image_file.exists():
        return False, "file not found"

    try:
        if qmask_file.suffix.lower() == ".svg":
            png_bytes = cairosvg.svg2png(url=str(qmask_file))
            qmask_img = Image.open(BytesIO(png_bytes))
        else:
            qmask_img = Image.open(qmask_file)
        base_img = Image.open(image_file)
    except Exception as e:
        return False, f"open/raster error {e}"

    red_boxes = find_boxes(qmask_img, RED)
    if not red_boxes:
        return False, "no red boxes"

    labels = []
    for box in red_boxes:
        pb = pad_box(box, PAD, *base_img.size)
        crop = prep_crop(base_img, pb)
        txt = ocr_multi(crop)
        txt = clean_text(txt)
        if txt:
            labels.append(txt)

    labels = postprocess_labels(labels)
    added = ensure_field(note)
    if added:
        note = mw.col.get_note(note.id)  # refresh mapping

    if labels:
        # Single-box cards: store just the label (helps M7 disambiguation)
        if len(labels) == 1:
            note[HIDDEN_LABEL_FIELD] = labels[0]
        else:
            # Multiple labels - join with separator AND add count indicator
            note[HIDDEN_LABEL_FIELD] = "; ".join(labels) + f" [{len(labels)} labels]"
        mw.col.update_note(note)
        return True, f"labels: {labels}"
    else:
        return False, "no labels OCR"

# ============================================================================
# MAIN EXECUTION
# ============================================================================

def run_all():
    """Process all notes in collection."""
    ok = fail = 0
    miss_mask = 0
    no_red = 0
    single_label = 0
    multi_label = 0
    llm_corrections = 0
    details = []

    print("=" * 60)
    print("Field Map Script v2.3 - Hidden Label Extraction")
    print("=" * 60)
    print(f"LLM Correction: {'ENABLED' if ENABLE_LLM_CORRECTION else 'DISABLED'}")
    print(f"LLM Model: {LLM_MODEL}")
    print(f"DPI: {DPI}, Tolerance: {TOL}, Upscale: {UPSCALE}x")
    print("=" * 60)

    # Warmup LLM to pre-load model into memory
    if ENABLE_LLM_CORRECTION:
        if not warmup_llm():
            print("[LLM] Continuing without LLM correction...")

    all_notes = mw.col.find_notes("")
    total = len(all_notes)

    for i, nid in enumerate(all_notes):
        if (i + 1) % 100 == 0:
            print(f"Progress: {i+1}/{total} ({(i+1)*100//total}%)")

        note = mw.col.get_note(nid)
        success, msg = process_note(note)

        if success:
            ok += 1
            if "labels: ['" in msg and msg.count("'") == 2:
                single_label += 1
            else:
                multi_label += 1
        else:
            fail += 1
            if msg == "missing image/mask":
                miss_mask += 1
            elif msg == "no red boxes":
                no_red += 1

        details.append((nid, success, msg))

    print("\n" + "=" * 60)
    print("RESULTS")
    print("=" * 60)
    print(f"Success: {ok} (single-label: {single_label}, multi-label: {multi_label})")
    print(f"Failed: {fail}")
    print(f"  - Missing image/mask: {miss_mask}")
    print(f"  - No red boxes: {no_red}")
    print(f"  - Other: {fail - miss_mask - no_red}")
    print("=" * 60)
    print("\nFirst 20 results:")
    for nid, success, msg in details[:20]:
        status = "OK" if success else "FAIL"
        print(f"  {nid}: {status} - {msg}")

run_all()
```

---

## Configuration Options

### Tesseract Path
```python
TESSERACT_CMD = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
```
Update this to match your Tesseract installation location.

### LLM Correction

**For Ollama (local, free):**
```python
ENABLE_LLM_CORRECTION = True
LLM_URL = "http://localhost:11434/v1/chat/completions"
LLM_MODEL = "llama3.2:3b"  # or "llama3.2:1b" for faster
LLM_API_KEY = ""
```

**For OpenAI (cloud, paid):**
```python
ENABLE_LLM_CORRECTION = True
LLM_URL = "https://api.openai.com/v1/chat/completions"
LLM_MODEL = "gpt-4o-mini"
LLM_API_KEY = "sk-..."  # Your API key
```

**To disable LLM correction:**
```python
ENABLE_LLM_CORRECTION = False
```

---

## How LLM Correction Works

### Heuristics for Suspicious OCR

The script detects potentially garbled OCR output using these checks:

| Check | Example Bad Output | Trigger |
|-------|-------------------|---------|
| Excess brackets | `] g AdD[` | > 2 brackets |
| Low letter ratio | `7ae3` | < 50% letters |
| Mixed case artifacts | `AdDuction` | Pattern like `aAa` |
| Digit-letter mixing | `Pr0traction` | Patterns like `3a4` |
| Too short | `ab` | < 3 characters |
| Word too long | `abcdefghij...` | > 30 chars without space |

### Correction Flow

1. **OCR extracts text** (multi-pass)
2. **Heuristics check quality**
3. **If suspicious:** Send to LLM with prompt:
   ```
   The OCR extracted this garbled text: "] g AdDGuction(protraction) a"
   What is the most likely correct term?
   ```
4. **LLM responds:** `Abduction (protraction)`
5. **Corrected text saved** to Hidden Labels

---

## Real-Time Grading Enhancement

During real-time grading (not this batch script), the system uses additional context:

| Context Source | Batch Script | Real-Time Grading |
|----------------|--------------|-------------------|
| LLM intrinsic knowledge | Yes | Yes |
| RAG uploaded materials | No | Yes |
| Deck vocabulary | No | Yes |
| Related card labels | No | Yes |

This is implemented in `multimodal_grader.py` separately.

---

## Known Limitations

1. **Multi-label cards:** Cards with multiple red boxes extract ALL labels. For accurate grading, manually edit Hidden Labels to contain only the specific answer for that card.

2. **OCR accuracy:** Even with LLM correction, some labels may be missed. Review the output and manually fix any remaining errors.

3. **LLM availability:** If Ollama isn't running or API key is invalid, correction silently falls back to raw OCR.

4. **Processing time:** LLM correction adds ~0.5-2 seconds per suspicious label. For large decks, consider disabling LLM correction for initial pass, then re-run on failed cards.

---

## Troubleshooting

### "No module named 'cairosvg'"
Install in Anki's Python:
```
Tools > Add-ons > Open Add-ons Folder > open terminal
pip install cairosvg
```

### "tesseract is not recognized"
Update `TESSERACT_CMD` to your Tesseract installation path.

### LLM correction not working
1. Check Ollama is running: `ollama serve`
2. Check model is pulled: `ollama pull llama3.2:3b`
3. Check URL and port match your setup

---

## Changelog

| Version | Date | Changes |
|---------|------|---------|
| 1.0 | 2025-12-09 | Initial script with basic OCR |
| 2.0 | 2025-12-11 | Added DPI 300, multi-PSM, multi-threshold, red desaturation, LLM correction, quality heuristics |
| 2.1 | 2025-12-11 | Fixed markdown stripping from LLM output, added leading/trailing artifact cleaning, added post-correction validation with quality scoring |
| 2.2 | 2025-12-12 | Added word concatenation splitting (planeof → plane of), trailing noise removal (ee, SIS 7), single-letter artifact removal |
| 2.3 | 2025-12-12 | Fixed LLM timeout issues: increased timeout to 60s, added warmup function to pre-load model, added retry logic with exponential backoff |