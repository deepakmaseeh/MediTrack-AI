# MediTrack AI — Complete Guide

This guide explains what MediTrack AI is, how it is built, how to install and run it, and how to use every feature.

---

## 1. What is MediTrack AI?

**MediTrack AI** is a personal medicine organization web app. It helps you:

- Keep a list of your medicines
- Track expiry dates
- Set intake reminders
- Scan medicine labels with AI (OCR)
- Prepare email and SMS notifications (test mode by default)

> **Important:** This is an organizational tool, not a medical advisor. Always verify OCR results and follow your doctor or pharmacist instructions.

---

## 2. Tech Stack

| Layer | Technology |
|-------|------------|
| Backend | Python + Flask |
| Database | SQLite (`instance/meditrack.db`) |
| Frontend | HTML templates + CSS + JavaScript |
| OCR | EasyOCR |
| Email (test) | SMTP / Mailtrap-style console output |
| SMS (test) | Console output (no paid account required) |
| Config | `.env` environment variables |

---

## 3. Project Structure

```
MediTrack-AI/
├── app.py                 # Main Flask app and routes
├── ocr_utils.py           # Medicine label OCR helpers
├── email_utils.py         # Email formatting and sending
├── sms_utils.py           # SMS formatting and sending
├── requirements.txt       # Python dependencies
├── .env                   # Local secrets and settings
├── .gitignore
├── README.md              # Short overview
├── GUIDE.md               # This full guide
├── QUICKSTART.md          # Quick setup notes
├── instance/
│   └── meditrack.db       # SQLite database (created on first run)
├── uploads/               # Uploaded scan images
├── static/
│   ├── css/style.css      # App styles
│   └── js/app.js          # Sidebar / mobile menu
└── templates/
    ├── base.html          # Shared layout
    ├── dashboard.html     # Home overview
    ├── medicines.html     # Inventory
    ├── scanner.html       # AI medicine scanner
    ├── reminders.html     # Reminder schedules
    ├── expiry.html        # Expiry tracking
    ├── reports.html       # Summary stats
    └── profile.html       # Settings placeholder
```

---

## 4. Features Overview

### Dashboard
- Total medicines count
- Active reminders preview
- Expiry watchlist (next 30 days)

### My Medicines
- Add medicine (name, dosage, frequency, quantity, expiry, notes)
- View inventory table
- Delete medicines

### AI Scanner
- Upload medicine label image (JPG / PNG / WebP)
- OCR extracts text from the label
- Suggests name, dosage, expiry, frequency
- Always verify before saving

### Reminders
- Create reminders for a medicine + time + repeat pattern
- Activate / deactivate reminders
- Delete reminders
- Test email / SMS endpoints available

### Expiry Tracking
- Lists medicines with expiry dates
- Helps you review soon-to-expire items

### Reports
- Medicines saved
- Low stock (quantity ≤ 5)
- Active reminders
- Expiring-soon count

### Profile
- Placeholder for future auth / preferences

---

## 5. Requirements

Before building, make sure you have:

- **Python 3.10+**
- **pip**
- A browser (Chrome, Firefox, or Edge)
- Optional: VS Code

---

## 6. How to Build / Install

### Step 1 — Open the project folder

```powershell
cd "d:\Medial Project\MediTrack-AI-Starter\MediTrack-AI"
```

### Step 2 — Create a virtual environment

```powershell
py -m venv .venv
```

### Step 3 — Activate the virtual environment

**Windows (PowerShell):**
```powershell
.venv\Scripts\Activate.ps1
```

**Windows (CMD):**
```cmd
.venv\Scripts\activate.bat
```

**macOS / Linux:**
```bash
source .venv/bin/activate
```

### Step 4 — Install dependencies

```powershell
pip install -r requirements.txt
```

Installed packages include:

- `Flask` — web framework
- `Pillow` — image handling
- `easyocr` — OCR scanning
- `python-dotenv` — `.env` loading
- `sendgrid` / `twilio` — optional notification libraries

> First EasyOCR install may download large model files. This can take a few minutes.

### Step 5 — Configure environment (optional)

Edit `.env` in the project root:

```env
SECRET_KEY=your-secret-key-here-change-in-production
FLASK_ENV=development

# OCR
OCR_LANGUAGES=en

# Email (optional for real sending)
SMTP_SERVER=smtp.mailtrap.io
SMTP_PORT=2525
SMTP_USERNAME=
SMTP_PASSWORD=
SENDER_EMAIL=noreply@meditrack.ai

# SMS (optional)
SMS_PHONE_NUMBER=
SMS_SENDER_NAME=MediTrackAI
```

Without email/SMS credentials, notifications still work in **test mode** and print to the terminal.

### Step 6 — Start the app

```powershell
python app.py
```

### Step 7 — Open in browser

```
http://127.0.0.1:5000
```

You should see the MediTrack AI dashboard.

---

## 7. How to Use the App

### A. Add a medicine manually

1. Open **My medicines**
2. Fill the form:
   - Medicine name (required)
   - Dosage
   - Frequency
   - Quantity
   - Expiry date
   - Notes
3. Click **Save medicine**
4. The medicine appears in your inventory

