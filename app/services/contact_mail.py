"""Optional Gmail notification after a local contact message commits."""

from email.message import EmailMessage
import re
import smtplib
import ssl

from dotenv import dotenv_values

from app.config import ROOT


def _credentials():
    try:
        local = dotenv_values(ROOT / ".env", encoding="utf-8-sig", interpolate=False)
    except (OSError, UnicodeError):
        return "", ""
    account = (local.get("RETAINIQ_CONTACT_GMAIL") or "").strip()
    password = (local.get("RETAINIQ_GMAIL_APP_PASSWORD") or "").replace(" ", "")
    if not re.fullmatch(r"[a-zA-Z0-9.]+@gmail\.com", account, re.I) or not password:
        return "", ""
    return account, password


def enabled():
    return bool(_credentials()[0])


def notify(reply_to, subject, body):
    account, password = _credentials()
    if not account:
        return "local"
    try:
        message = EmailMessage()
        message["From"] = account
        message["To"] = account
        message["Reply-To"] = reply_to
        message["Subject"] = f"[RetainIQ Contact] {subject}"
        message.set_content(f"Contact email: {reply_to}\n\n{body}")
        with smtplib.SMTP_SSL("smtp.gmail.com", 465, timeout=10,
                              context=ssl.create_default_context()) as client:
            client.login(account, password)
            refused = client.send_message(message, from_addr=account, to_addrs=[account])
            return "failed" if refused else "accepted"
    except (OSError, ValueError, smtplib.SMTPException):
        return "failed"
