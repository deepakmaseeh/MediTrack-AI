"""
Email Utility module for MediTrack AI
Uses Mailtrap (sandbox) for testing emails
"""

import os
import smtplib
import re
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime

# Default Mailtrap configuration (sandbox)
# You can also use real email providers by changing these values
DEFAULT_SMTP_SERVER = "smtp.mailtrap.io"
DEFAULT_SMTP_PORT = 2525
DEFAULT_EMAIL = "mailtrap@example.com"
DEFAULT_PASSWORD = "your-mailtrap-password"

def is_valid_email(email):
    """Validate email address format"""
    pattern = r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    return re.match(pattern, email) is not None

def format_reminder_message(medicine_name, reminder_time, days):
    """Format reminder email message"""
    return f"""
Hello,

This is your MediTrack AI reminder for {medicine_name}.

Schedule: {days}
Time: {reminder_time}

Please take your medicine at the scheduled time.
If you've already taken it, please mark it as complete in your MediTrack AI dashboard.

Stay healthy!
MediTrack AI Team
{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    """.strip()

def format_expiry_warning(medicine_name, expiry_date, days_remaining):
    """Format expiry warning email message"""
    return f"""
Hello,

Warning: {medicine_name} expires in {days_remaining} days!

Expiry Date: {expiry_date}

Please review your medicine inventory and discard any expired medications.
Consult your healthcare provider for prescriptions if needed.

Stay healthy!
MediTrack AI Team
{datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    """.strip()

def format_dose_confirmation(medicine_name, dose_time, status):
    """Format dose confirmation email"""
    status_text = "taken" if status == "taken" else "skipped"
    return f"""
Hello,

MediTrack AI: {medicine_name} was {status_text} at {dose_time}.

Keep up the good routine!
MediTrack AI Team
    """.strip()

def get_smtp_config():
    """Get SMTP configuration from environment or use Mailtrap defaults"""
    return {
        "server": os.getenv("SMTP_SERVER", DEFAULT_SMTP_SERVER),
        "port": int(os.getenv("SMTP_PORT", DEFAULT_SMTP_PORT)),
        "username": os.getenv("SMTP_USERNAME"),
        "password": os.getenv("SMTP_PASSWORD"),
        "from_email": os.getenv("SENDER_EMAIL", DEFAULT_EMAIL)
    }

def send_email(to_email, subject, body):
    """
    Send email using Mailtrap or configured SMTP
    
    Args:
        to_email: Recipient email address
        subject: Email subject
        body: Email body text
        
    Returns:
        dict: Success status and message
    """
    # Validate email
    if not is_valid_email(to_email):
        return {
            "success": False,
            "error": "Invalid email address",
            "to_email": to_email
        }
    
    config = get_smtp_config()
    
    # Create message
    msg = MIMEMultipart()
    msg['From'] = config['from_email']
    msg['To'] = to_email
    msg['Subject'] = subject
    msg.attach(MIMEText(body, 'plain'))
    
    try:
        # Use Mailtrap sandbox by default (for testing)
        if config['server'] == DEFAULT_SMTP_SERVER and not config['password']:
            # Mailtrap sandbox mode - print to console
            print("\n" + "="*60)
            print(f"📧 [MAILTRAP SANDBOX] Email to: {to_email}")
            print(f"Subject: {subject}")
            print("-"*60)
            print(body)
            print("="*60 + "\n")
            return {
                "success": True,
                "message": "Email logged to console (Mailtrap sandbox)",
                "to_email": to_email,
                "subject": subject
            }
        
        # Real SMTP connection
        elif config['username'] and config['password']:
            with smtplib.SMTP(config['server'], config['port']) as server:
                server.starttls()
                server.login(config['username'], config['password'])
                server.send_message(msg)
            
            return {
                "success": True,
                "message": "Email sent successfully",
                "to_email": to_email,
                "subject": subject
            }
        
        # No credentials configured
        else:
            print("\n" + "="*60)
            print(f"📧 [SMTP DEBUG] Email to: {to_email}")
            print(f"Subject: {subject}")
            print("-"*60)
            print(body)
            print("="*60 + "\n")
            return {
                "success": True,
                "message": "Email logged to console (no credentials configured)",
                "to_email": to_email,
                "subject": subject
            }
            
    except Exception as e:
        return {
            "success": False,
            "error": str(e),
            "to_email": to_email
        }

def send_reminder_email(medicine_name, reminder_time, days, to_email=None):
    """Send a reminder email"""
    if not to_email:
        to_email = get_smtp_config()['from_email']
    
    subject = f"MediTrack Reminder: {medicine_name}"
    body = format_reminder_message(medicine_name, reminder_time, days)
    return send_email(to_email, subject, body)

def send_expiry_warning(medicine_name, expiry_date, days_remaining, to_email=None):
    """Send an expiry warning email"""
    if not to_email:
        to_email = get_smtp_config()['from_email']
    
    subject = f"MediTrack Alert: {medicine_name} Expiring Soon!"
    body = format_expiry_warning(medicine_name, expiry_date, days_remaining)
    return send_email(to_email, subject, body)

def test_email_config():
    """Test if email configuration is valid"""
    config = get_smtp_config()
    
    if not config['username'] or not config['password']:
        return {
            "configured": False,
            "mode": "sandbox",
            "info": "Using Mailtrap sandbox. Set SMTP_USERNAME and SMTP_PASSWORD for real emails."
        }
    
    return {
        "configured": True,
        "mode": "production",
        "server": config['server'],
        "from_email": config['from_email']
    }
