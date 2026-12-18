import asyncio
import contextlib
import logging
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.collectors.gmail_alerts import collect_linkedin_gmail_alerts
from app.collectors.portals import collect_all_portals
from app.core.config import Settings, get_settings
from app.core.database import SessionLocal
from app.domain.models import Job, ScanRun
from app.services.deduplicator import ingest_job
from app.services.evaluator import evaluate_job
from app.services.gmail_auth import is_gmail_configured
from app.services.pipeline import poll_telegram_approvals, process_viable_job
from app.services.runtime_config import get_or_create_app_settings

logger = logging.getLogger(__name__)


def _evaluate_and_notify(
    db: Session,
    job: Job,
    cfg: Settings,
    threshold: int,
    metrics: dict[str, int],
) -> None:
    """Evaluate a pending job and generate/deliver deliverables if viable."""
    if job.evaluation is None:
        ev = evaluate_job(db, job, settings=cfg)
        metrics["evaluated"] += 1
    else:
        ev = job.evaluation

    if ev.viability_score > threshold and job.deliverable is None:
        process_viable_job(db, job, send_telegram=True, settings=cfg)
        metrics["notified"] += 1


def run_full_cycle(
    db: Session,
    settings: Settings | None = None,
    limit_per_portal: int = 8,
    max_gmail_results: int = 15,
    trigger: str = "manual",
) -> dict[str, int]:
    """Ejecutar recolección, deduplicación, evaluación y registrar auditoría en scan_runs."""
    cfg = settings or get_settings()
    runtime = get_or_create_app_settings(db, cfg)
    keywords = list(runtime.search_keywords) or None

    scan_run = ScanRun(trigger=trigger, status="running")
    db.add(scan_run)
    db.commit()
    db.refresh(scan_run)

    collected = []
    error_messages: list[str] = []

    if is_gmail_configured(cfg):
        try:
            collected.extend(
                collect_linkedin_gmail_alerts(settings=cfg, max_results=max_gmail_results)
            )
        except Exception as exc:
            error_messages.append(f"[Gmail] {exc}")
            logger.exception("Error al recolectar alertas de LinkedIn desde Gmail.")

    try:
        collected.extend(
            collect_all_portals(keywords=keywords, limit_per_portal=limit_per_portal)
        )
    except Exception as exc:
        error_messages.append(f"[Portales] {exc}")
        logger.exception("Error al recolectar ofertas de portales locales.")

    metrics = {
        "fetched": len(collected),
        "inserted": 0,
        "duplicates": 0,
        "evaluated": 0,
        "notified": 0,
        "errors": len(error_messages),
    }
    processed_ids: set[object] = set()

    for item in collected:
        try:
            job, is_duplicate = ingest_job(db, item)
            if is_duplicate:
                metrics["duplicates"] += 1
                if job.evaluation is None and job.id not in processed_ids:
                    processed_ids.add(job.id)
                    _evaluate_and_notify(db, job, cfg, runtime.viability_threshold, metrics)
                continue

            metrics["inserted"] += 1
            processed_ids.add(job.id)
            _evaluate_and_notify(db, job, cfg, runtime.viability_threshold, metrics)
        except Exception as exc:
            db.rollback()
            metrics["errors"] += 1
            error_messages.append(f"[{item.title[:40]}] {exc}")
            logger.exception("Error procesando vacante '%s' (%s).", item.title, item.company)

    # Recuperar vacantes que quedaron en 'ingested' por errores transitorios (ej. 503 de Gemini)
    pending_jobs = list(
        db.scalars(
            select(Job)
            .options(selectinload(Job.evaluation), selectinload(Job.deliverable))
            .where(Job.status == "ingested")
            .order_by(Job.discovered_at.asc())
            .limit(20)
        ).all()
    )
    for pending in pending_jobs:
        if pending.id in processed_ids:
            continue
        try:
            processed_ids.add(pending.id)
            _evaluate_and_notify(db, pending, cfg, runtime.viability_threshold, metrics)
        except Exception as exc:
            db.rollback()
            metrics["errors"] += 1
            error_messages.append(f"[Reintento {pending.title[:35]}] {exc}")
            logger.exception("Error reintentando vacante pendiente '%s'.", pending.title)

    scan_run.fetched = metrics["fetched"]
    scan_run.inserted = metrics["inserted"]
    scan_run.duplicates = metrics["duplicates"]
    scan_run.evaluated = metrics["evaluated"]
    scan_run.notified = metrics["notified"]
    scan_run.errors = metrics["errors"]
    scan_run.error_summary = error_messages[:20]
    scan_run.status = "success" if metrics["errors"] == 0 else "partial"
    scan_run.finished_at = datetime.now(UTC)
    db.commit()

    logger.info("Ciclo autónomo completado: %s", metrics)
    return metrics


class SchedulerManager:
    """Planificador asyncio liviano para escaneo periódico y sondeo Telegram HITL."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._stop_event = asyncio.Event()
        self._tasks: list[asyncio.Task[None]] = []

    async def start(self) -> None:
        if not self.settings.scheduler_enabled:
            logger.info("Scheduler autónomo deshabilitado (SCHEDULER_ENABLED=false).")
            return

        logger.info(
            "Iniciando scheduler autónomo: escaneo base cada %d min | Telegram HITL cada %d s.",
            self.settings.scheduler_scan_interval_minutes,
            self.settings.scheduler_poll_telegram_seconds,
        )
        self._tasks = [
            asyncio.create_task(self._scan_loop(), name="scheduler-scan"),
            asyncio.create_task(self._telegram_loop(), name="scheduler-telegram"),
        ]

    async def stop(self) -> None:
        self._stop_event.set()
        for task in self._tasks:
            task.cancel()
        for task in self._tasks:
            with contextlib.suppress(asyncio.CancelledError):
                await task
        self._tasks.clear()

    async def _scan_loop(self) -> None:
        while not self._stop_event.is_set():
            interval_minutes = await asyncio.to_thread(self._run_scan_once)
            timeout_sec = max(5, interval_minutes) * 60
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stop_event.wait(), timeout=timeout_sec)

    async def _telegram_loop(self) -> None:
        interval = self.settings.scheduler_poll_telegram_seconds
        while not self._stop_event.is_set():
            await asyncio.to_thread(self._poll_telegram_once)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stop_event.wait(), timeout=interval)

    def _run_scan_once(self) -> int:
        with SessionLocal() as db:
            runtime = get_or_create_app_settings(db, self.settings)
            interval = runtime.scan_interval_minutes
            if runtime.scheduler_paused:
                logger.info("Scheduler en pausa desde la configuración web; se omite escaneo.")
                return interval
            run_full_cycle(db, settings=self.settings, trigger="scheduler")
            return interval

    def _poll_telegram_once(self) -> None:
        if not self.settings.telegram_bot_token:
            return
        with SessionLocal() as db:
            try:
                poll_telegram_approvals(db, settings=self.settings)
            except Exception:
                logger.exception("Error consultando aprobaciones pendientes en Telegram.")
