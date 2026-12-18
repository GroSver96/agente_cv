import logging

from sqlalchemy.orm import Session

from app.collectors.portals import DEFAULT_KEYWORDS
from app.core.config import Settings, get_settings
from app.domain.guardrails import load_master_profile
from app.domain.models import AppSetting
from app.domain.schemas import MasterProfile

logger = logging.getLogger(__name__)


def get_or_create_app_settings(
    db: Session,
    base_cfg: Settings | None = None,
) -> AppSetting:
    """Load runtime UI settings from PostgreSQL or seed defaults on first access."""
    cfg = base_cfg or get_settings()
    row = db.get(AppSetting, 1)
    if row is not None:
        return row

    excluded_stacks: list[str] = []
    prohibited_entities: list[str] = []
    try:
        profile = load_master_profile(cfg.master_profile_path)
        excluded_stacks = list(profile.honesty_rules.excluded_production_stacks)
        prohibited_entities = list(profile.honesty_rules.prohibited_entities)
    except Exception:
        logger.debug("No se pudo precargar perfil maestro al inicializar app_settings.")

    row = AppSetting(
        id=1,
        viability_threshold=cfg.viability_threshold,
        scan_interval_minutes=cfg.scheduler_scan_interval_minutes,
        poll_telegram_seconds=cfg.scheduler_poll_telegram_seconds,
        scheduler_paused=False,
        search_keywords=list(DEFAULT_KEYWORDS),
        excluded_stacks=excluded_stacks,
        prohibited_entities=prohibited_entities,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def apply_runtime_rules(profile: MasterProfile, runtime: AppSetting) -> MasterProfile:
    """Overlay UI-configured honesty rules onto the loaded master profile."""
    updated = profile.model_copy(deep=True)
    updated.honesty_rules.excluded_production_stacks = list(runtime.excluded_stacks)
    updated.honesty_rules.prohibited_entities = list(runtime.prohibited_entities)
    return updated
