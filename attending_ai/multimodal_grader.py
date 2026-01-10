"""
Multimodal grading helpers for AttendingAI.
Handles OCR/caption context, vision-capable LLM calls, and masked-label prompts.
"""

import base64
import re
import sys
import traceback
from io import BytesIO
from pathlib import Path
from typing import List, Tuple, Dict

try:
    import requests
except ImportError:
    raise ImportError("requests library is required for multimodal grading.")

from aqt import mw

from .config import load_config
from .grader import (
    build_prompt,
    parse_json_response,
    validate_and_sanitize_result,
    strip_html,
)
from .grouped_feature_toggles import is_enabled as check_feature_toggle

MAX_IMAGES = 3
MAX_IMAGE_DIM = 800
MAX_IMAGE_BYTES = 1_500_000

# Color detection constants for mask extraction
RED_MASK_COLOR = (255, 126, 126)  # #FF7E7E - target labels
YELLOW_MASK_COLOR = (255, 235, 162)  # #FFEBA2 - context labels
# Tolerance value optimized for precise mask detection.
# Avoids false positives from red anatomical features (#CC0000, #AA3333, etc.)
COLOR_TOLERANCE = 10
BOX_PADDING = 24
UPSCALE_FACTOR = 4.0
MIN_BOX_SIZE = 5
HIDDEN_LABEL_FIELD = "Hidden Labels"


def _analyze_hidden_labels(hidden_labels: str) -> dict:
    """
    Analyze hidden labels to determine if this is a single or multi-label situation.

    Returns dict with:
        - 'is_multi': bool - True if multiple labels detected
        - 'label_count': int - Number of labels
        - 'labels': list - Individual labels
        - 'primary_label': str - First/primary label (for single-label or best guess)
        - 'ambiguous': bool - True if grading may be unreliable
    """
    if not hidden_labels:
        return {
            'is_multi': False,
            'label_count': 0,
            'labels': [],
            'primary_label': '',
            'ambiguous': True  # No labels = ambiguous
        }

    # Check for Field Map Script multi-label marker: "[X labels]"
    import re
    multi_marker = re.search(r'\[(\d+)\s*labels?\]', hidden_labels, re.IGNORECASE)

    # Split by semicolon (Field Map Script separator)
    if ';' in hidden_labels:
        # Remove the [X labels] marker if present
        clean_labels = re.sub(r'\s*\[\d+\s*labels?\]', '', hidden_labels).strip()
        labels = [l.strip() for l in clean_labels.split(';') if l.strip()]
    else:
        labels = [hidden_labels.strip()]

    label_count = len(labels)
    is_multi = label_count > 1 or (multi_marker is not None)

    return {
        'is_multi': is_multi,
        'label_count': label_count,
        'labels': labels,
        'primary_label': labels[0] if labels else '',
        'ambiguous': is_multi  # Multi-label = ambiguous (don't know which one is being asked)
    }


# ============================================================================
# M6: HYBRID CACHING - Color Detection and Label Extraction
# ============================================================================

def _within_color_tolerance(rgb, target, tolerance=COLOR_TOLERANCE):
    """Check if RGB color is within tolerance of target color."""
    return all(abs(int(rgb[i]) - target[i]) <= tolerance for i in range(3))


def _find_color_boxes(img, target_color):
    """
    Find bounding boxes of connected regions matching target color.
    Uses flood-fill algorithm from Field Map Script.

    Args:
        img: PIL Image object (will be converted to RGB)
        target_color: Tuple of (R, G, B) values

    Returns:
        List of (x1, y1, x2, y2) bounding boxes
    """
    import collections

    pix = img.convert("RGB")
    w, h = pix.size
    p = pix.load()
    visited = [[False] * h for _ in range(w)]
    boxes = []

    for x in range(w):
        for y in range(h):
            if visited[x][y]:
                continue
            if not _within_color_tolerance(p[x, y], target_color):
                visited[x][y] = True
                continue

            # Flood-fill to find connected region
            q = collections.deque()
            q.append((x, y))
            visited[x][y] = True
            minx = maxx = x
            miny = maxy = y

            while q:
                cx, cy = q.popleft()
                for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nx, ny = cx + dx, cy + dy
                    if 0 <= nx < w and 0 <= ny < h and not visited[nx][ny]:
                        visited[nx][ny] = True
                        if _within_color_tolerance(p[nx, ny], target_color):
                            minx = min(minx, nx)
                            maxx = max(maxx, nx)
                            miny = min(miny, ny)
                            maxy = max(maxy, ny)
                            q.append((nx, ny))

            # Only keep boxes of minimum size
            if (maxx - minx + 1) >= MIN_BOX_SIZE and (maxy - miny + 1) >= MIN_BOX_SIZE:
                boxes.append((minx, miny, maxx, maxy))

    return boxes


def _crop_and_prepare(base_img, box, padding=BOX_PADDING):
    """
    Crop region from image with padding and preprocessing for OCR.

    Args:
        base_img: PIL Image (source with visible labels)
        box: Tuple of (x1, y1, x2, y2)
        padding: Pixels to add around the box

    Returns:
        Preprocessed PIL Image ready for OCR
    """
    try:
        from PIL import Image, ImageEnhance
    except ImportError:
        return None

    x1, y1, x2, y2 = box
    w, h = base_img.size

    # Apply padding
    x1 = max(0, x1 - padding)
    y1 = max(0, y1 - padding)
    x2 = min(w - 1, x2 + padding)
    y2 = min(h - 1, y2 + padding)

    crop = base_img.crop((x1, y1, x2, y2))
    crop = crop.convert("L")  # Grayscale
    crop = ImageEnhance.Contrast(crop).enhance(1.8)  # Boost contrast

    # Upscale for better OCR on small text
    if UPSCALE_FACTOR != 1.0:
        new_w = max(1, int(crop.width * UPSCALE_FACTOR))
        new_h = max(1, int(crop.height * UPSCALE_FACTOR))
        crop = crop.resize((new_w, new_h), Image.LANCZOS)

    return crop


def _clean_ocr_text(text):
    """Clean and filter OCR output."""
    if not text:
        return ""
    text = re.sub(r'[•—–\-]+', ' ', text)
    text = text.strip().strip("`'\"""''")
    text = re.sub(r'\s+', ' ', text)
    text = text.strip()
    # Filter by length - discard tiny or too long
    if len(text) < 2 or len(text) > 50:
        return ""
    return text


def _postprocess_labels(labels):
    """Filter and clean extracted labels."""
    cleaned = []
    for lab in labels:
        # Split on punctuation that might separate multiple OCR results
        lab = re.split(r"['''\""",;]", lab)[0].strip()
        if len(lab) < 2:  # Discard tiny
            continue
        if len(lab) > 50:  # Discard long/garbage
            continue
        cleaned.append(lab)
    return cleaned


def _extract_first_image_path(html_field):
    """Extract the first image src from an HTML field."""
    if not html_field:
        return None
    m = re.search(r'src=["\']([^"\']+)["\']', html_field, flags=re.IGNORECASE)
    if m:
        return m.group(1)
    # Maybe it's just a filename
    return html_field.strip() if html_field.strip() else None


def _load_image_for_extraction(path_str):
    """Load an image (handles SVG rasterization)."""
    try:
        from PIL import Image
        from io import BytesIO

        media_dir = None
        try:
            media_dir = Path(mw.col.media.dir()) if mw and mw.col else None
        except Exception:
            pass

        p = Path(path_str)
        if not p.is_absolute() and media_dir:
            p = media_dir / path_str

        if not p.exists():
            return None

        if p.suffix.lower() == ".svg":
            try:
                import cairosvg
                png_bytes = cairosvg.svg2png(url=str(p))
                return Image.open(BytesIO(png_bytes))
            except Exception as e:
                print(f"[Multimodal] SVG rasterization failed: {e}")
                return None
        else:
            return Image.open(p)

    except Exception as e:
        print(f"[Multimodal] Could not load image {path_str}: {e}")
        return None


def _ensure_hidden_labels_field(note):
    """Create 'Hidden Labels' field if it doesn't exist in the note type."""
    try:
        mm = mw.col.models
        m = note.note_type()
        field_names = [f["name"] for f in m["flds"]]

        if HIDDEN_LABEL_FIELD not in field_names:
            new_field = mm.new_field(HIDDEN_LABEL_FIELD)
            mm.add_field(m, new_field)
            mm.save(m)
            print(f"[Multimodal] Created '{HIDDEN_LABEL_FIELD}' field in note type")
            return True
        return False
    except Exception as e:
        print(f"[Multimodal] Could not ensure Hidden Labels field: {e}")
        return False


def _extract_labels_from_mask(mask_path, source_path, cfg, deck_id=None):
    """
    Extract hidden labels using color detection + OCR + M10 LLM correction.
    This is the core M6 hybrid extraction logic from Field Map Script.

    Args:
        mask_path: Path/filename of Question Mask image (SVG/PNG with colored boxes)
        source_path: Path/filename of source Image (with visible labels)
        cfg: Config dict (for tesseract path and M10 settings)
        deck_id: Optional Anki deck ID for M10 RAG/vocabulary context

    Returns:
        List of extracted label strings
    """
    # Load images
    mask_img = _load_image_for_extraction(mask_path)
    source_img = _load_image_for_extraction(source_path)

    if not mask_img or not source_img:
        return []

    # Find red boxes in mask
    boxes = _find_color_boxes(mask_img, RED_MASK_COLOR)
    if not boxes:
        print("[Multimodal] No red mask boxes found")
        return []

    print(f"[Multimodal] Found {len(boxes)} red mask boxes")

    # Set up pytesseract if path configured
    try:
        import pytesseract
        tesseract_path = cfg.get("tesseract_path", "")
        if tesseract_path and Path(tesseract_path).exists():
            pytesseract.pytesseract.tesseract_cmd = tesseract_path
    except ImportError:
        print("[Multimodal] pytesseract not available for label extraction")
        return []

    # M10: Pre-fetch deck vocabulary and RAG context (shared across all boxes)
    vocab = []
    rag_context = ""
    ocr_correction_enabled = cfg.get("enable_ocr_correction", True)
    quality_threshold = cfg.get("ocr_quality_threshold", 0.5)

    if deck_id and ocr_correction_enabled:
        # Get vocabulary from other cards in this deck
        vocab = _get_deck_vocabulary(deck_id)

        # Get RAG context from uploaded materials
        try:
            from .materials_manager import retrieve_relevant_materials
            rag_context, _ = retrieve_relevant_materials(
                deck_id=deck_id,
                query="anatomical medical terminology labels structures",
                top_k=3
            )
            if rag_context:
                print(f"[Multimodal] M10: Loaded RAG context ({len(rag_context)} chars)")
        except Exception as e:
            print(f"[Multimodal] M10: Could not load RAG context: {e}")

    labels = []
    for i, box in enumerate(boxes):
        # Crop from SOURCE image (where labels are visible), not the mask
        crop = _crop_and_prepare(source_img, box)
        if crop is None:
            continue

        # Use existing _ocr_multi_pass function for OCR
        text = _ocr_multi_pass(crop)
        quality_score = _score_ocr_quality(text)

        # M10: Check if LLM correction is needed
        if ocr_correction_enabled and text:
            should_correct, reasons = _should_correct_ocr(text, quality_score, quality_threshold)

            if should_correct:
                print(f"[Multimodal] M10: Box {i+1} suspicious OCR: '{text}' - {reasons}")

                corrected = _llm_correct_ocr(text, deck_id, rag_context, vocab, cfg)

                if _validate_ocr_correction(text, corrected):
                    text = corrected

        text = _clean_ocr_text(text)
        if text:
            labels.append(text)
            print(f"[Multimodal] Box {i+1}: Final label '{text}'")

    labels = _postprocess_labels(labels)
    return labels


