"""
OCR Utility module for MediTrack AI

Priority:
1. IteraCompute Qwen vision API (lightweight, works on free hosting)
2. Local EasyOCR (optional, heavy)
"""

import base64
import io
import json
import mimetypes
import os
import re
import time
import urllib.error
import urllib.request

_reader = None
EASYOCR_AVAILABLE = False

try:
    import easyocr

    EASYOCR_AVAILABLE = True
except Exception:
    easyocr = None
    EASYOCR_AVAILABLE = False

try:
    from PIL import Image
except Exception:
    Image = None


def _iteracompute_configured():
    return bool(os.getenv("ITERACOMPUTE_API_KEY", "").strip())


def ocr_backend():
    if _iteracompute_configured():
        return "qwen"
    if EASYOCR_AVAILABLE:
        return "easyocr"
    return None


def is_ocr_available():
    return ocr_backend() is not None


def get_ocr_reader():
    global _reader
    if not EASYOCR_AVAILABLE:
        raise RuntimeError("EasyOCR is not installed.")
    if _reader is None:
        _reader = easyocr.Reader(["en"], gpu=False)
    return _reader


def _compress_image_to_jpeg_bytes(image_path, max_side=1280, quality=75):
    """Shrink images before API upload to reduce tokens and rate-limit hits."""
    if Image is None:
        with open(image_path, "rb") as f:
            return f.read(), "image/jpeg"

    with Image.open(image_path) as img:
        img = img.convert("RGB")
        w, h = img.size
        scale = min(1.0, float(max_side) / float(max(w, h)))
        if scale < 1.0:
            img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=quality, optimize=True)
        return buf.getvalue(), "image/jpeg"


def _image_to_data_url(image_path):
    raw, mime = _compress_image_to_jpeg_bytes(image_path)
    encoded = base64.b64encode(raw).decode("ascii")
    return f"data:{mime};base64,{encoded}"


def _parse_json_from_text(text):
    text = (text or "").strip()
    if not text:
        return {}
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", text)
        if match:
            try:
                return json.loads(match.group(0))
            except json.JSONDecodeError:
                return {}
    return {}


def _normalize_expiry(value):
    """Convert common date formats to YYYY-MM-DD for HTML date inputs."""
    value = (value or "").strip()
    if not value:
        return ""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return value
    m = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", value)
    if m:
        d, mo, y = m.groups()
        return f"{y}-{int(mo):02d}-{int(d):02d}"
    m = re.search(r"\b(\d{1,2})[/-](\d{4})\b", value)
    if m:
        mo, y = m.groups()
        return f"{y}-{int(mo):02d}-01"
    return ""


def _read_error_body(exc):
    try:
        raw = exc.read().decode("utf-8", errors="ignore")
        data = json.loads(raw)
        err = data.get("error") or {}
        return {
            "message": err.get("message") or raw[:300],
            "code": err.get("code"),
            "type": err.get("type"),
            "raw": raw,
        }
    except Exception:
        return {"message": str(exc), "code": None, "type": None, "raw": ""}


def _call_iteracompute(payload, api_key, base_url, max_retries=4):
    """POST chat completions with backoff on 429/5xx."""
    url = f"{base_url}/chat/completions"
    last_error = None

    for attempt in range(max_retries):
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            details = _read_error_body(exc)
            last_error = details
            if exc.code == 429:
                retry_after = exc.headers.get("Retry-After")
                wait_s = int(retry_after) if retry_after and str(retry_after).isdigit() else (2 ** attempt) + 1
                wait_s = min(wait_s, 20)
                if attempt < max_retries - 1:
                    time.sleep(wait_s)
                    continue
                raise RuntimeError(
                    "Qwen API rate limit hit (429). "
                    "Wait 1–2 minutes and try again, or check your IteraCompute usage/allowance. "
                    f"Details: {details.get('message')}"
                ) from exc
            if exc.code in (500, 502, 503) and attempt < max_retries - 1:
                time.sleep((2 ** attempt) + 1)
                continue
            if exc.code == 401:
                raise RuntimeError("Invalid ITERACOMPUTE_API_KEY. Update the key in Render/.env.") from exc
            if exc.code == 403:
                raise RuntimeError(
                    "API key is not allowed for this model/Auto. "
                    "In IteraCompute console, allow the model on the key or use a key with Auto access."
                ) from exc
            msg = details.get("message") or ""
            code = details.get("code") or ""
            if exc.code == 400 and "temperature" in msg.lower():
                raise RuntimeError(
                    "Model rejected temperature. Redeploy the latest scanner fix (temperature removed)."
                ) from exc
            if code in ("insufficient_balance", "insufficient_quota") or "insufficient" in msg.lower():
                raise RuntimeError(
                    "IteraCompute balance is empty. "
                    "Recharge your account or enable wallet/pay-as-you-go at iteracompute.com, "
                    "then try scanning again. "
                    f"Details: {msg}"
                ) from exc
            raise RuntimeError(f"Qwen API error {exc.code}: {msg}") from exc
        except Exception as exc:
            last_error = {"message": str(exc)}
            if attempt < max_retries - 1:
                time.sleep((2 ** attempt) + 1)
                continue
            raise

    raise RuntimeError(f"Qwen API failed after retries: {(last_error or {}).get('message')}")


