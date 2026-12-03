"""
OCR Utility module for MediTrack AI
Uses EasyOCR when available; gracefully degrades on free hosts.
"""

import os
import re

_reader = None
OCR_AVAILABLE = False

try:
    import easyocr
    OCR_AVAILABLE = True
except Exception:
    easyocr = None
    OCR_AVAILABLE = False


def get_ocr_reader():
    """Get or create EasyOCR reader instance"""
    global _reader
    if not OCR_AVAILABLE:
        raise RuntimeError(
            "OCR is not available on this server. "
            "EasyOCR/torch is too heavy for free hosting. "
            "Add medicines manually or run OCR locally."
        )
    if _reader is None:
        _reader = easyocr.Reader(["en"], gpu=False)
    return _reader


def scan_medicine_label(image_path):
    """
    Scan medicine label from image and extract text.
    """
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Image not found: {image_path}")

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

    return {
        "text": "\n".join(extracted_text),
        "confidence": round(
            sum(item["confidence"] for item in bounding_boxes) / len(bounding_boxes), 2
        )
        if bounding_boxes
        else 0,
        "bounding_boxes": bounding_boxes,
        "raw_results": results,
    }


def extract_medicine_info(text):
    """Extract medicine information from OCR text."""
    medicine_info = {
        "name": None,
        "dosage": None,
        "expiry_date": None,
        "quantity": None,
        "frequency": None,
        "confidence_score": 0,
    }

    lines = text.split("\n")
    expiry_patterns = [
        r"\b(0[1-9]|[12][0-9]|3[01])/(0[1-9]|1[0-2])/(\d{4})\b",
        r"\b(0[1-9]|1[0-2])/(\d{4})\b",
        r"\b(\d{4})-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9])\b",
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
