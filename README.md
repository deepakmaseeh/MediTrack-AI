# MediTrack AI — with OCR & Notifications

A responsive Flask application for medicine reminder and expiry tracking with OCR scanning, email, and SMS notifications.

## Requirements
- Python 3.10+
- VS Code (recommended)
- Chrome, Firefox, or Edge

## Features

### ✅ Implemented
- Responsive dashboard and navigation
- Medicine inventory (add, delete, view)
- Reminder management with pause/activate/delete
- Expiry tracking with 30-day warning list
- Advanced scanner with OCR (EasyOCR)
- Email notification templates (SendGrid ready)
- SMS notification templates (Twilio ready)
- Basic summary reports with analytics

### 🚀 New Integrations
- **OCR Scanning**: Upload medicine labels and extract text automatically
- **Email Notifications**: Send reminder reminders via email (SendGrid)
- **SMS Notifications**: Send SMS reminders (Twilio)

## Run locally

### Windows (PowerShell)
```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

### macOS / Linux
```bash
python3 -m venv .venv
source venv/bin/activate
pip install -r requirements.txt
python app.py
```

Open http://127.0.0.1:5000

## OCR Integration (EasyOCR)

The application uses EasyOCR for automatic text extraction from medicine labels.

### How to use:
1. Go to **AI Scanner** page
2. Upload a clear image of the medicine label (JPG/PNG/WebP)
3. The OCR will extract text and suggest medicine information
4. Verify the extracted data and save to your inventory

### Accuracy Tips:
- Use clear, well-lit images
- Ensure text is horizontal and readable
- Best results with English labels

## Email Notifications (SendGrid)

### Setup:
1. Create a free SendGrid account at https://sendgrid.com
2. Generate an API key in the SendGrid dashboard
3. Add to your `.env` file:
```
SENDGRID_API_KEY=your-sendgrid-api-key-here
SENDER_EMAIL=noreply@meditrack.ai
```

### Usage:
- Email templates for medicine reminders
- Expiry warnings
- Ready to integrate when API key is configured

## SMS Notifications (Twilio)

### Setup:
1. Create a free Twilio account at https://twilio.com
2. Get your Account SID, Auth Token, and phone number
3. Add to your `.env` file:
```
TWILIO_ACCOUNT_SID=your-twilio-account-sid-here
TWILIO_AUTH_TOKEN=your-twilio-auth-token-here
TWILIO_PHONE_NUMBER=your-twilio-phone-number-here
```

### Usage:
- SMS templates for medicine reminders
- Expiry warnings
- Dose confirmations

## Project Structure
```
MediTrack-AI/
├── app.py                 # Main Flask application
├── requirements.txt       # Python dependencies
├── .env                  # Environment variables
├── ocr_utils.py          # OCR scanning utilities
├── email_utils.py        # Email notification utilities
├── sms_utils.py          # SMS notification utilities
├── instance/             # SQLite database
├── uploads/              # Uploaded images
├── static/
│   ├── css/style.css
│   └── js/app.js
└── templates/
    ├── base.html
    ├── dashboard.html
    ├── medicines.html
    ├── scanner.html
    ├── reminders.html
    ├── expiry.html
    ├── reports.html
    └── profile.html
```

## Next development milestones
1. Add user authentication and per-user data isolation.
2. Connect email notifications to SendGrid
3. Connect SMS notifications to Twilio
4. Add date-based reminder scheduling
5. Add dose history tracking
6. Add expiry warning emails/SMS
7. Add family profiles
8. Add analytics dashboard

## Environment Variables

Create a `.env` file in the project root:

```env
# Flask Configuration
SECRET_KEY=your-secret-key-here-change-in-production
FLASK_ENV=development

# OCR Configuration (EasyOCR - no API key needed)
OCR_LANGUAGES=en

# Email Configuration (SendGrid)
SENDGRID_API_KEY=your-sendgrid-api-key-here
SENDER_EMAIL=noreply@meditrack.ai

# SMS Configuration (Twilio)
TWILIO_ACCOUNT_SID=your-twilio-account-sid-here
TWILIO_AUTH_TOKEN=your-twilio-auth-token-here
TWILIO_PHONE_NUMBER=your-twilio-phone-number-here

# Database Configuration
DATABASE_PATH=instance/meditrack.db
```

## Important safety note
This is an organizational tool, not a medical decision system. Users must verify OCR-extracted medicine details and enter schedules exactly as prescribed. It must not recommend doses, change prescriptions, or advise taking expired medicine.

Before deployment, replace the development secret key, disable debug mode, add authentication, and review security/privacy requirements.
