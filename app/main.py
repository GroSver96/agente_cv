from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.routes.jobs import router as jobs_router
from app.api.routes.panel import router as panel_router
from app.core.config import get_settings
from app.core.database import get_db
from app.core.logging import configure_logging
from app.services.scheduler import SchedulerManager

settings = get_settings()
configure_logging(settings.log_level)
scheduler_manager = SchedulerManager(settings)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Iniciar y detener el scheduler autónomo junto al ciclo de vida FastAPI."""
    await scheduler_manager.start()
    try:
        yield
    finally:
        await scheduler_manager.stop()


app = FastAPI(
    title="Agente Automatizado de Postulaciones Laborales",
    version="0.3.0",
    description=(
        "Ingesta, deduplicación PostgreSQL, evaluación honesta con Gemini, "
        "CV PDF ATS de 1 página y Telegram HITL."
    ),
    lifespan=lifespan,
)
app.include_router(jobs_router)
app.include_router(panel_router)


@app.get("/health", tags=["system"])
def healthcheck(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    """Verify service and PostgreSQL readiness."""
    db.execute(text("SELECT 1"))
    return {"status": "ok", "environment": settings.app_env}
