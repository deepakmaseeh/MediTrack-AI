"""
OCR Utility module for MediTrack AI

Priority:
1. Google Gemini vision API
2. IteraCompute Qwen vision API
3. Local EasyOCR (optional, heavy)
"""

import base64
import io
import json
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


def _gemini_api_keys():
    """Collect all configured Gemini keys for failover rotation."""
    keys = []
    single = os.getenv("GEMINI_API_KEY", "").strip()
    if single:
        keys.append(single)

    multi = os.getenv("GEMINI_API_KEYS", "").strip()
    if multi:
        for part in re.split(r"[,;\s]+", multi):
            part = part.strip()
            if part:
                keys.append(part)

    for i in range(2, 10):
        extra = os.getenv(f"GEMINI_API_KEY_{i}", "").strip()
        if extra:
            keys.append(extra)

    # Preserve order, remove duplicates
    unique = []
    seen = set()
    for key in keys:
        if key not in seen:
            unique.append(key)
            seen.add(key)
    return unique


def _gemini_configured():
    return bool(_gemini_api_keys())


def _iteracompute_configured():
    return bool(os.getenv("ITERACOMPUTE_API_KEY", "").strip())


def ocr_backend():
    if _gemini_configured():
        return "gemini"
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


def _parse_json_from_text(text):
    text = (text or "").strip()
    if not text:
        return {}
    # Strip markdown fences if present
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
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


def _medicine_info_from_parsed(parsed, raw_text):
    quantity = parsed.get("quantity") or ""
    if isinstance(quantity, str):
        qty_match = re.search(r"\d+", quantity)
        quantity = qty_match.group(0) if qty_match else ""
    expiry = _normalize_expiry(parsed.get("expiry_date") or "")
    return {
        "name": (parsed.get("name") or "").strip() or None,
        "dosage": (parsed.get("dosage") or "").strip() or None,
        "frequency": (parsed.get("frequency") or "").strip() or None,
        "quantity": quantity or 0,
        "expiry_date": expiry or None,
        "notes": (parsed.get("notes") or "").strip() or None,
        "confidence_score": 0.9,
    }, (parsed.get("raw_text") or raw_text)


def _ocr_prompt():
    return (
        "You are reading a medicine package / label image. "
        "Extract fields and return ONLY valid JSON with keys: "
        "name, dosage, frequency, quantity, expiry_date, notes, raw_text. "
        "expiry_date must be YYYY-MM-DD if possible, else empty string. "
        "quantity should be a number if visible, else empty string. "
        "If a field is unknown, use an empty string. "
        "Do not invent medical advice."
    )


def _gemini_request(api_key, model, payload):
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/"
        f"{model}:generateContent?key={api_key}"
    )
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        return json.loads(resp.read().decode("utf-8"))


def scan_with_gemini(image_path):
    """Use Google Gemini vision for medicine label OCR (supports multiple keys)."""
    api_keys = _gemini_api_keys()
    if not api_keys:
        raise RuntimeError("GEMINI_API_KEY is not configured.")

    model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip() or "gemini-3.5-flash-lite"
    alt_model = os.getenv("GEMINI_FALLBACK_MODEL", "gemini-2.5-flash").strip() or "gemini-2.5-flash"
    raw, mime = _compress_image_to_jpeg_bytes(image_path)
    b64 = base64.b64encode(raw).decode("ascii")
    payload = {
        "contents": [
            {
                "parts": [
                    {"text": _ocr_prompt()},
                    {"inline_data": {"mime_type": mime, "data": b64}},
                ]
            }
        ],
        "generationConfig": {"maxOutputTokens": 500},
    }

    errors = []
    body = None
    used_model = model
    used_key_index = 0

    for key_index, api_key in enumerate(api_keys):
        for model_id in [model, alt_model] if alt_model != model else [model]:
            for attempt in range(2):
                try:
                    body = _gemini_request(api_key, model_id, payload)
                    used_model = model_id
                    used_key_index = key_index
                    break
                except urllib.error.HTTPError as exc:
                    err = exc.read().decode("utf-8", errors="ignore")
                    errors.append(f"key#{key_index + 1}/{model_id}: {exc.code} {err[:160]}")
                    # Rotate to next key on quota/auth/rate issues
                    if exc.code in (401, 403, 429):
                        break
                    if exc.code == 404:
                        break  # try next model
                    if attempt == 0 and exc.code >= 500:
                        time.sleep(1.5)
                        continue
                    break
                except Exception as exc:
                    errors.append(f"key#{key_index + 1}/{model_id}: {exc}")
                    break
            if body is not None:
                break
        if body is not None:
            break

    if body is None:
        raise RuntimeError(
            "All Gemini API keys failed. "
            + " | ".join(errors[:4])
        )

    try:
        content = body["candidates"][0]["content"]["parts"][0]["text"]
    except Exception as exc:
        raise RuntimeError(f"Unexpected Gemini response: {json.dumps(body)[:300]}") from exc

    parsed = _parse_json_from_text(content)
    medicine_info, raw_text = _medicine_info_from_parsed(parsed, content)
    return {
        "text": raw_text,
        "confidence": 0.9,
        "bounding_boxes": [],
        "raw_results": [],
        "medicine_info": medicine_info,
        "backend": f"gemini:{used_model}:key{used_key_index + 1}",
    }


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