def _get_or_extract_hidden_labels(card, note, question_html, cfg):
    """
    Get hidden labels from cache or extract on-demand (M6 hybrid approach).

    First checks "Hidden Labels" field. If empty and mask mode detected,
    extracts labels using color detection and caches result.

    First grading: ~3-4 seconds to extract and cache
    Subsequent gradings: instant (reads from cache)

    Args:
        card: Anki card object
        note: Anki note object
        question_html: Raw question HTML
        cfg: Config dict

    Returns:
        String of hidden labels (semicolon-separated if multiple)
    """
    # M9 FIX: Entry logging with flush for reliable debug output
    print("[Multimodal] >>> ENTERING _get_or_extract_hidden_labels")
    sys.stdout.flush()

    # M9 FIX: Get actual field names from note type first
    field_names = []
    try:
        model = note.note_type()
        field_names = [f['name'] for f in model['flds']]
        print(f"[Multimodal] Available fields: {field_names}")

        # Also log note.keys() for additional debug info
        try:
            note_keys = list(note.keys())
            print(f"[Multimodal] note.keys(): {note_keys}")
        except Exception as ke:
            print(f"[Multimodal] note.keys() failed: {ke}")

    except Exception as e:
        print(f"[Multimodal] Field enumeration failed: {e}")
        print(traceback.format_exc())

    # M9 FIX: Case-insensitive matching against actual field names
    # Normalize candidate names for comparison (lowercase, no spaces)
    hidden_label_patterns = ["hiddenlabels", "hiddenlabel", "hidden labels", "hidden label"]

    # M10: Get settings for cache validation
    ocr_correction_enabled = cfg.get("enable_ocr_correction", True)
    quality_threshold = cfg.get("ocr_quality_threshold", 0.5)

    for actual_name in field_names:
        normalized = actual_name.lower().replace(" ", "")
        if normalized in [p.replace(" ", "") for p in hidden_label_patterns]:
            try:
                cached = note[actual_name].strip()
                if cached:
                    cached = strip_html(cached)
                    print(f"[Multimodal] Found cached labels in '{actual_name}': {cached[:50]}...")

                    # M10 CACHE VALIDATION: Check quality of cached label and correct if needed
                    if ocr_correction_enabled:
                        quality = _score_ocr_quality(cached)
                        should_correct, reasons = _should_correct_ocr(cached, quality, quality_threshold)

                        # Debug logging
                        print(f"[Multimodal] M10: Cache validation - quality={quality:.2f}, should_correct={should_correct}, reasons={reasons}")

                        if should_correct:
                            print(f"[Multimodal] M10: Cached label has low quality ({quality:.2f}): {reasons}")

                            # Get context for correction
                            deck_id = None
                            try:
                                deck_id = card.did if card else None
                            except Exception:
                                pass

                            vocab = []
                            rag_context = ""

                            if deck_id:
                                vocab = _get_deck_vocabulary(deck_id)
                                try:
                                    from .materials_manager import retrieve_relevant_materials
                                    rag_context, _ = retrieve_relevant_materials(
                                        deck_id=deck_id,
                                        query="anatomical medical terminology labels structures",
                                        top_k=3
                                    )
                                except Exception:
                                    pass

                            # M10 ENHANCEMENT: Retry logic for insufficient corrections
                            # If first attempt doesn't improve quality enough, try again with stronger prompt
                            corrected = None
                            original_score = _score_ocr_quality(cached)

                            for attempt in range(2):  # Max 2 attempts
                                attempt_corrected = _llm_correct_ocr(cached, deck_id, rag_context, vocab, cfg, retry_attempt=attempt)

                                if _validate_ocr_correction(cached, attempt_corrected):
                                    corrected = attempt_corrected
                                    break
                                else:
                                    corrected_score = _score_ocr_quality(attempt_corrected)
                                    quality_delta = corrected_score - original_score

                                    # If first attempt made SOME progress but not enough, try again
                                    if attempt == 0 and 0 < quality_delta < 0.05:
                                        print(f"[Multimodal] M10: First attempt insufficient (Δquality={quality_delta:+.2f}), retrying with enhanced prompt...")
                                        continue
                                    else:
                                        print(f"[Multimodal] M10: Correction rejected after {attempt + 1} attempt(s), using original cached label")
                                        break

                            if corrected and _validate_ocr_correction(cached, corrected):
                                # Update cache with corrected value
                                try:
                                    note[actual_name] = corrected
                                    mw.col.update_note(note)
                                    print(f"[Multimodal] M10: Updated cache with corrected label: '{corrected}'")
                                    return corrected
                                except Exception as e:
                                    print(f"[Multimodal] M10: Could not update cache: {e}")
                                    return corrected  # Still return corrected value

                    return cached
                else:
                    print(f"[Multimodal] Field '{actual_name}' exists but is empty")
            except Exception as e:
                print(f"[Multimodal] Error reading field '{actual_name}': {e}")
                print(traceback.format_exc())

    print("[Multimodal] No hidden labels field found in note")

    # Check if we have the required fields for extraction
    # These are standard AnKing/image occlusion field names
    # M9 FIX: Use case-insensitive matching against actual field names
    mask_patterns = ["questionmask", "question mask", "mask"]
    source_patterns = ["image", "original", "source"]

    mask_field = None
    source_field = None
    mask_field_name = None
    source_field_name = None

    for actual_name in field_names:
        normalized = actual_name.lower().replace(" ", "")
        if not mask_field and normalized in [p.replace(" ", "") for p in mask_patterns]:
            try:
                mask_field = note[actual_name]
                mask_field_name = actual_name
                print(f"[Multimodal] Found mask field: '{actual_name}'")
            except Exception as e:
                print(f"[Multimodal] Error reading mask field '{actual_name}': {e}")
        if not source_field and normalized in [p.replace(" ", "") for p in source_patterns]:
            try:
                source_field = note[actual_name]
                source_field_name = actual_name
                print(f"[Multimodal] Found source field: '{actual_name}'")
            except Exception as e:
                print(f"[Multimodal] Error reading source field '{actual_name}': {e}")

    if not mask_field or not source_field:
        # Can't extract without both fields
        print(f"[Multimodal] Missing fields for extraction - mask: {mask_field_name}, source: {source_field_name}")
        return ""

    # Extract image paths from HTML
    mask_path = _extract_first_image_path(mask_field)
    source_path = _extract_first_image_path(source_field)

    if not mask_path or not source_path:
        print(f"[Multimodal] Could not extract image paths - mask_path: {mask_path}, source_path: {source_path}")
        return ""

    print(f"[Multimodal] Extracting labels from mask (first-time, will cache)")
    print(f"[Multimodal] Mask: {mask_path}, Source: {source_path}")

    # M10: Get deck_id for RAG/vocabulary context
    deck_id = None
    try:
        deck_id = card.did if card else None
        if deck_id:
            print(f"[Multimodal] M10: Deck ID {deck_id} for OCR correction context")
    except Exception:
        pass

    # Extract labels using color detection + OCR + M10 LLM correction
    labels = _extract_labels_from_mask(mask_path, source_path, cfg, deck_id=deck_id)

    if labels:
        label_text = "; ".join(labels)
        try:
            # Ensure field exists and cache the result
            field_created = _ensure_hidden_labels_field(note)
            if field_created:
                # Refresh note after field creation
                note = mw.col.get_note(note.id)

            note[HIDDEN_LABEL_FIELD] = label_text
            mw.col.update_note(note)
            print(f"[Multimodal] Cached labels: {labels}")
        except Exception as e:
            print(f"[Multimodal] Could not cache labels: {e}")
            print(traceback.format_exc())

        return label_text

    print("[Multimodal] No labels extracted from mask")
    return ""


def check_multimodal_support() -> Tuple[bool, str]:
    """Return whether the configured model likely supports images."""
    # M3: Read from feature toggles as single source of truth
    if not check_feature_toggle("enable_image_understanding"):
        return False, "Image understanding disabled in Features Tab."

    if not check_feature_toggle("use_vision_llm"):
        return True, "Vision LLM disabled; using OCR-only mode."

    cfg = load_config()

    model = (cfg.get("llm_model") or "").lower()
    service = (cfg.get("llm_service") or "").lower()

    keywords = [
        "gpt-4o",
        "gpt-4.1",
        "omni",
        "vision",
        "claude-3",
        "haiku",
        "sonnet",
        "gemini-1.5",
        "llava",
        "qwen",
        "gemma3",
    ]

    if any(k in model for k in keywords):
        return True, f"Vision enabled for model '{model}' ({service or 'custom'})."

    return True, "Configured model may not support images; falling back to OCR if vision fails."


