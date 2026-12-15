import asyncio
import contextlib
import logging

from sqlalchemy.orm import Session

from app.collectors.gmail_alerts import collect_linkedin_gmail_alerts
from app.collectors.portals import collect_all_portals
from app.core.config import Settings, get_settings
from app.core.database import SessionLocal
from app.services.deduplicator import ingest_job
from app.services.evaluator import evaluate_job
from app.services.gmail_auth import is_gmail_configured
from app.services.pipeline import poll_telegram_approvals, process_viable_job

logger = logging.getLogger(__name__)


def run_full_cycle(
    db: Session,
    settings: Settings | None = None,
    limit_per_portal: int = 8,
    max_gmail_results: int = 15,
) -> dict[str, int]:
    """Ejecutar recolección completa (Gmail + portales), deduplicación, evaluación y entrega."""
    cfg = settings or get_settings()
    collected = []

    if is_gmail_configured(cfg):
        try:
            collected.extend(
                collect_linkedin_gmail_alerts(settings=cfg, max_results=max_gmail_results)
            )
        except Exception:
            logger.exception("Error al recolectar alertas de LinkedIn desde Gmail.")

    try:
        collected.extend(collect_all_portals(limit_per_portal=limit_per_portal))
    except Exception:
        logger.exception("Error al recolectar ofertas de portales locales.")

    inserted = 0
    duplicates = 0
    evaluated = 0
    notified = 0
    errors = 0

    for item in collected:
        try:
            job, is_duplicate = ingest_job(db, item)
            if is_duplicate:
                duplicates += 1
                continue
            inserted += 1

            if job.evaluation is None:
                ev = evaluate_job(db, job, settings=cfg)
                evaluated += 1
                if ev.is_viable:
                    process_viable_job(db, job, send_telegram=True, settings=cfg)
                    notified += 1
        except Exception:
            db.rollback()
            errors += 1
            logger.exception("Error procesando vacante '%s' (%s).", item.title, item.company)

    metrics = {
        "fetched": len(collected),
        "inserted": inserted,
        "duplicates": duplicates,
        "evaluated": evaluated,
        "notified": notified,
        "errors": errors,
    }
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
            "Iniciando scheduler autónomo: escaneo cada %d min | Telegram HITL cada %d s.",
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
        interval = self.settings.scheduler_scan_interval_minutes * 60
        while not self._stop_event.is_set():
            await asyncio.to_thread(self._run_scan_once)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stop_event.wait(), timeout=interval)

    async def _telegram_loop(self) -> None:
        interval = self.settings.scheduler_poll_telegram_seconds
        while not self._stop_event.is_set():
            await asyncio.to_thread(self._poll_telegram_once)
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._stop_event.wait(), timeout=interval)

    def _run_scan_once(self) -> None:
        with SessionLocal() as db:
            run_full_cycle(db, settings=self.settings)

    def _poll_telegram_once(self) -> None:
        if not self.settings.telegram_bot_token:
            return
        with SessionLocal() as db:
            try:
                poll_telegram_approvals(db, settings=self.settings)
            except Exception:
                logger.exception("Error consultando aprobaciones pendientes en Telegram.")
