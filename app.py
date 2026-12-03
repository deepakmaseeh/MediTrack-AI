from flask import Flask, render_template, request, redirect, url_for, flash, jsonify
from pathlib import Path
import sqlite3
from datetime import date, datetime
import os
import uuid

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    pass

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "instance" / "meditrack.db"

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY", "meditrack-ai-secret-key-2024")
app.config["UPLOAD_FOLDER"] = str(BASE_DIR / "uploads")
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024

# Import utility modules
from ocr_utils import (
    scan_medicine_label,
    extract_medicine_info,
    is_ocr_available,
    ocr_backend,
)
from email_utils import (
    is_valid_email,
    format_reminder_message,
    format_expiry_warning,
    send_email,
    send_reminder_email,
    send_expiry_warning,
    test_email_config
)
from sms_utils import (
    is_valid_phone_number,
    format_reminder_message as format_sms,
    send_sms,
    send_reminder_sms,
    send_expiry_warning_sms,
    test_sms_config
)

def get_db():
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    with get_db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS medicines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            dosage TEXT,
            frequency TEXT,
            quantity INTEGER DEFAULT 0,
            expiry_date TEXT,
            notes TEXT,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS reminders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            medicine_id INTEGER NOT NULL,
            reminder_time TEXT NOT NULL,
            days TEXT DEFAULT 'Daily',
            active INTEGER DEFAULT 1,
            FOREIGN KEY(medicine_id) REFERENCES medicines(id) ON DELETE CASCADE
        );
        CREATE TABLE IF NOT EXISTS dose_logs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            medicine_id INTEGER NOT NULL,
            scheduled_at TEXT NOT NULL,
            status TEXT NOT NULL DEFAULT 'pending',
            FOREIGN KEY(medicine_id) REFERENCES medicines(id) ON DELETE CASCADE
        );
        """)

@app.route("/")
def dashboard():
    with get_db() as db:
        medicines = db.execute("SELECT * FROM medicines ORDER BY name").fetchall()
        reminders = db.execute("""
            SELECT reminders.*, medicines.name AS medicine_name, medicines.dosage
            FROM reminders JOIN medicines ON medicines.id = reminders.medicine_id
            WHERE reminders.active = 1 ORDER BY reminders.reminder_time LIMIT 6
        """).fetchall()
        expiring = db.execute("""
            SELECT * FROM medicines
            WHERE expiry_date IS NOT NULL AND expiry_date != ''
            AND date(expiry_date) <= date('now', '+30 day')
            ORDER BY expiry_date LIMIT 5
        """).fetchall()
        
        # Get notification config status
        email_status = test_email_config()
        sms_status = test_sms_config()
        
    return render_template("dashboard.html", 
        medicines=medicines, reminders=reminders, expiring=expiring,
        email_configured=email_status['configured'],
        sms_configured=sms_status['configured'])

@app.route("/medicines", methods=["GET", "POST"])
def medicines():
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        if not name:
            flash("Medicine name is required.", "error")
            return redirect(url_for("medicines"))
        with get_db() as db:
            db.execute("""INSERT INTO medicines(name, dosage, frequency, quantity, expiry_date, notes)
                VALUES (?, ?, ?, ?, ?, ?)""",
                (name, request.form.get("dosage"), request.form.get("frequency"),
                 request.form.get("quantity") or 0, request.form.get("expiry_date"),
                 request.form.get("notes")))
        flash("Medicine added.", "success")
        return redirect(url_for("medicines"))
    with get_db() as db:
        rows = db.execute("SELECT * FROM medicines ORDER BY name").fetchall()
    return render_template("medicines.html", medicines=rows)

@app.route("/medicines/<int:medicine_id>/delete", methods=["POST"])
def delete_medicine(medicine_id):
    with get_db() as db:
        db.execute("DELETE FROM medicines WHERE id = ?", (medicine_id,))
    flash("Medicine deleted.", "success")
    return redirect(url_for("medicines"))

@app.route("/scanner", methods=["GET", "POST"])
def scanner():
    available = is_ocr_available()
    backend = ocr_backend()

    if request.method == "POST":
        if not available:
            flash(
                "OCR is not configured. Add ITERACOMPUTE_API_KEY for Qwen scanning, "
                "or install EasyOCR locally.",
                "error",
            )
            return redirect(url_for("scanner"))

        if "medicine_image" not in request.files:
            flash("No image uploaded.", "error")
            return redirect(url_for("scanner"))

        file = request.files["medicine_image"]
        if file.filename == "":
            flash("No image selected.", "error")
            return redirect(url_for("scanner"))

        if file and allowed_file(file.filename):
            Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)
            filename = f"scan_{uuid.uuid4().hex[:8]}.{file.filename.rsplit('.', 1)[1].lower()}"
            filepath = Path(app.config["UPLOAD_FOLDER"]) / filename
            file.save(filepath)

            try:
                ocr_result = scan_medicine_label(str(filepath))
                medicine_info = ocr_result.get("medicine_info") or extract_medicine_info(
                    ocr_result["text"]
                )
                flash(
                    f"Image scanned successfully via {ocr_result.get('backend', backend)}!",
                    "success",
                )
                return render_template(
                    "scanner.html",
                    ocr_result=ocr_result,
                    medicine_info=medicine_info,
                    uploaded_image=filename,
                    ocr_available=available,
                    ocr_backend_name=backend,
                )
            except Exception as e:
                flash(f"Error scanning image: {str(e)}", "error")
                return redirect(url_for("scanner"))
        else:
            flash("Invalid file type. Use JPG, JPEG, or PNG.", "error")
            return redirect(url_for("scanner"))

    return render_template(
        "scanner.html",
        ocr_available=available,
        ocr_backend_name=backend,
    )

def allowed_file(filename):
    ALLOWED_EXTENSIONS = {'jpg', 'jpeg', 'png', 'webp'}
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

@app.route("/reminders")
def reminders():
    with get_db() as db:
        rows = db.execute("""
            SELECT reminders.*, medicines.name AS medicine_name, medicines.dosage
            FROM reminders JOIN medicines ON medicines.id = reminders.medicine_id
            ORDER BY reminders.reminder_time
        """).fetchall()
        meds = db.execute("SELECT id, name FROM medicines ORDER BY name").fetchall()
        
        # Get notification config status
        email_status = test_email_config()
        sms_status = test_sms_config()
        
    return render_template("reminders.html", reminders=rows, medicines=meds,
        email_configured=email_status['configured'],
        sms_configured=sms_status['configured'])

@app.route("/reminders", methods=["POST"])
def add_reminder():
    medicine_id = request.form.get("medicine_id")
    reminder_time = request.form.get("reminder_time")
    if not medicine_id or not reminder_time:
        flash("Choose a medicine and time.", "error")
    else:
        with get_db() as db:
            db.execute("INSERT INTO reminders(medicine_id, reminder_time, days) VALUES (?, ?, ?)",
                       (medicine_id, reminder_time, request.form.get("days", "Daily")))
        
        # Get medicine name for notification
        with get_db() as db:
            medicine = db.execute("SELECT name FROM medicines WHERE id = ?", (medicine_id,)).fetchone()
        
        # Log notification (will print to console)
        if medicine:
            with get_db() as db:
                meds = db.execute("SELECT * FROM medicines WHERE id = ?", (medicine_id,)).fetchone()
                email_status = test_email_config()
                sms_status = test_sms_config()
                
                if email_status['configured'] or sms_status['configured']:
                    flash("Reminder saved! Notifications ready to send.", "success")
                else:
                    flash("Reminder saved! (Email/SMS not configured - check console for test output)", "success")
        else:
            flash("Reminder saved!", "success")
    return redirect(url_for("reminders"))

@app.route("/reminders/<int:reminder_id>/activate", methods=["POST"])
def activate_reminder(reminder_id):
    with get_db() as db:
        db.execute("UPDATE reminders SET active = 1 WHERE id = ?", (reminder_id,))
    flash("Reminder activated.", "success")
    return redirect(url_for("reminders"))

@app.route("/reminders/<int:reminder_id>/deactivate", methods=["POST"])
def deactivate_reminder(reminder_id):
    with get_db() as db:
        db.execute("UPDATE reminders SET active = 0 WHERE id = ?", (reminder_id,))
    flash("Reminder deactivated.", "success")
    return redirect(url_for("reminders"))

@app.route("/reminders/<int:reminder_id>/delete", methods=["POST"])
def delete_reminder(reminder_id):
    with get_db() as db:
        db.execute("DELETE FROM reminders WHERE id = ?", (reminder_id,))
    flash("Reminder deleted.", "success")
    return redirect(url_for("reminders"))

@app.route("/send-reminder-email", methods=["POST"])
def send_reminder_email_endpoint():
    """Send email reminder via Mailtrap"""
    email = request.form.get("email")
    medicine_name = request.form.get("medicine_name")
    reminder_time = request.form.get("reminder_time")
    days = request.form.get("days", "Daily")
    
    if not email or not is_valid_email(email):
        return jsonify({"success": False, "error": "Invalid email address"})
    
    message = format_reminder_message(medicine_name, reminder_time, days)
    result = send_email(email, f"MediTrack Reminder: {medicine_name}", message)
    
    return jsonify(result)

@app.route("/send-sms", methods=["POST"])
def send_sms_endpoint():
    """Send SMS reminder (console output for testing)"""
    phone_number = request.form.get("phone_number")
    medicine_name = request.form.get("medicine_name")
    reminder_time = request.form.get("reminder_time")
    days = request.form.get("days", "Daily")
    
    if not phone_number or not is_valid_phone_number(phone_number):
        return jsonify({"success": False, "error": "Invalid phone number. Use format: +1234567890"})
    
    message = format_sms(medicine_name, reminder_time, days)
    result = send_sms(phone_number, message)
    
    return jsonify(result)

@app.route("/expiry")
def expiry():
    with get_db() as db:
        rows = db.execute("""
            SELECT * FROM medicines WHERE expiry_date IS NOT NULL AND expiry_date != ''
            ORDER BY expiry_date
        """).fetchall()
        
        # Calculate days remaining for each
        for row in rows:
            if row['expiry_date']:
                expiry_date = datetime.strptime(row['expiry_date'], "%Y-%m-%d").date()
                today = date.today()
                days_remaining = (expiry_date - today).days
                row['days_remaining'] = days_remaining
    return render_template("expiry.html", medicines=rows)

@app.route("/reports")
def reports():
    with get_db() as db:
        total = db.execute("SELECT COUNT(*) FROM medicines").fetchone()[0]
        low = db.execute("SELECT COUNT(*) FROM medicines WHERE quantity <= 5").fetchone()[0]
        reminder_count = db.execute("SELECT COUNT(*) FROM reminders WHERE active=1").fetchone()[0]
        expiring_count = db.execute("""
            SELECT COUNT(*) FROM medicines
            WHERE expiry_date IS NOT NULL AND expiry_date != ''
            AND date(expiry_date) <= date('now', '+30 day')
        """).fetchone()[0]
        
        # Get notification config status
        email_status = test_email_config()
        sms_status = test_sms_config()
        
    return render_template("reports.html", 
        total=total, low=low, reminder_count=reminder_count, 
        expiring_count=expiring_count,
        email_configured=email_status['configured'],
        sms_configured=sms_status['configured'])

@app.route("/profile")
def profile():
    # Get notification config status
    email_status = test_email_config()
    sms_status = test_sms_config()
    return render_template("profile.html", 
        email_configured=email_status['configured'],
        sms_configured=sms_status['configured'])

@app.route("/api/scan", methods=["POST"])
def api_scan():
    """API endpoint for OCR scanning"""
    if 'image' not in request.files:
        return jsonify({"error": "No image provided"}), 400
    
    file = request.files['image']
    if file.filename == '':
        return jsonify({"error": "No file selected"}), 400
    
    if file and allowed_file(file.filename):
        filename = f"api_scan_{uuid.uuid4().hex[:8]}.{file.filename.rsplit('.', 1)[1].lower()}"
        filepath = Path(app.config["UPLOAD_FOLDER"]) / filename
        file.save(filepath)
        
        try:
            ocr_result = scan_medicine_label(str(filepath))
            medicine_info = extract_medicine_info(ocr_result["text"])
            return jsonify({
                "success": True,
                "text": ocr_result["text"],
                "confidence": ocr_result["confidence"],
                "medicine_info": medicine_info
            })
        except Exception as e:
            return jsonify({"error": str(e)}), 500
    else:
        return jsonify({"error": "Invalid file type"}), 400

# Initialize DB when the app starts (local + Render/gunicorn)
init_db()
Path(app.config["UPLOAD_FOLDER"]).mkdir(parents=True, exist_ok=True)

if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=os.getenv("FLASK_ENV") == "development")