def scan_with_qwen(image_path):
    """Use IteraCompute OpenAI-compatible Qwen vision model for label OCR."""
    api_key = os.getenv("ITERACOMPUTE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ITERACOMPUTE_API_KEY is not configured.")

    # Prefer cheaper flash model to avoid rate/allowance exhaustion
    model = os.getenv("ITERACOMPUTE_MODEL", "qwen/qwen3.8-flash").strip() or "qwen/qwen3.8-flash"
    fallback_model = os.getenv("ITERACOMPUTE_FALLBACK_MODEL", "Auto").strip() or "Auto"
    base_url = os.getenv("ITERACOMPUTE_BASE_URL", "https://api.iteracompute.com/v1").rstrip("/")
    data_url = _image_to_data_url(image_path)

    prompt = (
        "You are reading a medicine package / label image. "
        "Extract fields and return ONLY valid JSON with keys: "
        "name, dosage, frequency, quantity, expiry_date, notes, raw_text. "
        "expiry_date must be YYYY-MM-DD if possible, else empty string. "
        "quantity should be a number if visible, else empty string. "
        "If a field is unknown, use an empty string. "
        "Do not invent medical advice."
    )

    def build_payload(model_id):
        # Do not send temperature — some IteraCompute models reject it with HTTP 400.
        return {
            "model": model_id,
            "max_tokens": 500,
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                }
            ],
        }

    try:
        body = _call_iteracompute(build_payload(model), api_key, base_url)
        used_model = model
    except RuntimeError as primary_error:
        # Fallback once to Auto if primary model is rate-limited / unavailable
        if "429" in str(primary_error) or "rate limit" in str(primary_error).lower():
            if fallback_model and fallback_model != model:
                body = _call_iteracompute(build_payload(fallback_model), api_key, base_url)
                used_model = fallback_model
            else:
                raise
        else:
            raise

    content = body["choices"][0]["message"]["content"]
    parsed = _parse_json_from_text(content)
    raw_text = parsed.get("raw_text") or content

    quantity = parsed.get("quantity") or ""
    if isinstance(quantity, str):
        qty_match = re.search(r"\d+", quantity)
        quantity = qty_match.group(0) if qty_match else ""

    expiry = _normalize_expiry(parsed.get("expiry_date") or "")

    return {
        "text": raw_text,
        "confidence": 0.85,
        "bounding_boxes": [],
        "raw_results": [],
        "medicine_info": {
            "name": (parsed.get("name") or "").strip() or None,
            "dosage": (parsed.get("dosage") or "").strip() or None,
            "frequency": (parsed.get("frequency") or "").strip() or None,
            "quantity": quantity or 0,
            "expiry_date": expiry or None,
            "notes": (parsed.get("notes") or "").strip() or None,
            "confidence_score": 0.85,
        },
        "backend": f"qwen:{used_model}",
    }


def scan_with_easyocr(image_path):
    reader = get_ocr_reader()
    results = reader.readtext(image_path, detail=1, paragraph=False)

    extracted_text = []
    bounding_boxes = []
    for bbox, text, confidence in results:
        if confidence > 0.5:
            extracted_text.append(text)
            bounding_boxes.append(
                {
                    "bbox": bbox,
                    "text": text,
                    "confidence": round(confidence, 2),
                }
            )

    text = "\n".join(extracted_text)
    return {
        "text": text,
        "confidence": round(
            sum(item["confidence"] for item in bounding_boxes) / len(bounding_boxes), 2
        )
        if bounding_boxes
        else 0,
        "bounding_boxes": bounding_boxes,
        "raw_results": results,
        "medicine_info": extract_medicine_info(text),
        "backend": "easyocr",
    }


def scan_medicine_label(image_path):
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Image not found: {image_path}")

    backend = ocr_backend()
    if backend == "qwen":
        return scan_with_qwen(image_path)
    if backend == "easyocr":
        return scan_with_easyocr(image_path)

    raise RuntimeError(
        "No OCR backend configured. Set ITERACOMPUTE_API_KEY for Qwen OCR, "
        "or install EasyOCR for local scanning."
    )


def extract_medicine_info(text):
    medicine_info = {
        "name": None,
        "dosage": None,
        "expiry_date": None,
        "quantity": None,
        "frequency": None,
        "notes": None,
        "confidence_score": 0,
    }

    lines = text.split("\n")
    expiry_patterns = [
        r"\b(0[1-9]|[12][0-9]|3[01])/(0[1-9]|1[0-2])/(\d{4})\b",
        r"\b(0[1-9]|1[0-2])/(\d{4})\b",
        r"\b(\d{4})-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])\b",
    ]

    for line in lines:
        line_stripped = line.strip()
        for pattern in expiry_patterns:
            if re.search(pattern, line_stripped):
                medicine_info["expiry_date"] = line_stripped
                break

        if any(
            keyword in line_stripped.lower()
            for keyword in ["dosage", "dose", "strength", "mg", "ml", "mcg"]
        ):
            if len(line_stripped) < 100:
                medicine_info["dosage"] = line_stripped

        if any(
            keyword in line_stripped.lower()
            for keyword in ["daily", "twice", "thrice", "morning", "evening", "night"]
        ):
            if len(line_stripped) < 50:
                medicine_info["frequency"] = line_stripped

    for line in lines:
        line_stripped = line.strip()
        if (
            line_stripped
            and len(line_stripped) < 100
            and not any(char.isdigit() for char in line_stripped)
        ):
            medicine_info["name"] = line_stripped
            break

    return medicine_info


OCR_AVAILABLE = is_ocr_available()
