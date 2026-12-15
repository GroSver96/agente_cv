import re

from app.domain.schemas import ApplicationChannel

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_GOOGLE_FORMS_RE = re.compile(r"https?://(?:docs\.google\.com/forms|forms\.gle)/[^\s)\"'>]+", re.I)
_EVALUAR_RE = re.compile(r"https?://[^\s)\"'>]*evaluar\.com[^\s)\"'>]*", re.I)
_YONDUR_RE = re.compile(r"https?://[^\s)\"'>]*yondur[^\s)\"'>]*", re.I)
_QR_RE = re.compile(r"\b(c[oó]digo\s+qr|escanear?\s+(el\s+)?qr|qr\s+code)\b", re.I)

_IGNORED_EMAIL_PREFIXES = ("noreply@", "no-reply@", "donotreply@", "example@")
_PORTAL_DOMAINS = ("trabajopolis.bo", "trabajito.com.bo", "trabajando.com.bo", "linkedin.com")


def detect_application_channel(
    description: str,
    url: str = "",
) -> tuple[ApplicationChannel, str | None]:
    """Detect how a candidate must apply (direct email, ATS form, QR, or portal)."""
    combined = f"{url}\n{description}"

    if match := _EVALUAR_RE.search(combined):
        return ApplicationChannel.EVALUAR, match.group(0)
    if "evaluar.com" in combined.lower():
        return ApplicationChannel.EVALUAR, url or None

    if match := _YONDUR_RE.search(combined):
        return ApplicationChannel.YONDUR, match.group(0)
    if "yondur" in combined.lower():
        return ApplicationChannel.YONDUR, url or None

    if match := _GOOGLE_FORMS_RE.search(combined):
        return ApplicationChannel.GOOGLE_FORMS, match.group(0)

    for email_match in _EMAIL_RE.finditer(description):
        email = email_match.group(0)
        if not email.lower().startswith(_IGNORED_EMAIL_PREFIXES):
            return ApplicationChannel.DIRECT_EMAIL, email

    if _QR_RE.search(description):
        return ApplicationChannel.QR, url or None

    lower_url = url.lower()
    if any(domain in lower_url for domain in _PORTAL_DOMAINS):
        return ApplicationChannel.PORTAL_INTERNAL, url

    return ApplicationChannel.UNKNOWN, url or None
