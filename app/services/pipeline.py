import logging
from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.domain.guardrails import load_master_profile
from app.domain.models import Job, JobDeliverable, NotificationLog
from app.domain.schemas import ApplicationChannel
from app.services.cv_generator import generate_cover_letter, generate_cv_pdf
from app.services.gmail_auth import is_gmail_configured
from app.services.gmail_drafter import create_email_draft, send_draft
from app.services.notifier import (
    answer_telegram_callback,
    fetch_telegram_updates,
    send_telegram_viable_alert,
)
from app.services.runtime_config import apply_runtime_rules, get_or_create_app_settings

logger = logging.getLogger(__name__)


def process_viable_job(
    db: Session,
    job: Job,
    send_telegram: bool = True,
    settings: Settings | None = None,
) -> JobDeliverable:
    """Generate 1-page ATS CV, cover letter, optional Gmail draft, and Telegram HITL alert."""
    cfg = settings or get_settings()
    if job.evaluation is None:
        raise ValueError("La vacante debe evaluarse antes de generar entregables.")
    runtime = get_or_create_app_settings(db, cfg)
    if job.evaluation.viability_score <= runtime.viability_threshold:
        raise ValueError(
            f"La vacante tiene puntaje {job.evaluation.viability_score}% "
            f"(no supera el umbral de {runtime.viability_threshold}%)."
        )

    if job.deliverable is not None:
        deliverable = job.deliverable
    else:
        profile = apply_runtime_rules(load_master_profile(cfg.master_profile_path), runtime)
        pdf_path, page_count = generate_cv_pdf(
            profile=profile,
            job=job,
            evaluation=job.evaluation,
            output_dir=cfg.generated_pdfs_dir,
            templates_dir=cfg.templates_dir,
        )
        cover_letter = generate_cover_letter(profile=profile, job=job, evaluation=job.evaluation)

        draft_id: str | None = None
        if (
            job.application_channel == ApplicationChannel.DIRECT_EMAIL.value
            and job.application_target
            and is_gmail_configured(cfg)
        ):
            subject = f"Postulación: {job.title} - {profile.candidate.full_name}"
            draft_id = create_email_draft(
                to_email=job.application_target,
                subject=subject,
                body_text=cover_letter,
                pdf_path=pdf_path,
                settings=cfg,
            )

        deliverable = JobDeliverable(
            job_id=job.id,
            cv_focus_used=job.evaluation.recommended_focus,
            cv_pdf_path=str(pdf_path),
            cv_page_count=page_count,
            cover_letter=cover_letter,
            gmail_draft_id=draft_id,
        )
        db.add(deliverable)
        if draft_id:
            job.status = "draft_created"
        elif job.application_channel != ApplicationChannel.DIRECT_EMAIL.value:
            job.status = "manual_pending"
        else:
            job.status = "deliverables_ready"
        db.commit()
        db.refresh(deliverable)
        db.refresh(job)

    if send_telegram:
        delivery_status = "sent"
        error_detail: str | None = None
        try:
            send_telegram_viable_alert(
                job=job,
                evaluation=job.evaluation,
                deliverable=deliverable,
                settings=cfg,
            )
        except Exception as exc:
            delivery_status = "failed"
            error_detail = str(exc)
            logger.exception("Error al enviar notificación Telegram para vacante %s", job.id)

        log_entry = NotificationLog(
            job_id=job.id,
            channel="telegram",
            recipient=cfg.telegram_chat_id or "unconfigured",
            delivery_status=delivery_status,
            error_detail=error_detail,
        )
        db.add(log_entry)
        db.commit()

        if delivery_status == "failed":
            raise RuntimeError(f"Error al notificar por Telegram: {error_detail}")

    return deliverable


def approve_job_application(
    db: Session,
    job: Job,
    settings: Settings | None = None,
) -> Job:
    """Execute Human-in-the-Loop approval: send Gmail draft if present or mark as sent."""
    cfg = settings or get_settings()
    if job.deliverable is None:
        raise ValueError("La vacante no tiene entregables generados para aprobar.")

    if job.deliverable.gmail_draft_id and not job.deliverable.gmail_message_id:
        message_id = send_draft(job.deliverable.gmail_draft_id, settings=cfg)
        job.deliverable.gmail_message_id = message_id

    job.deliverable.human_approved_at = datetime.now(UTC)
    job.status = "sent"
    db.commit()
    db.refresh(job)
    return job


def poll_telegram_approvals(
    db: Session,
    settings: Settings | None = None,
) -> dict[str, int]:
    """Process pending inline Telegram approvals/discards via getUpdates."""
    cfg = settings or get_settings()
    updates = fetch_telegram_updates(settings=cfg)
    approved = 0
    discarded = 0
    ignored = 0
    last_update_id: int | None = None

    for upd in updates:
        last_update_id = max(last_update_id or 0, int(upd.get("update_id", 0)))
        cb = upd.get("callback_query")
        if not cb:
            continue
        sender_id = str(cb.get("from", {}).get("id", ""))
        if cfg.telegram_chat_id and sender_id != str(cfg.telegram_chat_id):
            ignored += 1
            continue

        data = str(cb.get("data", ""))
        if ":" not in data:
            ignored += 1
            continue
        action, raw_id = data.split(":", 1)
        try:
            job_uuid = UUID(raw_id)
        except ValueError:
            ignored += 1
            continue

        job = db.get(Job, job_uuid)
        if job is None:
            answer_telegram_callback(cb["id"], "Vacante no encontrada.", settings=cfg)
            ignored += 1
            continue

        if action == "approve":
            try:
                approve_job_application(db, job, settings=cfg)
                approved += 1
                answer_telegram_callback(
                    cb["id"], f"Aprobada: {job.company} ({job.status}).", settings=cfg
                )
            except Exception as exc:
                answer_telegram_callback(cb["id"], f"Error al aprobar: {exc}", settings=cfg)
                ignored += 1
        elif action == "discard":
            job.status = "discarded"
            db.commit()
            discarded += 1
            answer_telegram_callback(cb["id"], f"Descartada: {job.company}.", settings=cfg)
        else:
            ignored += 1

    if last_update_id is not None:
        fetch_telegram_updates(settings=cfg, offset=last_update_id + 1)

    return {"approved": approved, "discarded": discarded, "ignored": ignored}
