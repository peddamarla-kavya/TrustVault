import json
import os
import urllib.request
from flask import current_app


def send_email(to, subject, text):
    """Send through Brevo's HTTPS API (Render free blocks SMTP ports).
    Without configuration the message goes to the server log only."""
    key = os.environ.get("BREVO_API_KEY")
    sender = os.environ.get("MAIL_SENDER")
    if not key or not sender:
        current_app.logger.warning("MAIL NOT CONFIGURED -> to=%s subject=%s\n%s", to, subject, text)
        return False
    body = json.dumps({
        "sender": {"name": "TrustVault", "email": sender},
        "to": [{"email": to}],
        "subject": subject,
        "textContent": text,
    }).encode()
    req = urllib.request.Request(
        "https://api.brevo.com/v3/smtp/email", data=body, method="POST",
        headers={"api-key": key, "content-type": "application/json", "accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return 200 <= r.status < 300
    except Exception as exc:
        current_app.logger.error("mail failed: %s", exc)
        return False