from typing import Annotated

from fastapi import Depends, FastAPI
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.routes.jobs import router as jobs_router
from app.core.config import get_settings
from app.core.database import get_db
from app.core.logging import configure_logging

settings = get_settings()
configure_logging(settings.log_level)

app = FastAPI(
    title="Agente Automatizado de Postulaciones Laborales",
    version="0.1.0",
    description="MVP Fase 1: Ingesta, deduplicación PostgreSQL y evaluación honesta con Gemini.",
)
app.include_router(jobs_router)


@app.get("/health", tags=["system"])
def healthcheck(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    """Verify service and PostgreSQL readiness."""
    db.execute(text("SELECT 1"))
    return {"status": "ok", "environment": settings.app_env}
