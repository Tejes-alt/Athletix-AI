"""Configurable email delivery with safe in-memory outbox for development/testing."""
import json, logging, smtplib
from email.message import EmailMessage
from app.core.config import get_settings

log = logging.getLogger(__name__)
DEV_OUTBOX: list[dict] = []


def clear_outbox() -> None:
    DEV_OUTBOX.clear()


def send_email(to: str, subject: str, body: str, *, meta: dict | None = None) -> bool:
    """Send an email via SMTP when configured, or record safely in DEV_OUTBOX in dev/test mode."""
    s = get_settings()
    if s.email_provider == "smtp" and s.smtp_host:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = s.smtp_from
        msg["To"] = to
        msg.set_content(body)
        try:
            with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as server:
                server.starttls()
                if s.smtp_user and s.smtp_password:
                    server.login(s.smtp_user, s.smtp_password)
                server.send_message(msg)
            return True
        except Exception as exc:
            log.warning("SMTP email delivery failed: %s", type(exc).__name__)
            return False

    # Test adapter: same application flow, delivered to a local file a browser test can read.
    if s.email_provider == "file" and s.app_env in ("development", "test"):
        with open(s.email_outbox_path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"to": to, "subject": subject, "body": body, "meta": meta or {}}) + "\n")
        return True

    # Console / test outbox: never log raw reset/verification tokens in production logs
    if s.app_env == "development":
        DEV_OUTBOX.append({"to": to, "subject": subject, "body": body, "meta": meta or {}})
        log.info("Queued development email (subject=%s) for recipient", subject)
        return True
    log.warning("Email provider not configured in %s mode; email not sent (subject=%s)", s.app_env, subject)
    return False