def _call_iteracompute(payload, api_key, base_url, max_retries=3):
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
            if exc.code == 429 and attempt < max_retries - 1:
                time.sleep(min(int(exc.headers.get("Retry-After") or (2 ** attempt) + 1), 15))
                continue
            msg = details.get("message") or ""
            code = details.get("code") or ""
            if code in ("insufficient_balance", "insufficient_quota") or "insufficient" in msg.lower():
                raise RuntimeError(
                    "IteraCompute balance is empty. Use GEMINI_API_KEY instead, or recharge IteraCompute."
                ) from exc
            raise RuntimeError(f"Qwen API error {exc.code}: {msg}") from exc
    raise RuntimeError(f"Qwen API failed: {(last_error or {}).get('message')}")


def scan_with_qwen(image_path):
    api_key = os.getenv("ITERACOMPUTE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ITERACOMPUTE_API_KEY is not configured.")

    model = os.getenv("ITERACOMPUTE_MODEL", "qwen/qwen3.8-flash").strip() or "qwen/qwen3.8-flash"
    base_url = os.getenv("ITERACOMPUTE_BASE_URL", "https://api.iteracompute.com/v1").rstrip("/")
    raw, mime = _compress_image_to_jpeg_bytes(image_path)
    data_url = f"data:{mime};base64,{base64.b64encode(raw).decode('ascii')}"

    payload = {
        "model": model,
        "max_tokens": 500,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": _ocr_prompt()},
                    {"type": "image_url", "image_url": {"url": data_url}},
                ],
            }
        ],
    }
    body = _call_iteracompute(payload, api_key, base_url)
    content = body["choices"][0]["message"]["content"]
    parsed = _parse_json_from_text(content)
    medicine_info, raw_text = _medicine_info_from_parsed(parsed, content)
    return {
        "text": raw_text,
        "confidence": 0.85,
        "bounding_boxes": [],
        "raw_results": [],
        "medicine_info": medicine_info,
        "backend": f"qwen:{model}",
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
                {"bbox": bbox, "text": text, "confidence": round(confidence, 2)}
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
    if backend == "gemini":
        return scan_with_gemini(image_path)
    if backend == "qwen":
        return scan_with_qwen(image_path)
    if backend == "easyocr":
        return scan_with_easyocr(image_path)

    raise RuntimeError(
        "No OCR backend configured. Set GEMINI_API_KEY (recommended), "
        "ITERACOMPUTE_API_KEY, or install EasyOCR."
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
    for line in lines:
        line_stripped = line.strip()
        if re.search(r"\b(\d{4})-(\d{2})-(\d{2})\b", line_stripped) or re.search(
            r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", line_stripped
        ):
            medicine_info["expiry_date"] = line_stripped
        if any(k in line_stripped.lower() for k in ["mg", "ml", "mcg", "dosage", "dose"]):
            if len(line_stripped) < 100:
                medicine_info["dosage"] = line_stripped
        if any(k in line_stripped.lower() for k in ["daily", "twice", "morning", "evening"]):
            if len(line_stripped) < 50:
                medicine_info["frequency"] = line_stripped
    for line in lines:
        line_stripped = line.strip()
        if line_stripped and len(line_stripped) < 100 and not any(c.isdigit() for c in line_stripped):
            medicine_info["name"] = line_stripped
            break
    return medicine_info


OCR_AVAILABLE = is_ocr_available()
