import hashlib
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.domain.models import Job
from app.domain.schemas import CollectedJob
from app.services.channel_detector import detect_application_channel

_TRACKING_PARAM_PREFIXES = ("utm_", "fbclid", "gclid", "trk", "ref")


def canonicalize_url(raw_url: str) -> str:
    """Normalize URL and strip tracking query parameters for reliable deduplication."""
    parsed = urlparse(raw_url.strip())
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    path = parsed.path.rstrip("/") or "/"

    filtered_query = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if not k.lower().startswith(_TRACKING_PARAM_PREFIXES)
    ]
    query = urlencode(sorted(filtered_query))
    return urlunparse((scheme, netloc, path, "", query, ""))


def compute_url_hash(canonical_url: str) -> str:
    """Return SHA-256 hex digest of a canonical job URL."""
    return hashlib.sha256(canonical_url.encode("utf-8")).hexdigest()


def ingest_job(db: Session, job_in: CollectedJob) -> tuple[Job, bool]:
    """Insert a job if new; otherwise return the existing row with is_duplicate=True."""
    canonical_url = canonicalize_url(job_in.url)
    url_hash = compute_url_hash(canonical_url)

    conditions = [Job.url_hash == url_hash]
    if job_in.external_job_id:
        conditions.append(
            (Job.source == job_in.source.value) & (Job.external_job_id == job_in.external_job_id)
        )

    existing = db.scalar(select(Job).where(or_(*conditions)))
    if existing is not None:
        return existing, True

    channel = job_in.application_channel
    target = job_in.application_target
    if channel is None:
        channel, detected_target = detect_application_channel(job_in.raw_description, canonical_url)
        target = target or detected_target

    job = Job(
        source=job_in.source.value,
        external_job_id=job_in.external_job_id,
        canonical_url=canonical_url,
        url_hash=url_hash,
        company=job_in.company.strip(),
        title=job_in.title.strip(),
        location=job_in.location.strip() if job_in.location else None,
        raw_description=job_in.raw_description.strip(),
        application_channel=channel.value,
        application_target=target,
        status="ingested",
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job, False
