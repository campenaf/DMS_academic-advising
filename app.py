
import os
import sqlite3
import smtplib
import mimetypes
from datetime import datetime
from email.message import EmailMessage
from functools import wraps
from pathlib import Path

from flask import (
    Flask, render_template, request, redirect, url_for, flash,
    send_from_directory, session, abort
)
from werkzeug.utils import secure_filename

BASE_DIR = Path(__file__).resolve().parent
UPLOAD_DIR = BASE_DIR / "uploads"
DB_PATH = BASE_DIR / "advising.db"
UPLOAD_DIR.mkdir(exist_ok=True)

ALLOWED_EXTENSIONS = {"pdf", "doc", "docx"}
MAX_FILE_SIZE_MB = 10

app = Flask(__name__)
app.secret_key = os.environ.get("FLASK_SECRET_KEY", "change-this-in-production")
app.config["MAX_CONTENT_LENGTH"] = MAX_FILE_SIZE_MB * 1024 * 1024

ADVISER_PASSWORD = os.environ.get("ADVISER_PASSWORD", "dms-adviser")


def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with db() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS submissions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                student_name TEXT NOT NULL,
                student_id TEXT NOT NULL,
                student_email TEXT NOT NULL,
                program TEXT NOT NULL,
                adviser_name TEXT NOT NULL,
                original_filename TEXT NOT NULL,
                stored_filename TEXT NOT NULL,
                signed_filename TEXT,
                status TEXT NOT NULL DEFAULT 'Pending Adviser Review',
                submitted_at TEXT NOT NULL,
                sent_at TEXT
            )
        """)


init_db()


def allowed_file(filename):
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def adviser_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not session.get("adviser_logged_in"):
            return redirect(url_for("adviser_login"))
        return view(*args, **kwargs)
    return wrapped


@app.get("/")
def home():
    return render_template("index.html")


@app.post("/submit")
def submit_slip():
    student_name = request.form.get("student_name", "").strip()
    student_id = request.form.get("student_id", "").strip()
    student_email = request.form.get("student_email", "").strip()
    program = request.form.get("program", "").strip()
    adviser_name = request.form.get("adviser_name", "").strip()
    file = request.files.get("slip")

    if not all([student_name, student_id, student_email, program, adviser_name, file]):
        flash("Please complete all required fields and attach your advising slip.", "error")
        return redirect(url_for("home"))

    if not allowed_file(file.filename):
        flash("Only PDF, DOC, and DOCX files are accepted.", "error")
        return redirect(url_for("home"))

    safe_original = secure_filename(file.filename)
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
    stored_filename = f"{timestamp}_{secure_filename(student_id)}_{safe_original}"
    file.save(UPLOAD_DIR / stored_filename)

    with db() as conn:
        conn.execute("""
            INSERT INTO submissions (
                student_name, student_id, student_email, program, adviser_name,
                original_filename, stored_filename, submitted_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            student_name, student_id, student_email, program, adviser_name,
            safe_original, stored_filename, datetime.now().isoformat(timespec="seconds")
        ))

    flash("Your academic advising slip was submitted successfully.", "success")
    return redirect(url_for("home"))


@app.get("/adviser/login")
def adviser_login():
    return render_template("login.html")


@app.post("/adviser/login")
def adviser_login_post():
    if request.form.get("password", "") == ADVISER_PASSWORD:
        session["adviser_logged_in"] = True
        return redirect(url_for("dashboard"))
    flash("Incorrect adviser access code.", "error")
    return redirect(url_for("adviser_login"))


@app.get("/adviser/logout")
def adviser_logout():
    session.clear()
    return redirect(url_for("home"))


@app.get("/adviser")
@adviser_required
def dashboard():
    with db() as conn:
        rows = conn.execute(
            "SELECT * FROM submissions ORDER BY id DESC"
        ).fetchall()
    return render_template("dashboard.html", submissions=rows)


@app.get("/download/original/<int:submission_id>")
@adviser_required
def download_original(submission_id):
    with db() as conn:
        row = conn.execute("SELECT * FROM submissions WHERE id=?", (submission_id,)).fetchone()
    if not row:
        abort(404)
    return send_from_directory(
        UPLOAD_DIR, row["stored_filename"],
        as_attachment=True, download_name=row["original_filename"]
    )


