"""
OCR Utility module for MediTrack AI
Uses EasyOCR for medicine label scanning
"""

import os
from pathlib import Path
import easyocr
from PIL import Image
import re

# Initialize EasyOCR reader (cached for performance)
_reader = None

def get_ocr_reader():
    """Get or create EasyOCR reader instance"""
    global _reader
    if _reader is None:
        _reader = easyocr.Reader(['en'])
    return _reader

def scan_medicine_label(image_path):
    """
    Scan medicine label from image and extract text
    
    Args:
        image_path: Path to the image file
        
    Returns:
        dict: Extracted text data with bounding boxes
    """
    if not os.path.exists(image_path):
        raise FileNotFoundError(f"Image not found: {image_path}")
    
    reader = get_ocr_reader()
    
    # Perform OCR
    results = reader.readtext(image_path, detail=1, paragraph=False)
    
    # Process results
    extracted_text = []
    bounding_boxes = []
    
    for (bbox, text, confidence) in results:
        # Only include text with reasonable confidence
        if confidence > 0.5:
            extracted_text.append(text)
            bounding_boxes.append({
                "bbox": bbox,
                "text": text,
                "confidence": round(confidence, 2)
            })
    
    return {
        "text": "\n".join(extracted_text),
        "confidence": round(sum(item["confidence"] for item in bounding_boxes) / len(bounding_boxes), 2) if bounding_boxes else 0,
        "bounding_boxes": bounding_boxes,
        "raw_results": results
    }

def extract_medicine_info(text):
    """
    Extract medicine information from OCR text
    
    Args:
        text: Extracted text from OCR
        
    Returns:
        dict: Medicine information (name, dosage, expiry, etc.)
    """
    medicine_info = {
        "name": None,
        "dosage": None,
        "expiry_date": None,
        "quantity": None,
        "frequency": None,
        "confidence_score": 0
    }
    
    lines = text.split('\n')
    
    # Expiry date patterns
    expiry_patterns = [
        r'\b(0[1-9]|[12][0-9]|3[01])/(0[1-9]|1[0-2])/(\d{4})\b',  # DD/MM/YYYY
        r'\b(0[1-9]|1[0-2])/(\d{4})\b',  # MM/YYYY
        r'\b(\d{4})-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9])\b',  # YYYY-MM-DD
    ]
    
    for line in lines:
        line_stripped = line.strip()
        
        # Check for expiry dates
        for pattern in expiry_patterns:
            match = re.search(pattern, line_stripped)
            if match:
                medicine_info["expiry_date"] = line_stripped
                break
        
        # Check for dosage information
        if any(keyword in line_stripped.lower() for keyword in ["dosage", "dose", "strength", "mg", "ml", "mcg"]):
            if len(line_stripped) < 100:  # Keep it brief
                medicine_info["dosage"] = line_stripped
        
        # Check for frequency
        if any(keyword in line_stripped.lower() for keyword in ["daily", "twice", "thrice", "morning", "evening", "night"]):
            if len(line_stripped) < 50:
                medicine_info["frequency"] = line_stripped
    
    # First non-empty line is often the medicine name
    for line in lines:
        line_stripped = line.strip()
        if line_stripped and len(line_stripped) < 100 and not any(char.isdigit() for char in line_stripped):
            medicine_info["name"] = line_stripped
            break
    
    return medicine_info
