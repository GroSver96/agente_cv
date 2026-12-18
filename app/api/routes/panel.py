import json
import os
from pathlib import Path
from typing import Annotated
from urllib.parse import quote_plus
from uuid import UUID

from fastapi import APIRouter, Depends, Form, HTTPException, Query, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.database import get_db
from app.domain.guardrails import GuardrailViolationError, validate_master_profile
from app.domain.models import Job, JobEvaluation, ScanRun
from app.domain.schemas import MasterProfile
from app.services.diagnostics import check_integrations_health
from app.services.pipeline import process_viable_job
from app.services.runtime_config import get_or_create_app_settings
from app.services.scheduler import run_full_cycle

router = APIRouter(tags=["panel"])
panel_templates = Jinja2Templates(directory="templates/panel")

DbSession = Annotated[Session, Depends(get_db)]


def _parse_csv(raw: str) -> list[str]:
    return [item.strip() for item in raw.split(",") if item.strip()]


@router.get("/", include_in_schema=False)
def root_redirect() -> RedirectResponse:
    return RedirectResponse(url="/panel", status_code=302)


@router.get("/panel", response_class=HTMLResponse, include_in_schema=False)
def panel_dashboard(
    request: Request,
    db: DbSession,
    status: str | None = Query(default=None),
    live: bool = Query(default=False),
    flash: str | None = Query(default=None),
) -> HTMLResponse:
    cfg = get_settings()
    runtime = get_or_create_app_settings(db, cfg)

    total_jobs = db.scalar(select(func.count(Job.id))) or 0
    viable_jobs = (
        db.scalar(
            select(func.count(JobEvaluation.id)).where(
                JobEvaluation.viability_score > runtime.viability_threshold
            )
        )
        or 0
    )
    discarded_jobs = (
        db.scalar(select(func.count(Job.id)).where(Job.status == "discarded")) or 0
    )
    applied_jobs = (
        db.scalar(
            select(func.count(Job.id)).where(
                Job.status.in_(["draft_created", "sent", "manual_pending", "deliverables_ready"])
            )
        )
        or 0
    )

    recent_runs = list(
        db.scalars(select(ScanRun).order_by(ScanRun.started_at.desc()).limit(10)).all()
    )
    last_run = recent_runs[0] if recent_runs else None

    job_stmt = (
        select(Job)
        .options(selectinload(Job.evaluation), selectinload(Job.deliverable))
        .order_by(Job.discovered_at.desc())
        .limit(30)
    )
    if status:
        job_stmt = job_stmt.where(Job.status == status)
    jobs = list(db.scalars(job_stmt).all())

    integrations = check_integrations_health(db, cfg, run_live_checks=live)

    return panel_templates.TemplateResponse(
        request,
        "dashboard.html",
        {
            "title": "Panel de Control - Agente CV IA",
            "flash": flash,
            "runtime": runtime,
            "stats": {
                "total": total_jobs,
                "viable": viable_jobs,
                "discarded": discarded_jobs,
                "applied": applied_jobs,
            },
            "last_run": last_run,
            "recent_runs": recent_runs,
            "jobs": jobs,
            "status_filter": status,
            "integrations": integrations,
            "live_checked": live,
        },
    )


@router.post("/panel/actions/run-cycle", include_in_schema=False)
def panel_run_cycle(db: DbSession) -> RedirectResponse:
    metrics = run_full_cycle(db, trigger="ui")
    msg = (
        f"Escaneo completado: {metrics['fetched']} leídas, "
        f"{metrics['inserted']} nuevas, {metrics['evaluated']} evaluadas, "
        f"{metrics['notified']} notificadas, {metrics['errors']} errores."
    )
    return RedirectResponse(url=f"/panel?flash={quote_plus(msg)}", status_code=303)


