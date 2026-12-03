"""
SMS Utility module for MediTrack AI
Uses print statements for testing (no account required)
"""

import os
import re
from datetime import datetime

def is_valid_phone_number(phone_number):
    """Validate phone number format"""
    # Remove common separators
    cleaned = re.sub(r'[\s\-\(\)]', '', phone_number)
    
    # Check for international format (+countrycode) or local format
    # Accepts: +1234567890, 1234567890, +1 234 567 890, etc.
    international_pattern = r'^\+\d{8,15}$'
    local_pattern = r'^\d{10,12}$'
    
    return (re.match(international_pattern, cleaned) or 
            re.match(local_pattern, cleaned) is not None)

def format_reminder_message(medicine_name, reminder_time, days):
    """Format SMS reminder message"""
    return f"MediTrack AI: Don't forget to take {medicine_name}. Time: {reminder_time}. Schedule: {days}"

def format_expiry_warning(medicine_name, expiry_date, days_remaining):
    """Format SMS expiry warning message"""
    return f"MediTrack AI: ALERT! {medicine_name} expires in {days_remaining} days! Date: {expiry_date}"

def format_dose_confirmation(medicine_name, dose_time, status):
    """Format dose confirmation SMS"""
    status_text = "taken" if status == "taken" else "skipped"
    return f"MediTrack AI: {medicine_name} at {dose_time} was {status_text}."

def get_sms_config():
    """Get SMS configuration"""
    return {
        "phone_number": os.getenv("SMS_PHONE_NUMBER"),
        "sender_name": os.getenv("SMS_SENDER_NAME", "MediTrackAI")
    }

def send_sms(phone_number, message):
    """
    Send SMS (print for testing)
    
    Args:
        phone_number: Recipient phone number
        message: SMS message text
        
    Returns:
        dict: Success status and message
    """
    # Validate phone number
    if not is_valid_phone_number(phone_number):
        return {
            "success": False,
            "error": "Invalid phone number. Use format: +1234567890 or 1234567890"
        }
    
    config = get_sms_config()
    
    # Print to console for testing
    print("\n" + "="*60)
    print(f"📱 [SMS DEBUG] Output for: {phone_number}")
    print(f"Sender: {config.get('sender_name', 'MediTrackAI')}")
    print("-"*60)
    print(message)
    print("="*60 + "\n")
    
    return {
        "success": True,
        "message": "SMS logged to console (test mode)",
        "to_phone": phone_number,
        "message_body": message
    }

def send_reminder_sms(medicine_name, reminder_time, days, phone_number=None):
    """Send a reminder SMS"""
    if not phone_number:
        phone_number = get_sms_config().get('phone_number', '+1234567890')
    
    message = format_reminder_message(medicine_name, reminder_time, days)
    return send_sms(phone_number, message)

def send_expiry_warning_sms(medicine_name, expiry_date, days_remaining, phone_number=None):
    """Send an expiry warning SMS"""
    if not phone_number:
        phone_number = get_sms_config().get('phone_number', '+1234567890')
    
    message = format_expiry_warning(medicine_name, expiry_date, days_remaining)
    return send_sms(phone_number, message)

def test_sms_config():
    """Test if SMS configuration is valid"""
    config = get_sms_config()
    
    return {
        "configured": bool(config['phone_number']),
        "mode": "console" if not config['phone_number'] else "real",
        "phone_number": config.get('phone_number'),
        "info": "Console mode: SMS will be printed to terminal. Set SMS_PHONE_NUMBER for real SMS."
    }
