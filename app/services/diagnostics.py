import os
from typing import Any

import httpx
from google import genai
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.services.gmail_auth import get_gmail_service, is_gmail_configured


def check_integrations_health(
    db: Session,
    settings: Settings | None = None,
    run_live_checks: bool = False,
) -> list[dict[str, Any]]:
    """Inspect status of PostgreSQL, Gemini, Gmail OAuth2, Telegram, and PDF storage."""
    cfg = settings or get_settings()
    results: list[dict[str, Any]] = []

    # 1. PostgreSQL
    try:
        db.execute(text("SELECT 1"))
        results.append(
            {
                "name": "PostgreSQL 16",
                "status": "ok",
                "detail": "Conexión activa y tablas operativas.",
            }
        )
    except Exception as exc:
        results.append({"name": "PostgreSQL 16", "status": "error", "detail": str(exc)})

    # 2. Gemini API
    if not cfg.gemini_api_key:
        results.append(
            {"name": "Gemini API", "status": "error", "detail": "Falta GEMINI_API_KEY en .env."}
        )
    elif run_live_checks:
        try:
            client = genai.Client(api_key=cfg.gemini_api_key)
            next(iter(client.models.list()), None)
            results.append(
                {
                    "name": "Gemini API",
                    "status": "ok",
                    "detail": f"Autenticación OK (modelo base: {cfg.gemini_model}).",
                }
            )
        except Exception as exc:
            results.append(
                {"name": "Gemini API", "status": "error", "detail": f"Error API: {exc}"}
            )
    else:
        results.append(
            {
                "name": "Gemini API",
                "status": "ok",
                "detail": f"Clave configurada (modelo base: {cfg.gemini_model}).",
            }
        )

    # 3. Gmail API OAuth2
    token_path = cfg.gmail_token_path
    if not is_gmail_configured(cfg):
        results.append(
            {
                "name": "Gmail API (OAuth2)",
                "status": "warning",
                "detail": (
                    "Sin token.json (opcional: solo lectura de alertas LinkedIn y borradores)."
                ),
            }
        )
    elif not os.access(token_path, os.W_OK):
        results.append(
            {
                "name": "Gmail API (OAuth2)",
                "status": "error",
                "detail": f"Sin permiso de escritura en {token_path} (revisa chown 1000:1000).",
            }
        )
    elif run_live_checks:
        try:
            svc = get_gmail_service(cfg)
            profile = svc.users().getProfile(userId="me").execute()
            results.append(
                {
                    "name": "Gmail API (OAuth2)",
                    "status": "ok",
                    "detail": f"Conectado a {profile.get('emailAddress')}.",
                }
            )
        except Exception as exc:
            results.append(
                {"name": "Gmail API (OAuth2)", "status": "error", "detail": f"Error OAuth: {exc}"}
            )
    else:
        results.append(
            {
                "name": "Gmail API (OAuth2)",
                "status": "ok",
                "detail": "token.json presente y con permisos de escritura.",
            }
        )

    # 4. Telegram Bot API
    if not cfg.telegram_bot_token or not cfg.telegram_chat_id:
        results.append(
            {
                "name": "Telegram Bot HITL",
                "status": "error",
                "detail": "Falta TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID en .env.",
            }
        )
    elif run_live_checks:
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(
                    f"https://api.telegram.org/bot{cfg.telegram_bot_token}/getMe"
                )
                resp.raise_for_status()
                bot_user = resp.json().get("result", {}).get("username", "bot")
            results.append(
                {
                    "name": "Telegram Bot HITL",
                    "status": "ok",
                    "detail": f"Conectado como @{bot_user} (Chat ID configurado).",
                }
            )
        except Exception as exc:
            results.append(
                {"name": "Telegram Bot HITL", "status": "error", "detail": f"Error red/API: {exc}"}
            )
    else:
        results.append(
            {
                "name": "Telegram Bot HITL",
                "status": "ok",
                "detail": "Token y Chat ID configurados.",
            }
        )

    # 5. Almacenamiento de PDFs
    pdfs_dir = cfg.generated_pdfs_dir
    if pdfs_dir.exists() and os.access(pdfs_dir, os.W_OK):
        results.append(
            {
                "name": "Generador PDF ATS",
                "status": "ok",
                "detail": f"Carpeta {pdfs_dir} con permisos de escritura.",
            }
        )
    else:
        results.append(
            {
                "name": "Generador PDF ATS",
                "status": "error",
                "detail": f"Sin permiso de escritura en {pdfs_dir}.",
            }
        )

    return results