def _extract_image_paths(question_html: str) -> List[Path]:
    media_dir = None
    try:
        media_dir = Path(mw.col.media.dir()) if mw and mw.col else None
    except Exception:
        media_dir = None

    sources = re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', question_html or "", flags=re.IGNORECASE)
    paths: List[Path] = []
    for src in sources:
        p = Path(src)
        if not p.is_absolute() and media_dir:
            p = media_dir / src
        if p.exists():
            paths.append(p)
    return paths[:MAX_IMAGES]


def _rasterize_if_svg(path: Path) -> bytes | None:
    """Rasterize SVG to PNG bytes if possible."""
    # VISION FIX: Check file content, not just extension (Anki IO files may not have .svg extension)
    try:
        content = path.read_bytes()
        # Check if content starts with SVG markers
        content_start = content[:200].decode('utf-8', errors='ignore').strip().lower()
        is_svg = content_start.startswith('<svg') or '<svg ' in content_start or 'xmlns' in content_start and 'svg' in content_start

        if not is_svg and path.suffix.lower() != ".svg":
            return None

        print(f"[Multimodal] Detected SVG content in {path.name}, rasterizing to PNG...")

        # Try cairosvg first
        try:
            import cairosvg
            png_bytes = cairosvg.svg2png(url=str(path))
            print(f"[Multimodal] SVG rasterized successfully using cairosvg ({len(png_bytes)} bytes)")
            return png_bytes
        except ImportError:
            print("[Multimodal] cairosvg not available, trying PIL with svglib...")

        # Fallback: Try svglib + PIL
        try:
            from svglib.svglib import svg2rlg
            from reportlab.graphics import renderPM
            from io import BytesIO
            drawing = svg2rlg(path)
            png_bytes = renderPM.drawToString(drawing, fmt='PNG')
            print(f"[Multimodal] SVG rasterized successfully using svglib ({len(png_bytes)} bytes)")
            return png_bytes
        except Exception as e:
            print(f"[Multimodal] svglib rasterization failed: {e}")

    except Exception as e:
        print(f"[Multimodal] SVG detection/rasterization failed for {path}: {e}")

    return None


def _encode_image(path: Path) -> Tuple[str, bytes]:
    """Load and resize image, returning data URL and raw bytes for providers that need base64."""
    try:
        from PIL import Image
    except Exception:
        data = path.read_bytes()
        b64 = base64.b64encode(data[:MAX_IMAGE_BYTES]).decode("ascii")
        return f"data:image/*;base64,{b64}", data[:MAX_IMAGE_BYTES]

    # If SVG, rasterize first
    svg_png = _rasterize_if_svg(path)
    if svg_png:
        try:
            img = Image.open(BytesIO(svg_png))
        except Exception:
            img = None
    else:
        img = None

    try:
        if img is None:
            img = Image.open(path)
        img.thumbnail((MAX_IMAGE_DIM, MAX_IMAGE_DIM))

        # VISION FIX: Convert RGBA to RGB before saving as JPEG (JPEG doesn't support transparency)
        if img.mode in ('RGBA', 'LA', 'P'):
            print(f"[Multimodal] Converting {img.mode} image to RGB for JPEG compatibility")
            # Create white background
            rgb_img = Image.new('RGB', img.size, (255, 255, 255))
            # Paste with alpha channel as mask if available
            if img.mode == 'RGBA':
                rgb_img.paste(img, mask=img.split()[3])  # Use alpha channel as mask
            elif img.mode == 'LA':
                rgb_img.paste(img, mask=img.split()[1])  # Use alpha from LA
            else:  # P mode
                rgb_img.paste(img)
            img = rgb_img

        buf = BytesIO()
        img.save(buf, format="JPEG", quality=85)
        data = buf.getvalue()
    except Exception as e:
        # VISION FIX: Don't send raw SVG on failure - check content type first
        print(f"[Multimodal] ERROR: Failed to process image {path.name}: {e}")
        print(f"[Multimodal] This may indicate image corruption or unsupported format")
        data = path.read_bytes()

        # Check if data is SVG - if so, reject it (vision models can't handle SVG)
        try:
            content_start = data[:200].decode('utf-8', errors='ignore').strip().lower()
            if content_start.startswith('<svg') or '<svg ' in content_start:
                print(f"[Multimodal] ERROR: Image is SVG but could not be converted to raster format.")
                print(f"[Multimodal] This should not happen if cairosvg is installed.")
                # Return empty bytes to prevent 500 error - caller will handle gracefully
                raise Exception(f"SVG image could not be processed: {path.name}")
        except UnicodeDecodeError:
            pass  # Binary image format, proceed normally

    if len(data) > MAX_IMAGE_BYTES:
        data = data[:MAX_IMAGE_BYTES]

    b64 = base64.b64encode(data).decode("ascii")
    return f"data:image/jpeg;base64,{b64}", data


def _run_ocr(paths: List[Path], cfg: dict) -> str:
    """
    Extract text from images using Tesseract with improved preprocessing.

    Improvements (Task 1 & 2):
    - Multiple PSM modes (6: block, 7: single line)
    - Contrast enhancement and binarization
    - Multiple thresholds and inverted images
    - Character whitelisting for better accuracy
    """
    # M3: Check feature toggle for OCR mode
    if not check_feature_toggle("use_image_ocr"):
        return ""

    try:
        import pytesseract
        from PIL import Image, ImageEnhance, ImageOps
    except Exception as e:
        print(f"[Multimodal] OCR unavailable: {e}")
        return ""

    if cfg.get("tesseract_path"):
        pytesseract.pytesseract.tesseract_cmd = cfg.get("tesseract_path")

    texts: List[str] = []
    for path in paths:
        try:
            # Load image
            data = None
            if path.suffix.lower() == ".svg":
                data = _rasterize_if_svg(path)
                if data:
                    img = Image.open(BytesIO(data))
                else:
                    img = Image.open(path)
            else:
                img = Image.open(path)

            # Run enhanced OCR with multiple passes
            text = _ocr_multi_pass(img)
            text = (text or "").strip()
            if text:
                texts.append(text)
        except Exception as e:
            print(f"[Multimodal] OCR failed for {path}: {e}")
            continue

    return "\n".join(texts)


