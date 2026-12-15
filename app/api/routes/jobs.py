from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.collectors.gmail_alerts import collect_linkedin_gmail_alerts
from app.collectors.portals import collect_all_portals
from app.core.database import get_db
from app.domain.models import Job
from app.domain.schemas import (
    CollectedJob,
    DeliverableRead,
    IngestAndEvaluateResponse,
    JobRead,
)
from app.services.deduplicator import ingest_job
from app.services.evaluator import evaluate_job
from app.services.pipeline import (
    approve_job_application,
    poll_telegram_approvals,
    process_viable_job,
)
from app.services.scheduler import run_full_cycle

router = APIRouter(prefix="/api/v1", tags=["jobs"])

DbSession = Annotated[Session, Depends(get_db)]


@router.get("/jobs", response_model=list[JobRead])
def list_jobs(
    db: DbSession,
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[Job]:
    """List ingested jobs along with their AI viability evaluation and deliverables."""
    stmt = (
        select(Job)
        .options(selectinload(Job.evaluation), selectinload(Job.deliverable))
        .order_by(Job.discovered_at.desc())
        .limit(limit)
    )
    if status:
        stmt = stmt.where(Job.status == status)
    return list(db.scalars(stmt).all())


@router.post("/jobs/evaluate-one", response_model=IngestAndEvaluateResponse)
def ingest_and_evaluate_one(
    payload: CollectedJob,
    db: DbSession,
    generate_deliverables: bool = Query(default=False),
    send_telegram: bool = Query(default=True),
) -> IngestAndEvaluateResponse:
    """Ingest, deduplicate, and evaluate a single job posting against perfil_maestro.json."""
    job, is_duplicate = ingest_job(db, payload)
    evaluated_now = False
    if job.evaluation is None:
        try:
            evaluate_job(db, job)
            evaluated_now = True
        except RuntimeError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=502, detail=f"Evaluation error: {exc}") from exc

    if generate_deliverables and job.evaluation and job.evaluation.is_viable:
        process_viable_job(db, job, send_telegram=send_telegram)

    db.refresh(job)
    return IngestAndEvaluateResponse(
        job=JobRead.model_validate(job),
        is_duplicate=is_duplicate,
        evaluated_now=evaluated_now,
    )


@router.post("/jobs/{job_id}/deliverables", response_model=DeliverableRead)
def create_job_deliverables(
    job_id: UUID,
    db: DbSession,
    send_telegram: bool = Query(default=True),
) -> DeliverableRead:
    """Generate 1-page ATS PDF CV, cover letter, Gmail draft (if email), and Telegram alert."""
    job = db.scalar(
        select(Job)
        .options(selectinload(Job.evaluation), selectinload(Job.deliverable))
        .where(Job.id == job_id)
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Vacante no encontrada.")
    try:
        deliverable = process_viable_job(db, job, send_telegram=send_telegram)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc

    return DeliverableRead.model_validate(deliverable)


@router.post("/jobs/{job_id}/approve", response_model=JobRead)
def approve_job(
    job_id: UUID,
    db: DbSession,
) -> JobRead:
    """Human-in-the-Loop endpoint to send Gmail draft or confirm manual application."""
    job = db.scalar(
        select(Job)
        .options(selectinload(Job.evaluation), selectinload(Job.deliverable))
        .where(Job.id == job_id)
    )
    if job is None:
        raise HTTPException(status_code=404, detail="Vacante no encontrada.")
    try:
        updated = approve_job_application(db, job)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    return JobRead.model_validate(updated)


@router.post("/collect/portals")
def run_portal_collection(
    db: DbSession,
    evaluate_new: bool = Query(default=False),
    generate_deliverables: bool = Query(default=False),
    limit_per_portal: int = Query(default=5, ge=1, le=20),
) -> dict[str, int]:
    """Collect offers from Bolivian job boards, deduplicate, and optionally evaluate."""
    collected = collect_all_portals(limit_per_portal=limit_per_portal)
    inserted = 0
    duplicates = 0
    evaluated = 0
    notified = 0

    for item in collected:
        job, is_duplicate = ingest_job(db, item)
        if is_duplicate:
            duplicates += 1
            continue
        inserted += 1
        if evaluate_new and job.evaluation is None:
            ev = evaluate_job(db, job)
            evaluated += 1
            if generate_deliverables and ev.is_viable:
                process_viable_job(db, job, send_telegram=True)
                notified += 1

    return {
        "fetched": len(collected),
        "inserted": inserted,
        "duplicates": duplicates,
        "evaluated": evaluated,
        "notified": notified,
    }


@router.post("/collect/gmail")
def run_gmail_collection(
    db: DbSession,
    evaluate_new: bool = Query(default=False),
    generate_deliverables: bool = Query(default=False),
    max_results: int = Query(default=10, ge=1, le=30),
) -> dict[str, int]:
    """Read LinkedIn job alert emails from Gmail API, deduplicate, and optionally evaluate."""
    try:
        collected = collect_linkedin_gmail_alerts(max_results=max_results)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    inserted = 0
    duplicates = 0
    evaluated = 0
    notified = 0

    for item in collected:
        job, is_duplicate = ingest_job(db, item)
        if is_duplicate:
            duplicates += 1
            continue
        inserted += 1
        if evaluate_new and job.evaluation is None:
            ev = evaluate_job(db, job)
            evaluated += 1
            if generate_deliverables and ev.is_viable:
                process_viable_job(db, job, send_telegram=True)
                notified += 1

    return {
        "fetched": len(collected),
        "inserted": inserted,
        "duplicates": duplicates,
        "evaluated": evaluated,
        "notified": notified,
    }


@router.post("/telegram/poll-approvals")
def poll_telegram(db: DbSession) -> dict[str, int]:
    """Poll Telegram inline button callbacks to approve or discard applications."""
    try:
        return poll_telegram_approvals(db)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


@router.post("/pipeline/run-cycle")
def trigger_full_cycle(
    db: DbSession,
    limit_per_portal: int = Query(default=8, ge=1, le=20),
    max_gmail_results: int = Query(default=15, ge=1, le=30),
) -> dict[str, int]:
    """Ejecutar manualmente un ciclo completo de recolección, evaluación y entrega."""
    return run_full_cycle(
        db,
        limit_per_portal=limit_per_portal,
        max_gmail_results=max_gmail_results,
    )
