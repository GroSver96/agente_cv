import html
import logging
from pathlib import Path
from uuid import UUID

import httpx

from app.core.config import Settings, get_settings
from app.domain.models import Job, JobDeliverable, JobEvaluation
from app.domain.schemas import ApplicationChannel

logger = logging.getLogger(__name__)

_CHANNEL_LABELS = {
    ApplicationChannel.DIRECT_EMAIL.value: "Correo directo",
    ApplicationChannel.EVALUAR.value: "Plataforma Evaluar",
    ApplicationChannel.YONDUR.value: "Plataforma Yondur",
    ApplicationChannel.GOOGLE_FORMS.value: "Google Forms",
    ApplicationChannel.QR.value: "Código QR",
    ApplicationChannel.PORTAL_INTERNAL.value: "Botón interno del portal",
    ApplicationChannel.UNKNOWN.value: "Por verificar",
}


def format_telegram_job_message(
    job: Job,
    evaluation: JobEvaluation,
    deliverable: JobDeliverable,
) -> str:
    """Build an escaped Spanish HTML notification summary for Telegram."""
    channel_label = _CHANNEL_LABELS.get(job.application_channel, job.application_channel)
    target = html.escape(job.application_target or job.canonical_url)

    if deliverable.gmail_draft_id:
        draft_id_safe = html.escape(deliverable.gmail_draft_id)
        draft_status = f"Borrador creado en Gmail (ID: <code>{draft_id_safe}</code>)"
    elif job.application_channel == ApplicationChannel.DIRECT_EMAIL.value:
        draft_status = "Correo directo detectado (falta autorizar OAuth de Gmail)"
    else:
        draft_status = "Postulación externa manual (no se envió correo)"

    study_items = "\n".join(
        f"• {html.escape(topic)}" for topic in (evaluation.interview_study_guide or [])[:5]
    )
    if not study_items:
        study_items = "• Repasar requisitos técnicos principales de la oferta"

    gaps_items = ""
    if evaluation.missing_gaps:
        formatted_gaps = "\n".join(f"• {html.escape(g)}" for g in evaluation.missing_gaps[:4])
        gaps_items = f"\n<b>Brechas detectadas:</b>\n{formatted_gaps}\n"

    return (
        f"<b>Nueva vacante viable ({evaluation.viability_score}%)</b>\n\n"
        f"<b>Empresa:</b> {html.escape(job.company)}\n"
        f"<b>Puesto:</b> {html.escape(job.title)}\n"
        f"<b>Enfoque CV:</b> {html.escape(deliverable.cv_focus_used)}\n"
        f"<b>Canal:</b> {html.escape(channel_label)}\n"
        f"<b>Destino/Enlace:</b> {target}\n"
        f"<b>Estado correo:</b> {draft_status}\n"
        f"{gaps_items}\n"
        f"<b>Guía breve para entrevista:</b>\n{study_items}"
    )


def build_hitl_keyboard(job_id: UUID, has_draft: bool) -> dict:
    """Create inline Telegram buttons for Human-in-the-Loop approval."""
    approve_label = "Aprobar y enviar Gmail" if has_draft else "Marcar como postulado"
    return {
        "inline_keyboard": [
            [
                {"text": approve_label, "callback_data": f"approve:{job_id}"},
                {"text": "Descartar", "callback_data": f"discard:{job_id}"},
            ]
        ]
    }


def send_telegram_viable_alert(
    job: Job,
    evaluation: JobEvaluation,
    deliverable: JobDeliverable,
    settings: Settings | None = None,
) -> None:
    """Send Spanish summary + inline HITL buttons + 1-page PDF CV to Telegram."""
    cfg = settings or get_settings()
    if not cfg.telegram_bot_token or not cfg.telegram_chat_id:
        raise RuntimeError("TELEGRAM_BOT_TOKEN o TELEGRAM_CHAT_ID no están configurados en .env")

    base_url = f"https://api.telegram.org/bot{cfg.telegram_bot_token}"
    message_text = format_telegram_job_message(job, evaluation, deliverable)
    keyboard = build_hitl_keyboard(job.id, has_draft=bool(deliverable.gmail_draft_id))
    pdf_path = Path(deliverable.cv_pdf_path)

    with httpx.Client(timeout=20.0) as client:
        msg_resp = client.post(
            f"{base_url}/sendMessage",
            json={
                "chat_id": cfg.telegram_chat_id,
                "text": message_text,
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
                "reply_markup": keyboard,
            },
        )
        msg_resp.raise_for_status()

        if pdf_path.exists():
            with pdf_path.open("rb") as pdf_file:
                doc_resp = client.post(
                    f"{base_url}/sendDocument",
                    data={
                        "chat_id": cfg.telegram_chat_id,
                        "caption": f"CV 1 pág. ATS — {job.company} ({job.title})",
                    },
                    files={"document": (pdf_path.name, pdf_file, "application/pdf")},
                )
                doc_resp.raise_for_status()


def fetch_telegram_updates(
    settings: Settings | None = None,
    offset: int | None = None,
) -> list[dict]:
    """Fetch pending callback updates from Telegram Bot API via getUpdates."""
    cfg = settings or get_settings()
    if not cfg.telegram_bot_token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN no está configurado en .env")

    params: dict[str, object] = {"timeout": 1, "allowed_updates": ["callback_query"]}
    if offset is not None:
        params["offset"] = offset

    with httpx.Client(timeout=15.0) as client:
        resp = client.get(
            f"https://api.telegram.org/bot{cfg.telegram_bot_token}/getUpdates",
            params=params,
        )
        resp.raise_for_status()
        payload = resp.json()
        return list(payload.get("result", []))


def answer_telegram_callback(
    callback_query_id: str,
    text: str,
    settings: Settings | None = None,
) -> None:
    """Acknowledge a Telegram inline button click."""
    cfg = settings or get_settings()
    if not cfg.telegram_bot_token:
        return
    with httpx.Client(timeout=10.0) as client:
        resp = client.post(
            f"https://api.telegram.org/bot{cfg.telegram_bot_token}/answerCallbackQuery",
            json={"callback_query_id": callback_query_id, "text": text[:190]},
        )
        resp.raise_for_status()