@app.get("/download/signed/<int:submission_id>")
@adviser_required
def download_signed(submission_id):
    with db() as conn:
        row = conn.execute("SELECT * FROM submissions WHERE id=?", (submission_id,)).fetchone()
    if not row or not row["signed_filename"]:
        abort(404)
    return send_from_directory(UPLOAD_DIR, row["signed_filename"], as_attachment=True)


@app.post("/adviser/upload-signed/<int:submission_id>")
@adviser_required
def upload_signed(submission_id):
    file = request.files.get("signed_slip")
    if not file or not file.filename:
        flash("Please select the signed advising slip.", "error")
        return redirect(url_for("dashboard"))

    if not allowed_file(file.filename):
        flash("Only PDF, DOC, and DOCX files are accepted.", "error")
        return redirect(url_for("dashboard"))

    with db() as conn:
        row = conn.execute("SELECT * FROM submissions WHERE id=?", (submission_id,)).fetchone()
        if not row:
            abort(404)

        timestamp = datetime.now().strftime("%Y%m%d%H%M%S%f")
        filename = f"signed_{timestamp}_{secure_filename(file.filename)}"
        file.save(UPLOAD_DIR / filename)

        conn.execute("""
            UPDATE submissions
            SET signed_filename=?, status='Signed - Ready to Email'
            WHERE id=?
        """, (filename, submission_id))

    flash("Signed advising slip uploaded.", "success")
    return redirect(url_for("dashboard"))


def send_signed_form(to_email, student_name, signed_path):
    smtp_host = os.environ.get("SMTP_HOST")
    smtp_port = int(os.environ.get("SMTP_PORT", "587"))
    smtp_user = os.environ.get("SMTP_USER")
    smtp_password = os.environ.get("SMTP_PASSWORD")
    smtp_from = os.environ.get("SMTP_FROM", smtp_user or "")
    smtp_use_tls = os.environ.get("SMTP_USE_TLS", "true").lower() == "true"

    if not all([smtp_host, smtp_user, smtp_password, smtp_from]):
        raise RuntimeError(
            "SMTP is not configured. Set SMTP_HOST, SMTP_PORT, SMTP_USER, "
            "SMTP_PASSWORD, and SMTP_FROM."
        )

    msg = EmailMessage()
    msg["Subject"] = "DMS Academic Advising Slip - Signed Copy"
    msg["From"] = smtp_from
    msg["To"] = to_email
    msg.set_content(
        f"""Dear {student_name},

Greetings in St. La Salle!

Attached is the signed copy of your DMS Academic Advising Slip.

Please retain this document for your reference and follow the courses indicated by your academic adviser.

Thank you.

Department of Mathematics and Statistics
De La Salle University
"""
    )

    ctype, encoding = mimetypes.guess_type(str(signed_path))
    if ctype is None or encoding is not None:
        ctype = "application/octet-stream"
    maintype, subtype = ctype.split("/", 1)

    with open(signed_path, "rb") as f:
        msg.add_attachment(
            f.read(),
            maintype=maintype,
            subtype=subtype,
            filename=signed_path.name
        )

    with smtplib.SMTP(smtp_host, smtp_port) as server:
        if smtp_use_tls:
            server.starttls()
        server.login(smtp_user, smtp_password)
        server.send_message(msg)


@app.post("/adviser/email/<int:submission_id>")
@adviser_required
def email_signed(submission_id):
    with db() as conn:
        row = conn.execute("SELECT * FROM submissions WHERE id=?", (submission_id,)).fetchone()

    if not row:
        abort(404)
    if not row["signed_filename"]:
        flash("Upload the signed advising slip first.", "error")
        return redirect(url_for("dashboard"))

    signed_path = UPLOAD_DIR / row["signed_filename"]

    try:
        send_signed_form(row["student_email"], row["student_name"], signed_path)
    except Exception as exc:
        flash(f"Email could not be sent: {exc}", "error")
        return redirect(url_for("dashboard"))

    with db() as conn:
        conn.execute("""
            UPDATE submissions
            SET status='Sent to Student', sent_at=?
            WHERE id=?
        """, (datetime.now().isoformat(timespec="seconds"), submission_id))

    flash(f"Signed form emailed to {row['student_email']}.", "success")
    return redirect(url_for("dashboard"))


@app.errorhandler(413)
def too_large(_):
    flash(f"File too large. Maximum upload size is {MAX_FILE_SIZE_MB} MB.", "error")
    return redirect(url_for("home"))


if __name__ == "__main__":
    app.run(debug=True)
