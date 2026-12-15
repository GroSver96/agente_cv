from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.collectors.portals import collect_all_portals
from app.core.database import get_db
from app.domain.models import Job
from app.domain.schemas import CollectedJob, IngestAndEvaluateResponse, JobRead
from app.services.deduplicator import ingest_job
from app.services.evaluator import evaluate_job

router = APIRouter(prefix="/api/v1", tags=["jobs"])

DbSession = Annotated[Session, Depends(get_db)]


@router.get("/jobs", response_model=list[JobRead])
def list_jobs(
    db: DbSession,
    status: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[Job]:
    """List ingested jobs along with their AI viability evaluation."""
    stmt = (
        select(Job)
        .options(selectinload(Job.evaluation))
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

    db.refresh(job)
    return IngestAndEvaluateResponse(
        job=JobRead.model_validate(job),
        is_duplicate=is_duplicate,
        evaluated_now=evaluated_now,
    )


@router.post("/collect/portals")
def run_portal_collection(
    db: DbSession,
    evaluate_new: bool = Query(default=False),
    limit_per_portal: int = Query(default=5, ge=1, le=20),
) -> dict[str, int]:
    """Collect offers from Bolivian job boards, deduplicate, and optionally evaluate."""
    collected = collect_all_portals(limit_per_portal=limit_per_portal)
    inserted = 0
    duplicates = 0
    evaluated = 0

    for item in collected:
        job, is_duplicate = ingest_job(db, item)
        if is_duplicate:
            duplicates += 1
            continue
        inserted += 1
        if evaluate_new and job.evaluation is None:
            evaluate_job(db, job)
            evaluated += 1

    return {
        "fetched": len(collected),
        "inserted": inserted,
        "duplicates": duplicates,
        "evaluated": evaluated,
    }
