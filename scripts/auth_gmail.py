"""Script local de un solo uso para autorizar Gmail API vía OAuth2."""

from google_auth_oauthlib.flow import InstalledAppFlow

from app.core.config import get_settings
from app.services.gmail_auth import GMAIL_SCOPES


def main() -> None:
    settings = get_settings()
    if not settings.gmail_credentials_path.exists():
        raise SystemExit(
            f"Error: coloca tu archivo OAuth de Google Cloud en "
            f"'{settings.gmail_credentials_path}'."
        )

    flow = InstalledAppFlow.from_client_secrets_file(
        str(settings.gmail_credentials_path),
        GMAIL_SCOPES,
    )
    creds = flow.run_local_server(port=0, open_browser=False)
    settings.gmail_token_path.parent.mkdir(parents=True, exist_ok=True)
    settings.gmail_token_path.write_text(creds.to_json(), encoding="utf-8")
    print(f"Token guardado correctamente en: {settings.gmail_token_path}")


if __name__ == "__main__":
    main()