### B. Scan a medicine label (OCR)

1. Open **AI scanner**
2. Click **Choose file** / upload area
3. Select a clear photo of the medicine pack or label
4. Click **Scan Medicine**
5. Review extracted text and suggested fields
6. Correct anything wrong
7. Save into inventory

**Tips for better OCR results:**
- Use good lighting
- Keep text flat and readable
- Avoid blur / glare
- Prefer English printed labels

### C. Create a reminder

1. Open **Reminders**
2. Choose a medicine
3. Pick a time
4. Choose repeat (Daily, Weekdays, Weekends, etc.)
5. Click **Save reminder**
6. Use Activate / Deactivate / Delete as needed

### D. Check expiry dates

1. Open **Expiry tracking**
2. Review medicines with expiry dates
3. Check packaging before use

### E. View reports

1. Open **Reports**
2. See totals for medicines, low stock, reminders, and expiry alerts

### F. Test notifications

Email and SMS are available in **test / sandbox mode** by default:

- **Email:** message content is printed in the terminal (or sent via SMTP if credentials are set)
- **SMS:** message content is printed in the terminal

To send a test from the reminders page (or via API routes):

- `/send-reminder-email` — email test
- `/send-sms` — SMS test

---

## 8. Database Explained

SQLite tables created automatically on first run:

### `medicines`
Stores inventory items: name, dosage, frequency, quantity, expiry, notes.

### `reminders`
Stores schedules linked to a medicine: time, days, active flag.

### `dose_logs`
Prepared for future dose history tracking (taken / skipped / pending).

Database file location:

```
instance/meditrack.db
```

---

## 9. Main Routes

| URL | Purpose |
|-----|---------|
| `/` | Dashboard |
| `/medicines` | Add / list / manage medicines |
| `/medicines/<id>/delete` | Delete medicine |
| `/scanner` | OCR medicine scanner |
| `/reminders` | Reminder list + create |
| `/reminders/<id>/activate` | Activate reminder |
| `/reminders/<id>/deactivate` | Pause reminder |
| `/reminders/<id>/delete` | Delete reminder |
| `/expiry` | Expiry list |
| `/reports` | Summary analytics |
| `/profile` | Settings placeholder |
| `/api/scan` | OCR API endpoint |
| `/send-reminder-email` | Email notification test |
| `/send-sms` | SMS notification test |

---

## 10. OCR, Email, and SMS Details

### OCR (EasyOCR)
- Runs locally
- No API key required
- Extracts text from uploaded label images
- Suggests medicine fields for confirmation

### Email
Default behavior: **console / sandbox mode**

Optional real SMTP (example Mailtrap):
1. Create free Mailtrap account
2. Copy SMTP username + password
3. Put them in `.env`
4. Restart the app

### SMS
Default behavior: **console test mode**

Optional later:
- Add a provider (Plivo / MessageBird / Twilio)
- Store credentials in `.env`
- Enable real sending

---

## 11. Safety Notes

- Always double-check OCR results
- Do not rely on this app for medical dosing advice
- Never take expired medicine without professional advice
- Change `SECRET_KEY` before any real deployment
- Do not keep debug mode on in production

---

## 12. Troubleshooting

### App does not start
- Confirm virtual environment is activated
- Re-run `pip install -r requirements.txt`
- Check you are in the `MediTrack-AI` folder

### OCR is slow first time
- Normal: EasyOCR downloads models on first use

### Upload fails
- Use JPG, PNG, or WebP
- Keep file under 5MB
- Make sure `uploads/` folder exists

### Page shows old content
- Hard refresh browser (`Ctrl + F5`)
- Restart Flask with `python app.py`

### Email/SMS “not sending”
- Expected in test mode
- Check terminal for printed message preview
- Add SMTP / SMS credentials only if you want real delivery

### Port already in use
- Stop the previous Flask process
- Or change the port in `app.py` (`app.run(debug=True, port=5001)`)

---

## 13. What Is Done vs Coming Next

### Done now
- Responsive UI
- Medicine inventory CRUD
- Reminders with activate/deactivate/delete
- Expiry tracking
- Reports
- OCR scanner integration
- Email/SMS helpers (test mode)

### Planned next
- Live camera capture in scanner
- Better choose-file / drag-and-drop UI
- User login and personal data isolation
- Automatic scheduled notifications
- Dose history and adherence charts
- Family profiles
- Production deployment config

---

## 14. Quick Command Cheat Sheet

```powershell
# Go to project
cd "d:\Medial Project\MediTrack-AI-Starter\MediTrack-AI"

# Create + activate venv
py -m venv .venv
.venv\Scripts\Activate.ps1

# Install
pip install -r requirements.txt

# Run
python app.py
```

Then open:

**http://127.0.0.1:5000**

---

## 15. Support Path

If something breaks:

1. Read the terminal error output
2. Confirm dependencies are installed
3. Confirm `.env` values (if using email/SMS)
4. Restart the app
5. Test again in browser

For feature work next, the highest-value upgrades are:

1. Camera + improved scanner UI
2. Real scheduled reminders
3. User authentication

---

*MediTrack AI — organize medicines, track expiry, and scan labels with AI.*
