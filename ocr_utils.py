"""
OCR Utility module for MediTrack AI

Priority:
1. IteraCompute Qwen vision API (lightweight, works on free hosting)
2. Local EasyOCR (optional, heavy)
"""

import base64
import json
import mimetypes
import os
import re
from pathlib import Path

_reader = None
EASYOCR_AVAILABLE = False

try:
    import easyocr

    EASYOCR_AVAILABLE = True
except Exception:
    easyocr = None
    EASYOCR_AVAILABLE = False


def _iteracompute_configured():
    return bool(os.getenv("ITERACOMPUTE_API_KEY", "").strip())


def ocr_backend():
    if _iteracompute_configured():
        return "qwen"
    if EASYOCR_AVAILABLE:
        return "easyocr"
    return None


OCR_AVAILABLE = True  # recomputed at call time via is_ocr_available()


def is_ocr_available():
    return ocr_backend() is not None


def get_ocr_reader():
    global _reader
    if not EASYOCR_AVAILABLE:
        raise RuntimeError("EasyOCR is not installed.")
    if _reader is None:
        _reader = easyocr.Reader(["en"], gpu=False)
    return _reader


def _image_to_data_url(image_path):
    mime, _ = mimetypes.guess_type(image_path)
    if not mime:
        mime = "image/jpeg"
    with open(image_path, "rb") as f:
        encoded = base64.b64encode(f.read()).decode("ascii")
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


def scan_with_qwen(image_path):
    """Use IteraCompute OpenAI-compatible Qwen vision model for label OCR."""
    import urllib.request

    api_key = os.getenv("ITERACOMPUTE_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("ITERACOMPUTE_API_KEY is not configured.")

    model = os.getenv("ITERACOMPUTE_MODEL", "qwen/qwen3.8-max")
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

    payload = {
        "model": model,
        "temperature": 0,
        "max_tokens": 800,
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

    req = urllib.request.Request(
        f"{base_url}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )

    with urllib.request.urlopen(req, timeout=120) as resp:
        body = json.loads(resp.read().decode("utf-8"))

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
        "backend": "qwen",
    }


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


# Keep module-level flag in sync for templates/imports
OCR_AVAILABLE = is_ocr_available()
