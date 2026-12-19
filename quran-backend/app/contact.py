"""Contact form: message file mein save hota hai aur SMTP set ho to email bhi jati hai."""
import json
import os
import re
import smtplib
import time
from email.message import EmailMessage

from pydantic import BaseModel, Field, field_validator

from .config import settings

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ContactIn(BaseModel):
    name: str = Field(min_length=2, max_length=80)
    email: str = Field(max_length=120)
    message: str = Field(min_length=10, max_length=3000)
    website: str | None = None  # honeypot: asli users isko khali chhodte hain

    @field_validator("name", "email", "message")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    @field_validator("email")
    @classmethod
    def _email(cls, v: str) -> str:
        if not EMAIL_RE.match(v):
            raise ValueError("Invalid email address")
        return v


def save_and_send(msg: ContactIn) -> None:
    record = {"name": msg.name, "email": msg.email, "message": msg.message, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
    try:
        os.makedirs(settings.data_dir, exist_ok=True)
        with open(os.path.join(settings.data_dir, "messages.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    except OSError:
        pass  # read-only disk par bhi email try hoga
    if settings.smtp_host and settings.contact_to:
        email = EmailMessage()
        email["Subject"] = f"[Contact] {msg.name}"
        email["From"] = settings.smtp_user or settings.contact_to
        email["To"] = settings.contact_to
        email["Reply-To"] = msg.email
        email.set_content(f"{msg.message}\n\nFrom: {msg.name} <{msg.email}>")
        try:
            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as s:
                s.starttls()
                if settings.smtp_user:
                    s.login(settings.smtp_user, settings.smtp_pass)
                s.send_message(email)
        except Exception as e:  # noqa: BLE001
            print("contact email failed:", type(e).__name__)
