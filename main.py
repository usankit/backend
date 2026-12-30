from __future__ import annotations

import html
import os
import re
import smtplib
import sqlite3
from datetime import datetime, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field, field_validator

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "leads.db"


def load_dotenv_file(env_path: Path) -> None:
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


load_dotenv_file(BASE_DIR / ".env")

SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
SMTP_USER = os.getenv("SMTP_USER", "")
SMTP_PASS = os.getenv("SMTP_PASS", "")
NOTIFY_EMAIL = os.getenv("NOTIFY_EMAIL", "usankit28@gmail.com")
FRONTEND_ORIGINS = [
    origin.strip()
    for origin in os.getenv("FRONTEND_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",")
    if origin.strip()
]

app = FastAPI(title="Experts Coder API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def init_db() -> None:
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS enquiries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL,
                phone TEXT DEFAULT '',
                company TEXT DEFAULT '',
                service TEXT NOT NULL,
                description TEXT DEFAULT '',
                email_status TEXT DEFAULT 'Pending',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS visits (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                visitor TEXT NOT NULL,
                path TEXT DEFAULT '/',
                referrer TEXT DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


init_db()


class ContactPayload(BaseModel):
    full_name: str = Field(..., min_length=1, max_length=80)
    email: str = Field(..., min_length=5, max_length=160)
    phone: str = Field(default="", max_length=40)
    company: str = Field(default="", max_length=100)
    service: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="", max_length=5000)
    website: str = Field(default="")

    @field_validator("full_name", "email", "phone", "company", "service", "description", mode="before")
    @classmethod
    def strip_strings(cls, value: Optional[str]) -> str:
        return (value or "").strip()

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", value):
            raise ValueError("Enter a valid email address.")
        return value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        if value and not re.match(r"^[+0-9()\-\s]{7,40}$", value):
            raise ValueError("Enter a valid phone number, or leave this blank.")
        return value


class VisitPayload(BaseModel):
    visitor: str = Field(..., min_length=1, max_length=120)
    path: str = Field(default="/", max_length=300)
    referrer: str = Field(default="", max_length=300)


def build_enquiry_email(payload: ContactPayload, created_at: str) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = f"New Enquiry: {payload.service} — {payload.full_name}"
    msg["From"] = SMTP_USER
    msg["To"] = NOTIFY_EMAIL
    msg["Reply-To"] = payload.email

    phone_text = payload.phone or "Not provided"
    company_text = payload.company or "Not provided"
    description_text = payload.description or "No additional details provided."

    plain = (
        "New Project Enquiry — Experts Coder\n"
        "===================================\n\n"
        f"Name:         {payload.full_name}\n"
        f"Email:        {payload.email}\n"
        f"Phone:        {phone_text}\n"
        f"Company:      {company_text}\n"
        f"Service:      {payload.service}\n"
        f"Submitted At: {created_at}\n\n"
        f"Message / Details:\n{description_text}\n"
    )
    msg.set_content(plain)

    esc = html.escape
    html_body = f"""\
<!doctype html>
<html>
  <body style="margin:0;padding:24px;background:#070B14;font-family:'Segoe UI',Arial,sans-serif;color:#F8FAFC;">
    <div style="max-width:600px;margin:0 auto;background:#111C30;border:1px solid #25344D;border-radius:14px;overflow:hidden;">
      <div style="padding:20px 24px;background:linear-gradient(100deg,#216BFF,#00A6FF);color:#ffffff;">
        <h2 style="margin:0;font-size:20px;">New Project Enquiry</h2>
        <p style="margin:4px 0 0;font-size:13px;opacity:0.9;">Experts Coder Website</p>
      </div>
      <div style="padding:20px 24px;">
        <table style="width:100%;border-collapse:collapse;font-size:14px;">
          <tr>
            <td style="padding:10px 8px;color:#93A4C2;border-bottom:1px solid #25344D;width:130px;"><strong>Name</strong></td>
            <td style="padding:10px 8px;color:#F8FAFC;border-bottom:1px solid #25344D;">{esc(payload.full_name)}</td>
          </tr>
          <tr>
            <td style="padding:10px 8px;color:#93A4C2;border-bottom:1px solid #25344D;"><strong>Email</strong></td>
            <td style="padding:10px 8px;color:#F8FAFC;border-bottom:1px solid #25344D;"><a href="mailto:{esc(payload.email)}" style="color:#7EB6FF;">{esc(payload.email)}</a></td>
          </tr>
          <tr>
            <td style="padding:10px 8px;color:#93A4C2;border-bottom:1px solid #25344D;"><strong>Phone</strong></td>
            <td style="padding:10px 8px;color:#F8FAFC;border-bottom:1px solid #25344D;">{esc(phone_text)}</td>
          </tr>
          <tr>
            <td style="padding:10px 8px;color:#93A4C2;border-bottom:1px solid #25344D;"><strong>Company</strong></td>
            <td style="padding:10px 8px;color:#F8FAFC;border-bottom:1px solid #25344D;">{esc(company_text)}</td>
          </tr>
          <tr>
            <td style="padding:10px 8px;color:#93A4C2;border-bottom:1px solid #25344D;"><strong>Service</strong></td>
            <td style="padding:10px 8px;color:#F8FAFC;border-bottom:1px solid #25344D;">{esc(payload.service)}</td>
          </tr>
          <tr>
            <td style="padding:10px 8px;color:#93A4C2;border-bottom:1px solid #25344D;"><strong>Submitted At</strong></td>
            <td style="padding:10px 8px;color:#F8FAFC;border-bottom:1px solid #25344D;">{esc(created_at)}</td>
          </tr>
        </table>
        <div style="margin-top:18px;padding:14px;background:#0D1423;border:1px solid #25344D;border-radius:10px;">
          <p style="margin:0 0 6px;font-size:12px;text-transform:uppercase;letter-spacing:0.06em;color:#93A4C2;"><strong>Project Details</strong></p>
          <p style="margin:0;white-space:pre-wrap;line-height:1.6;color:#E8EEFC;">{esc(description_text)}</p>
        </div>
        <p style="margin:18px 0 0;font-size:12px;color:#93A4C2;">Hit Reply to respond directly to {esc(payload.full_name)} ({esc(payload.email)}).</p>
      </div>
    </div>
  </body>
</html>
"""
    msg.add_alternative(html_body, subtype="html")
    return msg


def send_notification_email(payload: ContactPayload, created_at: str) -> str:
    if not SMTP_USER or not SMTP_PASS:
        return "Not configured"
    message = build_enquiry_email(payload, created_at)
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=15) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(SMTP_USER, SMTP_PASS)
            server.send_message(message)
        return "Sent"
    except Exception as exc:
        print(f"[email error] Failed to send enquiry email: {exc}")
        return f"Failed: {exc}"


@app.get("/api/health")
def health() -> dict:
    return {
        "status": "ok",
        "notify_email": NOTIFY_EMAIL,
        "email_configured": bool(SMTP_USER and SMTP_PASS),
    }


@app.post("/api/visit")
def track_visit(payload: VisitPayload) -> dict:
    created_at = datetime.now(timezone.utc).isoformat()
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO visits (visitor, path, referrer, created_at) VALUES (?, ?, ?, ?)",
            (payload.visitor, payload.path, payload.referrer, created_at),
        )
        conn.commit()
    return {"ok": True}


@app.post("/api/contact")
def submit_contact(payload: ContactPayload) -> dict:
    # Honeypot spam trap: quietly succeed without emailing or storing.
    if payload.website:
        return {"ok": True, "email_status": "Ignored"}

    if not payload.full_name or not payload.service:
        raise HTTPException(status_code=400, detail="Please complete all required fields.")

    created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    email_status = send_notification_email(payload, created_at)

    with sqlite3.connect(DB_PATH) as conn:
        cur = conn.execute(
            """
            INSERT INTO enquiries (full_name, email, phone, company, service, description, email_status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                payload.full_name,
                payload.email,
                payload.phone,
                payload.company,
                payload.service,
                payload.description,
                email_status,
                created_at,
            ),
        )
        conn.commit()
        enquiry_id = cur.lastrowid

    return {
        "ok": True,
        "id": enquiry_id,
        "email_status": email_status,
        "message": "Thank you for contacting Experts Coder. Your enquiry has been received.",
    }