def _is_red_heavy_image(img) -> bool:
    """
    M9 FIX: Detect if an image has significant red content (anatomical images).
    Returns True if image is red-heavy and needs special preprocessing.
    """
    try:
        if img.mode != "RGB":
            img = img.convert("RGB")

        # Sample pixels to determine color distribution
        pixels = list(img.getdata())
        if not pixels:
            return False

        # Sample at most 1000 pixels for efficiency
        sample_size = min(1000, len(pixels))
        step = max(1, len(pixels) // sample_size)
        sampled = pixels[::step]

        red_heavy_count = 0
        for r, g, b in sampled:
            # Pixel is "red-heavy" if red channel dominates
            # Red is at least 30% higher than average of green/blue
            avg_gb = (g + b) / 2
            if r > 100 and r > avg_gb * 1.3:
                red_heavy_count += 1

        # If more than 20% of pixels are red-heavy, the image needs special handling
        ratio = red_heavy_count / len(sampled)
        return ratio > 0.2

    except Exception:
        return False


def _convert_red_reduced_grayscale(img):
    """
    M9 FIX: Convert image to grayscale while reducing red channel influence.
    This helps Tesseract process anatomical images with red backgrounds.

    Uses weighted grayscale: emphasizes green/blue, de-emphasizes red.
    """
    try:
        from PIL import Image

        if img.mode != "RGB":
            img = img.convert("RGB")

        r, g, b = img.split()

        # Method 1: Replace red with green (removes red influence)
        # This effectively makes red areas appear as green, which converts to medium gray
        no_red = Image.merge("RGB", (g, g, b))
        gray = no_red.convert("L")

        return gray

    except Exception:
        # Fallback to standard grayscale
        return img.convert("L")


def _score_ocr_quality(text: str) -> float:
    """
    M9 FIX: Score the quality of OCR output.
    Returns a score from 0.0 (garbage) to 1.0 (clean text).

    Checks for:
    - Reasonable length
    - Letter/digit ratio
    - Consecutive consonants (sign of garbled text)
    - Special character ratio
    - Word structure (vowel presence, nonsense patterns)
    """
    if not text or len(text.strip()) < 2:
        return 0.0

    text = text.strip()
    length = len(text)

    # Length penalty - very short or very long is suspicious
    if length < 3:
        length_score = 0.3
    elif length > 100:
        length_score = 0.7
    else:
        length_score = 1.0

    # Letter/digit ratio - good text has mostly letters/digits
    alnum_count = sum(1 for c in text if c.isalnum())
    alnum_ratio = alnum_count / length if length > 0 else 0
    alnum_score = min(1.0, alnum_ratio * 1.2)  # Bonus for high alnum

    # Consecutive consonants check (e.g., "7ae", "SERS Nd PP" = bad)
    import re

    # FIX 6: Check for 4+ consecutive consonants (severe issue)
    consonant_runs_severe = re.findall(r'[bcdfghjklmnpqrstvwxyzBCDFGHJKLMNPQRSTVWXYZ]{4,}', text)
    consonant_penalty = len(consonant_runs_severe) * 0.15

    # FIX 6: Also check for 3 consecutive consonants at word START (common OCR error)
    words_for_consonants = re.findall(r'\b[a-zA-Z]+', text)
    for word in words_for_consonants:
        if len(word) >= 3:
            first_three = word[:3].lower()
            # Check if all three are consonants AND not a valid cluster
            valid_clusters = {'str', 'spr', 'scr', 'thr', 'chr', 'shr', 'spl',
                             'phr', 'sch', 'squ', 'psy', 'pne', 'gly', 'rhy'}
            if all(c in 'bcdfghjklmnpqrstvwxz' for c in first_three):
                if first_three not in valid_clusters:
                    consonant_penalty += 0.15  # Add extra penalty for suspicious start

    # Digit-letter mixing penalty (e.g., "7ae" = bad)
    mixed_runs = re.findall(r'\d[a-zA-Z]|[a-zA-Z]\d', text)
    mixed_penalty = len(mixed_runs) * 0.1

    # M10 FIX: Word structure analysis - detect nonsense words
    words = re.findall(r'[a-zA-Z]+', text)
    nonsense_penalty = 0.0
    for word in words:
        word_lower = word.lower()
        if len(word_lower) >= 3:
            # Check if word has at least one vowel (real words usually do)
            has_vowel = any(c in 'aeiouy' for c in word_lower)
            if not has_vowel:
                nonsense_penalty += 0.15

            # Check for unlikely consonant clusters at word start
            # Patterns like "mcg", "bcf", "dgf" are garbled OCR artifacts
            if len(word_lower) >= 3:
                first_three = word_lower[:3]
                consonants = 'bcdfghjklmnpqrstvwxz'
                # Three consonants with no common patterns = likely garbage
                if (all(c in consonants for c in first_three) and
                    first_three not in {'str', 'spr', 'scr', 'thr', 'chr', 'shr', 'spl',
                                        'phr', 'sch', 'squ', 'psy', 'pne', 'gly', 'rhy'}):
                    nonsense_penalty += 0.2

            # FIX 5: Check vowel ratio per word (Real medical terms typically have 35-50% vowels)
            if len(word_lower) >= 5:  # Only check words long enough to matter
                vowel_count = sum(1 for c in word_lower if c in 'aeiouy')
                vowel_ratio = vowel_count / len(word_lower)

                if vowel_ratio < 0.30:  # Less than 30% vowels
                    nonsense_penalty += 0.20
                elif vowel_ratio < 0.20:  # Extremely low vowels
                    nonsense_penalty += 0.35

            # FIX 4: Detect repeated character patterns (OCR artifacts like "CECCUSUSE", "wwi", "EEe")
            # Check for same character appearing 3+ times in a row or alternating patterns
            if len(word_lower) >= 4:
                # Pattern 1: Same char 3+ times (e.g., "EEE", "CCC")
                if re.search(r'(.)\1{2,}', word_lower):
                    nonsense_penalty += 0.35  # Increased from 0.2

                # FIX 4: Check for near-alternating patterns (less strict than exact 6-char)
                # Pattern: A-B-A-B or similar within a word
                for i in range(len(word_lower) - 3):
                    if word_lower[i] == word_lower[i+2] and word_lower[i+1] == word_lower[i+3]:
                        # E.g., "CECE" in "CECCUSUSE"
                        nonsense_penalty += 0.25
                        break

    # FIX 7: Stricter caps ratio threshold (medical terms rarely exceed 25% caps)
    if len(text) > 10:
        caps_count = sum(1 for c in text if c.isupper())
        letters_count = sum(1 for c in text if c.isalpha())
        if letters_count > 0:
            caps_ratio = caps_count / letters_count
            # Stricter threshold: medical terms rarely exceed 25% caps
            if caps_ratio > 0.30:
                nonsense_penalty += 0.25  # Increased from 0.15
            elif caps_ratio > 0.50:
                nonsense_penalty += 0.40  # Severe case

    # FIX 3: Detect any unexpected case transitions in words
    words_split = text.split()
    for word in words_split:
        if len(word) > 2:
            # Check for case transitions that aren't proper noun capitalization
            # Valid: "Superior" (Title), "DNA" (all caps), "pH" (known exception)
            # Invalid: "AdDuction", "mcGe", "aDNA"
            has_unexpected_transition = False

            # Pattern 1: Lowercase → Uppercase mid-word (not at start)
            if re.search(r'[a-z][A-Z]', word):
                # Whitelist known patterns like "pH", "pCO2"
                if word not in {'pH', 'pCO2', 'pO2', 'mRNA', 'tRNA', 'cDNA'}:
                    has_unexpected_transition = True

            # Pattern 2: Multiple case transitions (like "AdDuction")
            transitions = len(re.findall(r'[a-z][A-Z]|[A-Z][a-z]', word))
            if transitions > 1:  # More than one transition = suspicious
                has_unexpected_transition = True

            if has_unexpected_transition:
                nonsense_penalty += 0.25

    # M10 FIX: Penalize all-lowercase gibberish patterns (e.g., "mcge", "t7cell")
    # Real terms usually have proper capitalization or are single words
    if re.search(r'\b[a-z]+[0-9]+[a-z]+\b', text):  # Pattern like "t7cell"
        nonsense_penalty += 0.15

    # FIX 2: Detect concatenated words (e.g., "Pulmonarybi")
    if re.search(r'[a-z]{3,}[A-Z][a-z]{2,}', text):
        nonsense_penalty += 0.3

    # Also check for lowercase word followed by capitalized word without space
    if re.search(r'[a-z]{2,}[A-Z][a-z]{2,}', text) and ' ' not in text:
        nonsense_penalty += 0.25

    # FIX 1: Calculate final score with multiplicative penalties for compounding issues
    base_score = (length_score * 0.3 + alnum_score * 0.7)

    # Apply multiplicative penalties for compounding issues
    total_penalty = consonant_penalty + mixed_penalty + nonsense_penalty
    penalty_multiplier = max(0.0, 1.0 - min(0.95, total_penalty * 1.5))  # Amplify penalties

    score = base_score * penalty_multiplier
    return max(0.0, min(1.0, score))


def _ocr_multi_pass(img) -> str:
    """
    Run OCR with multiple preprocessing strategies and pick the best result.

    M9 FIX: Added red-channel desaturation for anatomical images.

    Strategies:
    - Standard grayscale (for normal images)
    - Red-reduced grayscale (for red-heavy anatomical images)
    - Binarized with thresholds 170 and 200
    - Inverted binarized images
    - Contrast-enhanced versions
    """
    try:
        import pytesseract
        from PIL import ImageEnhance, ImageOps
    except ImportError:
        return ""

    # M9 FIX: Detect if image is red-heavy (anatomical)
    is_red_heavy = _is_red_heavy_image(img)
    if is_red_heavy:
        print("[Multimodal] M9: Red-heavy image detected, using red-reduced preprocessing")

    # Prepare grayscale versions
    img_gray_standard = img.convert("L")

    # M9 FIX: Also prepare red-reduced grayscale for red-heavy images
    if is_red_heavy:
        img_gray_reduced = _convert_red_reduced_grayscale(img)
    else:
        img_gray_reduced = None

    # Character whitelist for common text (can be expanded)
    whitelist = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-()[]., "

    # PSM modes: 6 = uniform block, 7 = single text line
    psm_modes = [6, 7]
    # Binarization thresholds
    thresholds = [170, 200]

    candidates = []

    # Process both standard and red-reduced grayscale
    grayscale_images = [("standard", img_gray_standard)]
    if img_gray_reduced is not None:
        grayscale_images.append(("red-reduced", img_gray_reduced))

    for gray_name, img_gray in grayscale_images:
        img_enhanced = ImageEnhance.Contrast(img_gray).enhance(1.8)

        for psm in psm_modes:
            config = f"--psm {psm} -c tessedit_char_whitelist={whitelist}"

            try:
                # 1. Raw enhanced image
                text = pytesseract.image_to_string(img_enhanced, config=config)
                if text and text.strip():
                    candidates.append((text.strip(), gray_name))

                # 2. Binarized versions
                for thresh in thresholds:
                    # Binarize
                    binarized = img_enhanced.point(lambda x: 255 if x > thresh else 0, mode="1").convert("L")
                    text = pytesseract.image_to_string(binarized, config=config)
                    if text and text.strip():
                        candidates.append((text.strip(), gray_name))

                    # 3. Inverted binarized
                    inverted = ImageOps.invert(binarized)
                    text = pytesseract.image_to_string(inverted, config=config)
                    if text and text.strip():
                        candidates.append((text.strip(), gray_name))
            except Exception as e:
                # Continue with other passes if one fails
                continue

    if not candidates:
        return ""

    # M9 FIX: Use quality scoring to pick best result, not just longest
    best_text = ""
    best_score = -1

    for text, source in candidates:
        quality = _score_ocr_quality(text)
        # Bonus for length (longer text is usually more complete)
        length_bonus = min(0.2, len(text) / 200)
        # Slight preference for red-reduced results on red-heavy images
        red_bonus = 0.05 if is_red_heavy and source == "red-reduced" else 0
        total_score = quality + length_bonus + red_bonus

        if total_score > best_score:
            best_score = total_score
            best_text = text

    # Log quality warning if score is low
    if best_score < 0.5 and best_text:
        print(f"[Multimodal] M9 WARNING: OCR quality low ({best_score:.2f}), result may be unreliable: '{best_text[:30]}...'")

    return best_text


# ============================================================================
# M10: LLM-ASSISTED OCR CORRECTION
# ============================================================================

def _should_correct_ocr(text: str, quality_score: float, threshold: float = 0.5) -> Tuple[bool, List[str]]:
    """
    M10: Determine if OCR output should be sent to LLM for correction.

    Uses quality score and heuristics to detect suspicious/garbled OCR.

    Args:
        text: OCR output text
        quality_score: Quality score from _score_ocr_quality() (0.0-1.0)
        threshold: Quality threshold below which to trigger correction

    Returns:
        tuple: (should_correct: bool, reasons: list[str])
    """
    if not text or not text.strip():
        return True, ["empty"]

    text = text.strip()
    reasons = []

    # Threshold-based check
    if quality_score < threshold:
        reasons.append(f"low_quality({quality_score:.2f}<{threshold})")

    # Bracket artifacts (common OCR error)
    bracket_count = sum(1 for c in text if c in '[]{}|')
    if bracket_count > 2:
        reasons.append(f"excess_brackets({bracket_count})")

    # Low letter ratio (anatomical terms should be mostly letters)
    letters = sum(1 for c in text if c.isalpha())
    if len(text) > 3 and letters / len(text) < 0.5:
        reasons.append(f"low_letter_ratio({letters}/{len(text)})")

    # Mixed case artifacts (like "AdDuction" - aAa or AaA patterns)
    mixed_case = re.findall(r'[a-z][A-Z][a-z]|[A-Z][a-z][A-Z]', text)
    if len(mixed_case) > 1:
        reasons.append(f"mixed_case({len(mixed_case)})")

    # M10 FIX: Check for suspicious hyphenated patterns like "Pes-Vellit-lal-7"
    # Real medical terms have hyphens, but multiple short segments with mixed case/digits is suspicious
    hyphenated_parts = text.split('-')
    if len(hyphenated_parts) > 2:  # More than 2 parts = suspicious
        # Check if parts look nonsensical (mixed case, short, ends with digits)
        suspicious_parts = 0
        for part in hyphenated_parts:
            part_clean = part.strip()
            if len(part_clean) <= 4:  # Very short segment
                suspicious_parts += 1
            elif re.search(r'[a-z][A-Z]|[A-Z][a-z][A-Z]', part_clean):  # Mixed case in segment
                suspicious_parts += 1
            elif re.search(r'\d+$', part_clean):  # Ends with digits
                suspicious_parts += 1

        if suspicious_parts >= 2:
            reasons.append(f"suspicious_hyphenation({len(hyphenated_parts)}parts,{suspicious_parts}suspicious)")

    # M10 FIX: Check for concatenated words without proper spacing
    # Pattern: lowercase word immediately followed by uppercase word with no space
    # Examples: "Pulmonarybi" = "Pulmonary" + "bi" (should be "Pulmonary Bi" or separate words)
    concat_pattern = re.findall(r'[a-z]{3,}[A-Z][a-z]+', text)
    if concat_pattern:
        reasons.append(f"concatenated_words({len(concat_pattern)})")

    # FIX 8: Detect vowel scarcity (mirrors scoring check)
    words_for_vowel_check = re.findall(r'[a-zA-Z]+', text)
    for word in words_for_vowel_check:
        if len(word) >= 5:
            vowel_count = sum(1 for c in word.lower() if c in 'aeiouy')
            vowel_ratio = vowel_count / len(word)
            if vowel_ratio < 0.30:
                reasons.append(f"vowel_scarcity({word}:{vowel_ratio:.2f})")
                break

    # Digit-letter mixing patterns (unlikely in medical terms)
    unlikely_patterns = [
        (r'\d[a-zA-Z]\d', "digit-letter-digit"),
        (r'[a-zA-Z]\d[a-zA-Z]', "letter-digit-letter"),
        (r'^[\]\[\}\{]+', "starts_with_brackets"),
        (r'[\]\[\}\{]+$', "ends_with_brackets"),
    ]
    for pattern, name in unlikely_patterns:
        if re.search(pattern, text):
            reasons.append(f"pattern:{name}")

    # Very short results
    if len(text) < 3:
        reasons.append("too_short")

    # Very long single words (likely garbled)
    for word in text.split():
        if len(word) > 30:
            reasons.append(f"word_too_long({len(word)})")
            break

    return len(reasons) > 0, reasons


# M10: Session cache for deck vocabulary (avoid re-scanning)
_deck_vocabulary_cache: Dict[int, List[str]] = {}

# Common stopwords to filter out when extracting vocabulary from text fields
_STOPWORDS = {
    'the', 'a', 'an', 'is', 'are', 'was', 'were', 'be', 'been', 'being',
    'have', 'has', 'had', 'do', 'does', 'did', 'will', 'would', 'could',
    'should', 'may', 'might', 'must', 'shall', 'can', 'need', 'dare',
    'ought', 'used', 'to', 'of', 'in', 'for', 'on', 'with', 'at', 'by',
    'from', 'as', 'into', 'through', 'during', 'before', 'after', 'above',
    'below', 'between', 'under', 'again', 'further', 'then', 'once', 'here',
    'there', 'when', 'where', 'why', 'how', 'all', 'each', 'few', 'more',
    'most', 'other', 'some', 'such', 'no', 'nor', 'not', 'only', 'own',
    'same', 'so', 'than', 'too', 'very', 'just', 'and', 'but', 'if', 'or',
    'because', 'until', 'while', 'although', 'though', 'after', 'before',
    'what', 'which', 'who', 'whom', 'this', 'that', 'these', 'those', 'am',
    'it', 'its', 'they', 'them', 'their', 'we', 'us', 'our', 'you', 'your',
    'he', 'him', 'his', 'she', 'her', 'hers', 'i', 'me', 'my', 'myself',
}


def _extract_medical_terms(text: str) -> List[str]:
    """
    M10: Extract likely medical/anatomical terms from text content.

    Looks for:
    - Capitalized words/phrases (proper nouns like "Left Hepatic Duct")
    - Multi-word terms (2-4 words)
    - Filters out common stopwords and short words

    Args:
        text: Raw text content from card fields

    Returns:
        list: Extracted medical terms
    """
    if not text:
        return []

    # Strip HTML tags
    text = re.sub(r'<[^>]+>', ' ', text)
    # Remove special characters but keep spaces and hyphens
    text = re.sub(r'[^\w\s\-]', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()

    terms = []

    # Pattern 1: Capitalized multi-word phrases (e.g., "Left Hepatic Duct", "Superior Vena Cava")
    # Matches 2-4 consecutive capitalized words
    cap_phrases = re.findall(r'\b([A-Z][a-z]+(?:\s+[A-Z][a-z]+){1,3})\b', text)
    for phrase in cap_phrases:
        if len(phrase) >= 5 and len(phrase) <= 50:
            # Check it's not all stopwords
            words = phrase.lower().split()
            if not all(w in _STOPWORDS for w in words):
                terms.append(phrase)

    # Pattern 2: Single capitalized words that might be anatomical terms
    # (longer words, not at sentence start)
    words = text.split()
    for i, word in enumerate(words):
        # Skip if it's the first word (likely sentence start capitalization)
        if i == 0:
            continue
        # Check if capitalized and reasonably long
        if word and word[0].isupper() and len(word) >= 5:
            clean_word = re.sub(r'[^\w]', '', word)
            if clean_word.lower() not in _STOPWORDS and len(clean_word) >= 5:
                terms.append(clean_word)

    # Pattern 3: Hyphenated medical terms (e.g., "pre-synaptic", "intra-abdominal")
    hyphenated = re.findall(r'\b([a-zA-Z]+-[a-zA-Z]+(?:-[a-zA-Z]+)?)\b', text)
    for term in hyphenated:
        if len(term) >= 6:
            terms.append(term)

    # Pattern 4: Words ending in common medical suffixes
    medical_suffixes = ('itis', 'osis', 'ectomy', 'otomy', 'plasty', 'scopy',
                        'graphy', 'gram', 'ology', 'oma', 'pathy', 'trophy',
                        'cyte', 'blast', 'clast', 'phil', 'phage')
    for word in words:
        clean_word = re.sub(r'[^\w]', '', word).lower()
        if any(clean_word.endswith(suffix) for suffix in medical_suffixes):
            if len(clean_word) >= 5:
                terms.append(word.strip('.,;:!?'))

    return terms


def _get_deck_vocabulary(deck_id: int, limit: int = 100) -> List[str]:
    """
    M10: Extract vocabulary from ALL cards in the deck (image AND text cards).
    Provides rich context for LLM correction - showing what terms are common.

    Sources (in priority order):
    1. Hidden Labels fields (exact anatomical terms from image cards)
    2. Answer/Back fields (definitions and explanations)
    3. Question/Front fields (questions often contain key terms)
    4. Extra fields (additional context)

    Uses session-level caching to avoid re-scanning deck on every OCR correction.

    Args:
        deck_id: Anki deck ID
        limit: Maximum number of terms to return

    Returns:
        list: Unique anatomical/medical terms from this deck
    """
    global _deck_vocabulary_cache

    # Check session cache first
    if deck_id in _deck_vocabulary_cache:
        return _deck_vocabulary_cache[deck_id]

    try:
        # Get deck name for query
        deck_name = mw.col.decks.get(deck_id).get("name", "")
        if not deck_name:
            return []

        # Find all card IDs in this deck (and subdecks)
        card_ids = mw.col.find_cards(f'"deck:{deck_name}"')

        # Separate vocabularies by source (for prioritization)
        hidden_labels_vocab = set()  # Highest priority
        answer_vocab = set()          # High priority
        question_vocab = set()        # Medium priority

        # Field name patterns to scan
        hidden_label_patterns = ["hiddenlabels", "hiddenlabel"]
        answer_patterns = ["back", "answer", "response", "definition"]
        question_patterns = ["front", "question", "prompt", "text"]
        extra_patterns = ["extra", "notes", "explanation"]

        # Limit scan to first 500 cards for performance
        for cid in card_ids[:500]:
            try:
                card = mw.col.get_card(cid)
                note = card.note()

                for field_name in note.keys():
                    normalized = field_name.lower().replace(" ", "").replace("_", "")
                    field_value = note[field_name].strip()

                    if not field_value:
                        continue

                    # Source 1: Hidden Labels (exact terms, highest priority)
                    if normalized in hidden_label_patterns:
                        # Parse labels (may be semicolon-separated)
                        clean_text = re.sub(r'\s*\[\d+\s*labels?\]', '', field_value)
                        clean_text = re.sub(r'<[^>]+>', '', clean_text)  # Strip HTML
                        for label in clean_text.replace("[", "").replace("]", "").split(";"):
                            label = label.strip()
                            # Filter out markers like "2 labels"
                            if label and not re.match(r'^\d+\s*labels?$', label, re.IGNORECASE):
                                if 2 <= len(label) <= 50:
                                    hidden_labels_vocab.add(label)

                    # Source 2: Answer/Back fields (extract medical terms)
                    elif normalized in answer_patterns:
                        terms = _extract_medical_terms(field_value)
                        for term in terms:
                            if 3 <= len(term) <= 50:
                                answer_vocab.add(term)

                    # Source 3: Question/Front fields
                    elif normalized in question_patterns:
                        terms = _extract_medical_terms(field_value)
                        for term in terms:
                            if 3 <= len(term) <= 50:
                                question_vocab.add(term)

                    # Source 4: Extra fields
                    elif normalized in extra_patterns:
                        terms = _extract_medical_terms(field_value)
                        for term in terms:
                            if 4 <= len(term) <= 50:
                                answer_vocab.add(term)

            except Exception:
                continue

        # Combine vocabularies with priority (hidden labels first)
        # Remove duplicates while preserving priority order
        all_vocab = []
        seen_lower = set()

        # Add hidden labels first (highest quality)
        for term in sorted(hidden_labels_vocab):
            if term.lower() not in seen_lower:
                all_vocab.append(term)
                seen_lower.add(term.lower())

        # Add answer terms
        for term in sorted(answer_vocab):
            if term.lower() not in seen_lower:
                all_vocab.append(term)
                seen_lower.add(term.lower())

        # Add question terms
        for term in sorted(question_vocab):
            if term.lower() not in seen_lower:
                all_vocab.append(term)
                seen_lower.add(term.lower())

        # Limit total
        sorted_vocab = all_vocab[:limit]

        # Cache for session
        _deck_vocabulary_cache[deck_id] = sorted_vocab

        if sorted_vocab:
            print(f"[Multimodal] M10: Extracted {len(sorted_vocab)} vocabulary terms from deck "
                  f"(labels: {len(hidden_labels_vocab)}, answers: {len(answer_vocab)}, "
                  f"questions: {len(question_vocab)})")

        return sorted_vocab

    except Exception as e:
        print(f"[Multimodal] M10: Could not extract deck vocabulary: {e}")
        return []


def _clean_llm_correction(text: str) -> str:
    """
    M10: Clean up LLM correction response.

    Removes markdown formatting, quotes, and explanatory prefixes.
    Returns empty string if response appears to be explanation rather than label.
    """
    if not text:
        return ""

    # Strip markdown formatting
    text = re.sub(r'\*\*([^*]+)\*\*', r'\1', text)  # Remove **bold**
    text = re.sub(r'\*([^*]+)\*', r'\1', text)      # Remove *italic*
    text = text.strip('"\'`""''')                   # Remove quotes

    # Remove explanatory prefixes
    prefixes_to_remove = [
        "the corrected term is",
        "the correct term is",
        "corrected:",
        "answer:",
        "the label is",
        "this appears to be",
    ]
    text_lower = text.lower()
    for prefix in prefixes_to_remove:
        if text_lower.startswith(prefix):
            text = text[len(prefix):].strip()
            break

    # Strip leading/trailing punctuation that might remain
    text = text.strip('.:,;-')

    # FIX 4: Reject if response is too long (likely explanation, not just the term)
    # Use stricter threshold: anatomical terms rarely exceed 35-40 chars
    if len(text) > 40:
        return ""

    # FIX 4: Also check if response has excessive words (explanations have 5+ words)
    word_count = len(text.split())
    if word_count > 5:
        return ""

    # Reject if starts with "I " (explanation)
    if text.startswith("I ") or text.startswith("It "):
        return ""

    return text.strip()


def _validate_ocr_correction(original: str, corrected: str) -> bool:
    """
    M10: Validate that a correction is actually better than the original.

    Accepts correction if:
    - Quality score improves, OR
    - Original quality was very low AND correction passes basic sanity checks

    Args:
        original: Original OCR text
        corrected: LLM-suggested correction

    Returns:
        bool: True if correction should be accepted
    """
    if not corrected or corrected == original:
        return False

    # Normalize case comparison to avoid rejecting "T7 cell" vs "t7cell"
    if corrected.lower().replace(" ", "") == original.lower().replace(" ", ""):
        print(f"[Multimodal] M10: Rejected correction (same normalized text): "
              f"'{original}' -> '{corrected}'")
        return False

    # Score both
    original_score = _score_ocr_quality(original)
    corrected_score = _score_ocr_quality(corrected)

    # Accept if quality improved
    if corrected_score > original_score:
        print(f"[Multimodal] M10: Accepted correction (quality improved): "
              f"'{original}' ({original_score:.2f}) -> '{corrected}' ({corrected_score:.2f})")
        return True

    # M10 FIX: Be more trusting of LLM when original was very garbled
    # If original quality was poor (<0.7) AND corrected isn't worse, trust the LLM
    if original_score < 0.7 and corrected_score >= original_score:
        # Additional sanity checks for the correction
        has_vowel = any(c in 'aeiouyAEIOUY' for c in corrected if c.isalpha())
        reasonable_length = 2 <= len(corrected) <= 50
        not_garbled = corrected_score >= 0.5

        if has_vowel and reasonable_length and not_garbled:
            print(f"[Multimodal] M10: Accepted correction (original garbled, LLM trusted): "
                  f"'{original}' ({original_score:.2f}) -> '{corrected}' ({corrected_score:.2f})")
            return True

    # M10 FIX: Accept if LLM made a significant structural change (suggesting meaningful correction)
    # E.g., "mcge t7cell" -> "T7 cell" - different word structure even if scores are similar
    # ENHANCEMENT: Require at least SOME quality improvement or very low original score
    original_words = set(original.lower().split())
    corrected_words = set(corrected.lower().split())

    # Calculate quality improvement
    quality_improvement = corrected_score - original_score

    if original_words != corrected_words and corrected_score >= 0.5:
        # Check if corrected looks more like proper text (has spaces, proper casing)
        orig_has_spaces = ' ' in original.strip()
        corr_has_spaces = ' ' in corrected.strip()

        # Accept structural improvements if:
        # 1. Quality improved by at least 0.05, OR
        # 2. Original was very poor (<0.5) and we added spaces/changed words, OR
        # 3. Original lacked spaces but corrected has them (structural fix)
        meaningful_improvement = (
            quality_improvement >= 0.05 or
            (original_score < 0.5 and len(original_words - corrected_words) > 0) or
            (not orig_has_spaces and corr_has_spaces and original_score < 0.6)
        )

        if meaningful_improvement:
            print(f"[Multimodal] M10: Accepted correction (structural improvement, Δquality={quality_improvement:+.2f}): "
                  f"'{original}' ({original_score:.2f}) -> '{corrected}' ({corrected_score:.2f})")
            return True
        else:
            print(f"[Multimodal] M10: Rejected correction (insufficient improvement, Δquality={quality_improvement:+.2f}): "
                  f"'{original}' ({original_score:.2f}) -> '{corrected}' ({corrected_score:.2f})")
            return False

    print(f"[Multimodal] M10: Rejected correction (no improvement): "
          f"'{original}' ({original_score:.2f}) -> '{corrected}' ({corrected_score:.2f})")
    return False


def _llm_correct_ocr(text: str, deck_id: int, rag_context: str, vocab: List[str], cfg: dict, retry_attempt: int = 0) -> str:
    """
    M10: Use LLM to correct garbled OCR text with contextual assistance.

    Args:
        text: Garbled OCR text to correct
        deck_id: Anki deck ID (for logging)
        rag_context: Relevant chunks from uploaded materials
        vocab: List of vocabulary terms from this deck
        cfg: Config dict with LLM settings
        retry_attempt: Retry attempt number (0 = first try, 1 = retry with enhanced prompt)

    Returns:
        Corrected text (or original if correction fails/rejected)
    """
    # Check if OCR correction is enabled
    if not cfg.get("enable_ocr_correction", True):
        return text

    try:
        # M10 ENHANCEMENT: Use fuzzy matching to find vocabulary terms similar to garbled text
        # This prioritizes likely corrections (e.g., "Plescic" → "Pelvic" gets higher priority)
        import difflib

        # M10 ENHANCEMENT: Filter out low-quality vocabulary terms to avoid suggesting garbled text
        # Score each vocabulary term by similarity to garbled text AND quality
        scored_vocab = []
        text_lower = text.lower()
        for term in vocab:
            # Use SequenceMatcher for fuzzy similarity (0.0 to 1.0)
            similarity = difflib.SequenceMatcher(None, text_lower, term.lower()).ratio()

            # CRITICAL: Also check vocabulary term quality to exclude garbled terms
            # Don't suggest terms that themselves have quality issues
            term_quality = _score_ocr_quality(term)

            # Exclude exact matches with low quality (prevents suggesting same garbled text)
            if similarity > 0.95 and term_quality < 0.8:
                print(f"[Multimodal] M10: Excluding low-quality vocab term: '{term}' (quality={term_quality:.2f})")
                continue

            scored_vocab.append((similarity, term, term_quality))

        # Sort by similarity (descending) and take top 30 high-quality terms
        scored_vocab.sort(reverse=True, key=lambda x: x[0])

        # Include high-similarity terms first, then pad with general vocabulary
        prioritized_vocab = [term for score, term, quality in scored_vocab[:30]]
        vocab_str = ", ".join(prioritized_vocab) if prioritized_vocab else "None available"

        # Log top similarity matches for debugging
        top_matches = scored_vocab[:5]
        if top_matches and top_matches[0][0] > 0.3:
            matches_str = ", ".join([f"{term} ({score:.2f}, Q={quality:.2f})" for score, term, quality in top_matches if score > 0.3])
            print(f"[Multimodal] M10: Top vocabulary matches for '{text}': {matches_str}")

        # M10 ENHANCEMENT: Enhanced prompt for retry attempts
        if retry_attempt == 0:
            # First attempt: Standard prompt
            prompt = f"""You are correcting OCR errors from anatomical/medical image labels.

The OCR extracted this garbled text: "{text}"

Context from uploaded course materials:
{rag_context if rag_context else "No materials available."}

Other labels in this deck (sorted by similarity): {vocab_str}

Common OCR errors include:
- Brackets [] appearing as letters or at start/end
- Mixed case like "AdD" instead of "Add"
- Numbers mixed with letters like "0" for "O" or "1" for "l"
- Missing spaces between words ("PsoasMajor" instead of "Psoas Major")
- Trailing noise artifacts

What is the most likely correct anatomical/medical term?
Reply with ONLY the corrected label (1-4 words max), nothing else.
If you cannot determine the term, reply with the original text exactly."""
        else:
            # Retry attempt: More aggressive correction prompt
            prompt = f"""You are correcting OCR errors from anatomical/medical image labels. IMPORTANT: Fix ALL errors, not just minor ones.

The OCR extracted this SEVERELY GARBLED text: "{text}"

Context from uploaded course materials:
{rag_context if rag_context else "No materials available."}

Other labels in this deck (sorted by similarity to the garbled text): {vocab_str}

CRITICAL: Look for character substitution errors where letters are swapped or replaced:
- "Plescic" might be "Pelvic" (l→e, s→l, extra c)
- "crnilcavity" might be "cranial cavity" (n→a, missing space)
- "Abdominalcavity" needs a space: "Abdominal cavity"

Check the vocabulary list above for the MOST SIMILAR term that makes anatomical sense.

What is the correct anatomical/medical term? Reply with ONLY the corrected label (1-4 words max), nothing else."""

        # Prepare LLM request
        messages = [{"role": "user", "content": prompt}]

        # Use lightweight model if configured, otherwise use main model
        ocr_model = cfg.get("ocr_correction_model") or cfg.get("llm_model", "")
        ocr_url = cfg.get("llm_url", "")

        if not ocr_url or not ocr_model:
            print("[Multimodal] M10: LLM not configured for OCR correction")
            return text

        # Make LLM call with timeout
        headers = {"Content-Type": "application/json"}
        api_key = cfg.get("api_key", "")
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        payload = {
            "model": ocr_model,
            "messages": messages,
            "temperature": 0.1,  # Low for deterministic correction
            "max_tokens": 50
        }

        # Retry logic with increasing timeout
        last_error = None
        timeouts = [30, 60, 90]  # Increasing timeouts

        for timeout in timeouts:
            try:
                print(f"[Multimodal] M10: Calling LLM for OCR correction (timeout={timeout}s)...")
                response = requests.post(ocr_url, json=payload, headers=headers, timeout=timeout)

                if response.status_code == 200:
                    result = response.json()
                    corrected = result.get("choices", [{}])[0].get("message", {}).get("content", "").strip()

                    # Clean up LLM response
                    corrected = _clean_llm_correction(corrected)

                    # Log OCR correction results
                    if corrected == text:
                        print(f"[Multimodal] LLM returned text unchanged: '{text}'")
                    elif not corrected:
                        print(f"[Multimodal] LLM response was empty or invalid after cleaning")

                    if corrected and corrected != text:
                        print(f"[Multimodal] LLM suggested: '{text}' -> '{corrected}'")
                        return corrected

                    return text
                else:
                    last_error = f"HTTP {response.status_code}"

            except requests.exceptions.Timeout:
                last_error = f"Timeout ({timeout}s)"
                print(f"[Multimodal] LLM timeout ({timeout}s), retrying...")
                continue
            except Exception as e:
                last_error = str(e)
                break

        if last_error:
            print(f"[Multimodal] M10: LLM correction failed: {last_error}")

        return text

    except Exception as e:
        print(f"[Multimodal] M10: OCR correction error: {e}")
        return text


def _call_caption_api(url: str, api_key: str, data_url: str) -> str:
    """Optional caption endpoint for users who configure one."""
    if not url:
        return ""

    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    payload = {"image": data_url}
    try:
        resp = requests.post(url, headers=headers, json=payload, timeout=45)
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, dict):
            return data.get("caption") or data.get("description") or ""
    except Exception as e:
        print(f"[Multimodal] Caption API error: {e}")
    return ""


def _detect_mask_mode(question_html: str, question_text: str, card, cfg: dict) -> bool:
    """Detect masked-label style cards."""
    try:
        if card and cfg.get("force_mask_tag"):
            note_tags = getattr(card.note(), "tags", [])
            if cfg["force_mask_tag"] in note_tags:
                return True
    except Exception:
        pass

    has_images = bool(re.search(r"<img", question_html or "", re.IGNORECASE))
    if has_images and (not question_text or len(question_text.strip()) < 20):
        return True
    return False


def _build_image_context(mask_mode: bool, ocr_text: str, caption: str, official_answer: str) -> str:
    """
    Build context string for LLM grading with M7 label disambiguation.

    For single-label cards: Strict matching against THE expected label
    For multi-label cards: Warn about ambiguity, use cautious grading
    """
    parts = []
    if mask_mode:
        # M7: Analyze labels to determine single vs multi-label situation
        label_info = _analyze_hidden_labels(official_answer)

        if label_info['is_multi']:
            # Multi-label: Ambiguous situation - be cautious
            parts.append(
                "IMAGE TASK: This card has MULTIPLE labels in the Hidden Labels field. "
                "This means we cannot determine which SPECIFIC label is being tested on this card. "
                "Grade conservatively: The student's answer should match ONE of the expected labels. "
                "If the student names a different label that exists in the image but is NOT in the expected list, "
                "give partial credit (2-3/5) with feedback that they may have identified a different structure."
            )
            parts.append(f"Expected labels (one of these): {', '.join(label_info['labels'])}")
            parts.append(
                "NOTE: For accurate grading, the Hidden Labels field should contain only the SPECIFIC "
                "label being tested on this card, not all labels from the image."
            )
        elif label_info['label_count'] == 1:
            # Single-label: Strict matching
            parts.append(
                "IMAGE TASK: The image contains a masked/blank label. Grade ONLY whether the student "
                "correctly named the SPECIFIC hidden label. Accept close synonyms and minor spelling variations. "
                "Do NOT accept other labels that might be visible elsewhere in the image - only the specific expected label counts."
            )
            parts.append(f"Expected label: {label_info['primary_label']}")
        elif label_info['ambiguous']:
            # No labels - very ambiguous
            parts.append(
                "IMAGE TASK: The image appears to have masked labels, but the expected answer is not specified. "
                "Grade based on whether the student's answer seems reasonable for an anatomical/medical label task. "
                "Be lenient as we cannot verify the exact expected answer."
            )
        else:
            # Fallback to original behavior
            parts.append(
                "IMAGE TASK: The image contains masked/blank labels. Grade ONLY whether the student named the hidden label(s) under the masks. "
                "Do NOT invent a different task. Accept close synonyms for the hidden label(s)."
            )
            if official_answer:
                parts.append(f"Expected label(s): {strip_html(official_answer)}")

    if caption:
        parts.append(f"Image caption: {caption}")
    if ocr_text:
        parts.append(f"Image text/OCR: {ocr_text}")
    return "\n".join(parts)


def _attach_images_to_messages(messages: List[Dict], images: List[Dict]) -> List[Dict]:
    if not images:
        return messages
    new_messages = []
    for msg in messages:
        if msg.get("role") != "user":
            new_messages.append(msg)
            continue
        content = msg.get("content", "")
        parts = [{"type": "text", "text": content}]
        for img in images:
            parts.append({"type": "image_url", "image_url": {"url": img["data_url"]}})
        new_messages.append({"role": "user", "content": parts})
    return new_messages


def call_llm_multimodal(messages: List[Dict], cfg: dict) -> str:
    """Send a multimodal request to an OpenAI-compatible endpoint."""
    llm_url = (cfg.get("llm_url") or "").strip()
    llm_model = (cfg.get("llm_model") or "").strip()

    if not llm_url or not llm_model:
        raise Exception("LLM configuration incomplete for multimodal call.")

    headers = {"Content-Type": "application/json"}
    if cfg.get("api_key"):
        headers["Authorization"] = f"Bearer {cfg['api_key']}"

    payload = {
        "model": llm_model,
        "messages": messages,
        "temperature": float(cfg.get("llm_temperature", 0.0)),
        "max_tokens": int(cfg.get("llm_max_tokens", 1500)),
        "response_format": {"type": "json_object"},
        "seed": 42,
    }

    resp = requests.post(llm_url, headers=headers, json=payload, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    return data["choices"][0]["message"]["content"]


def call_ollama_multimodal(messages: List[Dict], cfg: dict, images: List[Dict]) -> str:
    """
    Send a multimodal request to Ollama native /api/chat with base64 images.
    Each user message gets the images array attached.
    """
    llm_url = (cfg.get("llm_url") or "").strip()
    llm_model = (cfg.get("llm_model") or "").strip()
    if not llm_url or not llm_model:
        raise Exception("LLM configuration incomplete for Ollama multimodal call.")

    # VISION FIX: Check if model supports vision (common vision models)
    vision_models = ['llava', 'bakllava', 'llava-phi3', 'moondream', 'cogvlm', 'minicpm-v']
    model_lower = llm_model.lower()
    is_vision_model = any(vm in model_lower for vm in vision_models)

    if not is_vision_model:
        raise Exception(
            f"Model '{llm_model}' does not appear to support vision. "
            f"Please use a vision-capable model like 'llava:13b', 'llava:7b', or 'bakllava'. "
            f"Install with: ollama pull llava:13b"
        )

    # Convert messages to Ollama format (content stays string; attach images on user message)
    ollama_msgs = []
    for msg in messages:
        entry = {"role": msg.get("role", "user"), "content": msg.get("content", "")}
        if msg.get("role") == "user":
            # Base64 encode raw bytes
            img_list = []
            for img in images:
                raw = img.get("raw")
                if raw:
                    img_list.append(base64.b64encode(raw).decode("ascii"))
            if img_list:
                entry["images"] = img_list
        ollama_msgs.append(entry)

    # VISION FIX: Remove "format": "json" - causes 500 errors with vision models
    # Vision models need freedom to describe images before formatting JSON
    payload = {
        "model": llm_model,
        "messages": ollama_msgs,
        "stream": False,
        "options": {
            "temperature": float(cfg.get("llm_temperature", 0.0)),
            "num_predict": int(cfg.get("llm_max_tokens", 1500)),
        },
    }

    # Ensure native endpoint
    chat_url = llm_url
    if "/v1/chat/completions" in chat_url:
        chat_url = chat_url.replace("/v1/chat/completions", "/api/chat")
    elif chat_url.rstrip("/").endswith("/api/chat"):
        chat_url = chat_url
    else:
        chat_url = chat_url.rstrip("/") + "/api/chat"

    # VISION FIX: Add debug logging to diagnose 500 errors
    print(f"[Multimodal] Payload summary: {len(ollama_msgs)} messages, {len(images)} images")
    for i, msg in enumerate(ollama_msgs):
        has_imgs = "images" in msg
        img_count = len(msg.get("images", []))
        print(f"[Multimodal]   Message {i}: role={msg['role']}, has_images={has_imgs}, image_count={img_count}")
        if has_imgs and img_count > 0:
            # Print first 100 chars of first image to verify encoding
            first_img_preview = msg["images"][0][:100] if msg["images"] else ""
            print(f"[Multimodal]   First image preview (100 chars): {first_img_preview}...")

    print(f"[Multimodal] Sending request to: {chat_url}")
    resp = requests.post(chat_url, json=payload, timeout=90)

    # VISION FIX: Capture response details before raising
    if resp.status_code != 200:
        print(f"[Multimodal] ERROR: HTTP {resp.status_code}")
        try:
            error_body = resp.json()
            print(f"[Multimodal] Error response: {error_body}")
        except Exception:
            print(f"[Multimodal] Error response (raw): {resp.text[:500]}")

    resp.raise_for_status()
    data = resp.json()
    # Ollama returns {"message": {"content": "..."}}
    if "message" in data and "content" in data["message"]:
        return data["message"]["content"]
    # Fallback: try stream-like response
    if "content" in data:
        return data["content"]
    raise Exception("Unexpected response from Ollama multimodal API")


def _is_image_occlusion_card(card) -> bool:
    """
    Detect if a card is an image occlusion card that requires image-based grading.

    Checks:
    1. Note type name contains "Image Occlusion" or "IO"
    2. Has required image occlusion fields (mask fields)

    Returns False for text cards with supplementary images (e.g., cloze with image in Extra field)
    """
    if not card:
        return False

    try:
        note = card.note()
        note_type = note.note_type()
        note_type_name = note_type.get('name', '')

        # Check 1: Note type name suggests image occlusion
        if 'Image Occlusion' in note_type_name or 'IO' in note_type_name:
            return True

        # Check 2: Has image occlusion field structure (Question Mask, Image, etc.)
        field_names = [f['name'] for f in note_type['flds']]
        field_names_lower = [f.lower().replace(" ", "").replace("_", "") for f in field_names]

        # Image occlusion cards have these characteristic fields
        # M3 FIX: Be more strict - require "questionmask" specifically, not just any "mask"
        # This prevents cloze cards (which might have fields with "mask" in the name) from being detected as IO cards
        has_question_mask = any('questionmask' in f for f in field_names_lower)
        has_image_field = any('image' in f for f in field_names_lower)

        # M3 FIX: Also check that it's NOT a cloze card type
        # Cloze cards can have images in Extra field but shouldn't use multimodal grading
        note_type_name_lower = note_type_name.lower()
        is_cloze = 'cloze' in note_type_name_lower

        if has_question_mask and has_image_field and not is_cloze:
            return True

        return False

    except Exception as e:
        print(f"[Multimodal] Could not detect card type: {e}")
        return False


def is_image_occlusion_card(card) -> bool:
    """Public wrapper for UI gating of multimodal grading."""
    return _is_image_occlusion_card(card)


def grade_with_images(question, official_answer, user_answer, question_html, card=None):
    """
    Grade with images by leveraging OCR/caption context and vision-capable LLMs when available.
    Falls back to text-only grading if vision fails or is disabled.
    """
    # M9 FIX: Entry logging with flush for reliable debug output
    print("[Multimodal] >>> ENTERING grade_with_images")
    sys.stdout.flush()

    cfg = load_config()

    # Force OCR/text-only for gemma3 models (vision disabled to avoid 500s)
    if (cfg.get("llm_model") or "").lower().startswith("gemma3"):
        cfg = cfg.copy()
        cfg["use_vision_llm"] = False

    # M3: Check feature toggle as single source of truth
    if not check_feature_toggle("enable_image_understanding"):
        print("[Multimodal] Image understanding disabled in Features Tab, using text grading")
        from .grader import grade_freeform
        return grade_freeform(question, official_answer, user_answer, card=card, deck_id=getattr(card, "did", None))

    # Extract images
    image_paths = _extract_image_paths(question_html or "")
    if not image_paths:
        print("[Multimodal] No images found in question HTML, using text grading")
        from .grader import grade_freeform
        return grade_freeform(question, official_answer, user_answer, card=card, deck_id=getattr(card, "did", None))

    # M11 FIX: Check if this is actually an image occlusion card
    # Don't use multimodal grading for text cards with supplementary images (e.g., cloze with image in Extra)
    is_io_card = _is_image_occlusion_card(card)
    if not is_io_card:
        print("[Multimodal] Not an image occlusion card (likely text card with supplementary image), using text grading")
        from .grader import grade_freeform
        return grade_freeform(question, official_answer, user_answer, card=card, deck_id=getattr(card, "did", None))

    print(f"[Multimodal] Found {len(image_paths)} images in question")

    # Build context
    ocr_text = _run_ocr(image_paths, cfg)
    if ocr_text:
        print(f"[Multimodal] OCR extracted text: '{ocr_text[:100]}...'")
    else:
        print("[Multimodal] OCR returned no text")

    encoded_images = []
    for p in image_paths:
        data_url, raw_bytes = _encode_image(p)
        encoded_images.append({"path": str(p), "data_url": data_url, "raw": raw_bytes})
    caption = ""
    if cfg.get("caption_api_url"):
        caption = _call_caption_api(cfg.get("caption_api_url"), cfg.get("caption_api_key"), encoded_images[0]["data_url"][0])

    question_text = strip_html(question or "")
    mask_mode = _detect_mask_mode(question_html, question_text, card, cfg)
    print(f"[Multimodal] Mask mode: {mask_mode}")

    # M6: Use hybrid extraction with caching for hidden labels
    # First checks cache ("Hidden Labels" field), if empty extracts via color detection + OCR
    hidden_labels = ""
    if mask_mode and card:
        try:
            note = card.note()
            # Use hybrid extraction: check cache first, extract on-demand if needed
            hidden_labels = _get_or_extract_hidden_labels(card, note, question_html, cfg)
        except Exception as e:
            print(f"[Multimodal] Could not extract hidden labels: {e}")
            print(traceback.format_exc())

    # M9 FIX: Prefer hidden labels over OCR text, and log which source is used
    desired_answer = ""
    answer_source = "none"

    if hidden_labels:
        desired_answer = hidden_labels
        answer_source = "hidden_labels"
        print(f"[Multimodal] Using hidden labels field: \"{hidden_labels}\"")
    elif official_answer:
        desired_answer = official_answer
        answer_source = "official_answer"
        print(f"[Multimodal] Using official answer: \"{official_answer[:50]}...\"")
    elif ocr_text:
        # Only use OCR text as fallback if no hidden labels or official answer
        desired_answer = ocr_text
        answer_source = "ocr_text"
        print(f"[Multimodal] Using OCR text (fallback): \"{ocr_text[:50]}...\"")
    else:
        print("[Multimodal] WARNING: No answer source available")

    print(f"[Multimodal] Answer source: {answer_source}")

    # M7: Analyze and warn about label disambiguation issues
    if mask_mode and hidden_labels:
        label_info = _analyze_hidden_labels(hidden_labels)
        if label_info['is_multi']:
            print(f"[Multimodal] ⚠️  M7 WARNING: Multiple labels detected ({label_info['label_count']}): {label_info['labels']}")
            print(f"[Multimodal] ⚠️  Grading may be less accurate. For best results, edit 'Hidden Labels' to contain only the specific answer for this card.")
        elif label_info['label_count'] == 1:
            print(f"[Multimodal] ✓ Single label mode: '{label_info['primary_label']}'")
    elif mask_mode and not hidden_labels:
        print(f"[Multimodal] ⚠️  M7 WARNING: No hidden labels found. Grading will be lenient/unreliable.")

    # M1 FIX: Filter out obvious UI text that may have slipped through strip_html
    # This catches cases where button text like "Toggle Masks" gets captured as answer
    ui_keywords = ["toggle masks", "show answer", "flip card", "replay audio", "show hint", "reveal"]
    if desired_answer and any(kw in desired_answer.lower() for kw in ui_keywords):
        print(f"[Multimodal] Warning: UI text detected in answer ('{desired_answer[:50]}...'), clearing")
        desired_answer = ""

    image_context = _build_image_context(mask_mode, ocr_text, caption, desired_answer)

    # Reuse text prompt with extra image context
    messages = build_prompt(
        question,
        desired_answer,
        user_answer,
        rubric_context="",
        extra_context=image_context,
        assessment_history="",
        adaptive_rubric_guidance="",
        materials_context="",
    )

    # Decide path: vision if supported, otherwise text-only
    support_ok, support_msg = check_multimodal_support()
    model = (cfg.get("llm_model") or "").lower()
    vision_keywords = [
        "gpt-4o",
        "gpt-4.1",
        "omni",
        "vision",
        "claude-3",
        "haiku",
        "sonnet",
        "gemini-1.5",
        "llava",
        "qwen",
        "gemma3",
    ]
    # M3: Check feature toggle for vision LLM mode
    vision_attempt = check_feature_toggle("use_vision_llm") and any(k in model for k in vision_keywords)
    use_vision = support_ok and vision_attempt

    if not use_vision:
        print(f"[Multimodal] Vision disabled/unsupported: {support_msg}")
        from .grader import grade_freeform
        # M9 FIX: Use image_context as the question to provide clear task context
        # Pass card=None to prevent card parser from overwriting our constructed question
        # The image_context contains: "IMAGE TASK: ... Expected label: X"
        task_question = image_context if image_context else f"Identify the hidden label. Expected: {desired_answer}"
        print(f"[Multimodal] Fallback question: {task_question[:100]}...")
        return grade_freeform(
            task_question,
            desired_answer,
            user_answer,
            card=None,  # Don't pass card - prevents parser from overwriting our question
            deck_id=getattr(card, "did", None) if card else None,
        )

    print(f"[Multimodal] Attempting vision grading with model: {model}")

    try:
        # Use Ollama native if service looks like Ollama
        is_ollama = "ollama" in (cfg.get("llm_service") or "").lower() or "11434" in (cfg.get("llm_url") or "")
        if is_ollama:
            print("[Multimodal] Using Ollama multimodal API")
            raw = call_ollama_multimodal(messages, cfg, encoded_images)
        else:
            print("[Multimodal] Using OpenAI-compatible multimodal API")
            mm_messages = _attach_images_to_messages(messages, encoded_images)
            raw = call_llm_multimodal(mm_messages, cfg)
        parsed = parse_json_response(raw)
        result = validate_and_sanitize_result(parsed)
        print(f"[Multimodal] Grading complete - score: {result.get('score', 'N/A')}")
        return result
    except Exception as e:
        print(f"[Multimodal] Vision request failed, falling back to text: {e}")
        print(traceback.format_exc())
        from .grader import grade_freeform
        # M9 FIX: Use image_context as the question (same as non-vision fallback)
        task_question = image_context if image_context else f"Identify the hidden label. Expected: {desired_answer}"
        return grade_freeform(
            task_question,
            desired_answer,
            user_answer,
            card=None,  # Don't pass card - prevents parser from overwriting our question
            deck_id=getattr(card, "did", None) if card else None,
        )
