from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import Resource, build

from app.core.config import Settings, get_settings

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.compose",
]


def is_gmail_configured(settings: Settings | None = None) -> bool:
    """Return True when an authorized Gmail OAuth token file is present."""
    cfg = settings or get_settings()
    return cfg.gmail_token_path.exists()


def load_gmail_credentials(settings: Settings | None = None) -> Credentials:
    """Load and refresh local OAuth2 credentials for Gmail API."""
    cfg = settings or get_settings()
    if not cfg.gmail_token_path.exists():
        raise FileNotFoundError(
            f"No se encontró token OAuth de Gmail en '{cfg.gmail_token_path}'. "
            "Ejecuta scripts/auth_gmail.py tras colocar client_secret.json."
        )

    creds = Credentials.from_authorized_user_file(str(cfg.gmail_token_path), GMAIL_SCOPES)
    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        cfg.gmail_token_path.write_text(creds.to_json(), encoding="utf-8")

    if not creds.valid:
        raise RuntimeError("Las credenciales OAuth2 de Gmail no son válidas o expiraron.")
    return creds


def get_gmail_service(settings: Settings | None = None) -> Resource:
    """Build an authenticated Gmail API v1 client."""
    creds = load_gmail_credentials(settings)
    return build("gmail", "v1", credentials=creds, cache_discovery=False)