@router.post("/panel/jobs/{job_id}/deliverables", include_in_schema=False)
def panel_generate_deliverables(job_id: UUID, db: DbSession) -> RedirectResponse:
    job = db.scalar(
        select(Job)
        .options(selectinload(Job.evaluation), selectinload(Job.deliverable))
        .where(Job.id == job_id)
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Vacante no encontrada.")
    try:
        process_viable_job(db, job, send_telegram=True)
        msg = f"CV ATS generado y enviado a Telegram para {job.company}."
    except Exception as exc:
        msg = f"No se pudo generar CV: {exc}"
    return RedirectResponse(url=f"/panel?flash={quote_plus(msg)}", status_code=303)


@router.get("/panel/jobs/{job_id}/pdf", include_in_schema=False)
def panel_download_pdf(job_id: UUID, db: DbSession) -> FileResponse:
    job = db.scalar(
        select(Job).options(selectinload(Job.deliverable)).where(Job.id == job_id)
    )
    if job is None or job.deliverable is None:
        raise HTTPException(status_code=404, detail="PDF no encontrado.")
    pdf_path = Path(job.deliverable.cv_pdf_path)
    if not pdf_path.exists():
        raise HTTPException(status_code=404, detail="El archivo PDF no existe en disco.")
    return FileResponse(path=pdf_path, media_type="application/pdf", filename=pdf_path.name)


@router.get("/panel/config", response_class=HTMLResponse, include_in_schema=False)
def panel_config_page(
    request: Request,
    db: DbSession,
    flash: str | None = Query(default=None),
) -> HTMLResponse:
    cfg = get_settings()
    runtime = get_or_create_app_settings(db, cfg)
    profile_path = cfg.master_profile_path
    profile_json = (
        profile_path.read_text(encoding="utf-8") if profile_path.exists() else "{}"
    )
    profile_writable = profile_path.exists() and os.access(profile_path, os.W_OK)

    return panel_templates.TemplateResponse(
        request,
        "config.html",
        {
            "title": "Configuración - Agente CV IA",
            "flash": flash,
            "runtime": runtime,
            "profile_path": str(profile_path),
            "profile_json": profile_json,
            "profile_writable": profile_writable,
        },
    )


@router.post("/panel/config", include_in_schema=False)
def panel_save_config(
    db: DbSession,
    viability_threshold: Annotated[int, Form(ge=0, le=100)],
    scan_interval_minutes: Annotated[int, Form(ge=5, le=1440)],
    scheduler_paused: Annotated[bool, Form()] = False,
    search_keywords: Annotated[str, Form()] = "",
    excluded_stacks: Annotated[str, Form()] = "",
    prohibited_entities: Annotated[str, Form()] = "",
) -> RedirectResponse:
    runtime = get_or_create_app_settings(db)
    runtime.viability_threshold = viability_threshold
    runtime.scan_interval_minutes = scan_interval_minutes
    runtime.scheduler_paused = scheduler_paused
    runtime.search_keywords = _parse_csv(search_keywords)
    runtime.excluded_stacks = _parse_csv(excluded_stacks)
    runtime.prohibited_entities = _parse_csv(prohibited_entities)
    db.commit()
    return RedirectResponse(
        url=f"/panel/config?flash={quote_plus('Configuración guardada correctamente.')}",
        status_code=303,
    )


@router.post("/panel/config/profile", include_in_schema=False)
def panel_save_profile(
    profile_json: Annotated[str, Form()],
) -> RedirectResponse:
    cfg = get_settings()
    profile_path = cfg.master_profile_path
    if not (profile_path.exists() and os.access(profile_path, os.W_OK)):
        err_msg = quote_plus("Error: perfil_maestro.json está en modo solo lectura.")
        return RedirectResponse(url=f"/panel/config?flash={err_msg}", status_code=303)
    try:
        parsed = MasterProfile.model_validate(json.loads(profile_json))
        validate_master_profile(parsed)
        profile_path.write_text(
            json.dumps(parsed.model_dump(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        msg = "Perfil maestro validado y guardado correctamente."
    except (json.JSONDecodeError, GuardrailViolationError, ValueError) as exc:
        msg = f"Error al validar perfil: {exc}"
    return RedirectResponse(url=f"/panel/config?flash={quote_plus(msg)}", status_code=303)
