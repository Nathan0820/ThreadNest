"""Send plain-text email over SMTP: Mailpit locally, Amazon SES when hosted."""

import logging
import os
import smtplib
import ssl
from email.message import EmailMessage

logger = logging.getLogger(__name__)


def app_link(path: str, token: str) -> str:
    # The token rides in the fragment, so browsers never send it to a server or in a Referer.
    origin = os.environ.get("APP_ORIGIN", "http://localhost:3000").rstrip("/")
    return f"{origin}{path}#token={token}"


def send(to: str, subject: str, body: str) -> None:
    """Deliver one message. Runs after the response, so failures are logged and never raised."""
    host = os.environ.get("SMTP_HOST")
    if not host:
        logger.info("SMTP_HOST is not set; email not sent")
        return
    message = EmailMessage()
    message["From"] = os.environ.get("MAIL_FROM", "Threadnest <no-reply@localhost>")
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", "587")), timeout=10) as smtp:
            username = os.environ.get("SMTP_USERNAME")
            # Credentials (SES) require TLS; the local Mailpit catcher has neither.
            if username:
                smtp.starttls(context=ssl.create_default_context())
                smtp.login(username, os.environ["SMTP_PASSWORD"])
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        # Never log the body: it holds a live token.
        logger.error("Email delivery failed: %s", type(exc).__name__)
