"""Send plain-text email: over SMTP to Mailpit locally, or through the Amazon SES API when SES_FROM is set."""

import logging
import os
import smtplib
from email.message import EmailMessage
from functools import cache

logger = logging.getLogger(__name__)


def app_link(path: str, token: str) -> str:
    # The token rides in the fragment, so browsers never send it to a server or in a Referer.
    origin = os.environ.get("APP_ORIGIN", "http://localhost:3000").rstrip("/")
    return f"{origin}{path}#token={token}"


@cache
def ses_client():
    import boto3
    from botocore.config import Config

    # Over HTTPS with the task's own role: no stored password, and no mail port to open.
    return boto3.client("sesv2", config=Config(connect_timeout=5, read_timeout=10, retries={"mode": "standard"}))


def send_ses(sender: str, to: str, subject: str, body: str) -> None:
    from botocore.exceptions import BotoCoreError, ClientError

    try:
        ses_client().send_email(
            FromEmailAddress=sender,
            Destination={"ToAddresses": [to]},
            Content={"Simple": {
                "Subject": {"Data": subject, "Charset": "UTF-8"},
                "Body": {"Text": {"Data": body, "Charset": "UTF-8"}},
            }},
        )
    except ClientError as exc:
        # Only the code: the message can name the member's address.
        logger.error("Email delivery failed: %s", exc.response.get("Error", {}).get("Code"))
    except BotoCoreError as exc:
        logger.error("Email delivery failed: %s", type(exc).__name__)


def send(to: str, subject: str, body: str) -> None:
    """Deliver one message. Runs after the response, so failures are logged and never raised."""
    if sender := os.environ.get("SES_FROM"):
        return send_ses(sender, to, subject, body)
    host = os.environ.get("SMTP_HOST")
    if not host:
        logger.info("Neither SES_FROM nor SMTP_HOST is set; email not sent")
        return
    message = EmailMessage()
    message["From"] = os.environ.get("MAIL_FROM", "Threadnest <no-reply@localhost>")
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    try:
        with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", "587")), timeout=10) as smtp:
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as exc:
        # Never log the body: it holds a live token.
        logger.error("Email delivery failed: %s", type(exc).__name__)
