import base64
import logging
import re
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from app.core.config import Settings, get_settings
from app.domain.schemas import ApplicationChannel, CollectedJob, JobSource
from app.services.gmail_auth import get_gmail_service

logger = logging.getLogger(__name__)

_LINKEDIN_JOB_ID_RE = re.compile(r"/jobs/view/(\d+)")


def parse_linkedin_alert_html(html: str, email_subject: str = "") -> list[CollectedJob]:
    """Extract normalized LinkedIn job offers from an alert email HTML body."""
    soup = BeautifulSoup(html, "html.parser")
    results: list[CollectedJob] = []
    seen_ids: set[str] = set()

    for link in soup.select("a[href]"):
        href = str(link.get("href", "")).strip()
        match = _LINKEDIN_JOB_ID_RE.search(href)
        if not match:
            continue

        job_id = match.group(1)
        if job_id in seen_ids:
            continue

        title = link.get_text(" ", strip=True)
        if not title or len(title) < 4 or "ver empleo" in title.lower():
            continue

        seen_ids.add(job_id)
        parsed = urlparse(href)
        clean_url = f"https://{parsed.netloc or 'www.linkedin.com'}/jobs/view/{job_id}"

        parent_text = link.parent.get_text(" | ", strip=True) if link.parent else title
        company = "LinkedIn Empresa"
        location = "Bolivia"
        if link.parent and link.parent.parent:
            block_text = link.parent.parent.get_text("\n", strip=True)
            lines = [
                ln.strip()
                for ln in block_text.splitlines()
                if ln.strip() and ln.strip() != title
            ]
            if lines:
                company = lines[0][:180]
            if len(lines) > 1:
                location = lines[1][:120]

        description = (
            f"Alerta LinkedIn ({email_subject}). Puesto: {title}. "
            f"Empresa: {company}. Ubicación: {location}. Contexto: {parent_text}"
        )
        results.append(
            CollectedJob(
                source=JobSource.GMAIL_LINKEDIN,
                external_job_id=job_id,
                url=clean_url,
                company=company,
                title=title[:200],
                location=location,
                raw_description=description,
                application_channel=ApplicationChannel.PORTAL_INTERNAL,
                application_target=clean_url,
            )
        )

    return results


def _extract_html_from_payload(payload: dict) -> str:
    mime_type = str(payload.get("mimeType", ""))
    body_data = payload.get("body", {}).get("data")
    if mime_type == "text/html" and body_data:
        return base64.urlsafe_b64decode(body_data).decode("utf-8", errors="replace")

    for part in payload.get("parts", []) or []:
        found = _extract_html_from_payload(part)
        if found:
            return found

    if body_data:
        return base64.urlsafe_b64decode(body_data).decode("utf-8", errors="replace")
    return ""


def collect_linkedin_gmail_alerts(
    settings: Settings | None = None,
    max_results: int = 10,
) -> list[CollectedJob]:
    """Read recent LinkedIn job alert emails via Gmail API without scraping LinkedIn."""
    cfg = settings or get_settings()
    service = get_gmail_service(cfg)
    query = "from:(jobs-noreply@linkedin.com OR jobalerts-noreply@linkedin.com) newer_than:7d"

    listing = (
        service.users()
        .messages()
        .list(userId="me", q=query, maxResults=max_results)
        .execute()
    )
    messages = listing.get("messages", [])
    collected: list[CollectedJob] = []

    for msg_ref in messages:
        msg = (
            service.users()
            .messages()
            .get(userId="me", id=msg_ref["id"], format="full")
            .execute()
        )
        payload = msg.get("payload", {})
        headers = {
            h.get("name", "").lower(): h.get("value", "")
            for h in payload.get("headers", [])
        }
        subject = headers.get("subject", "Alerta LinkedIn")
        html = _extract_html_from_payload(payload)
        if not html:
            continue
        collected.extend(parse_linkedin_alert_html(html, email_subject=subject))

    logger.info("Recolectadas %d ofertas desde alertas LinkedIn en Gmail.", len(collected))
    return collected
