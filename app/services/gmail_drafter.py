import base64
from email.message import EmailMessage
from pathlib import Path

from app.core.config import Settings, get_settings
from app.services.gmail_auth import get_gmail_service


def build_application_email(
    to_email: str,
    subject: str,
    body_text: str,
    pdf_path: Path,
) -> EmailMessage:
    """Build a MIME email with the 1-page PDF CV attached."""
    msg = EmailMessage()
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body_text, charset="utf-8")

    pdf_bytes = pdf_path.read_bytes()
    msg.add_attachment(
        pdf_bytes,
        maintype="application",
        subtype="pdf",
        filename=pdf_path.name,
    )
    return msg


def create_email_draft(
    to_email: str,
    subject: str,
    body_text: str,
    pdf_path: Path,
    settings: Settings | None = None,
) -> str:
    """Create a Gmail draft (without sending) and return the draft ID."""
    cfg = settings or get_settings()
    service = get_gmail_service(cfg)
    msg = build_application_email(
        to_email=to_email,
        subject=subject,
        body_text=body_text,
        pdf_path=pdf_path,
    )
    encoded_raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
    draft = (
        service.users()
        .drafts()
        .create(userId="me", body={"message": {"raw": encoded_raw}})
        .execute()
    )
    return str(draft["id"])


def send_draft(draft_id: str, settings: Settings | None = None) -> str:
    """Send a previously created Gmail draft after explicit human approval."""
    cfg = settings or get_settings()
    service = get_gmail_service(cfg)
    sent = (
        service.users()
        .drafts()
        .send(userId="me", body={"id": draft_id})
        .execute()
    )
    return str(sent["id"])
