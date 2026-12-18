from pathlib import Path
from types import SimpleNamespace

from app.core.config import Settings
from app.domain.guardrails import load_master_profile
from app.domain.models import AppSetting
from app.services.diagnostics import check_integrations_health
from app.services.runtime_config import apply_runtime_rules


def test_apply_runtime_rules_overrides_honesty_lists() -> None:
    profile = load_master_profile(Path("data/perfil_maestro.example.json"))
    runtime = AppSetting(
        id=1,
        viability_threshold=65,
        scan_interval_minutes=120,
        poll_telegram_seconds=60,
        scheduler_paused=False,
        search_keywords=["python", "docker"],
        excluded_stacks=["Rust", "Go"],
        prohibited_entities=["Empresa Bloqueada"],
    )

    updated = apply_runtime_rules(profile, runtime)
    assert updated.honesty_rules.excluded_production_stacks == ["Rust", "Go"]
    assert updated.honesty_rules.prohibited_entities == ["Empresa Bloqueada"]


def test_diagnostics_reports_all_five_components(tmp_path: Path) -> None:
    class FakeDb:
        def execute(self, _q):
            return 1

    cfg = Settings(
        gemini_api_key="test-key",
        telegram_bot_token="123:abc",
        telegram_chat_id="999",
        gmail_token_path=tmp_path / "missing_token.json",
        generated_pdfs_dir=tmp_path,
    )
    items = check_integrations_health(FakeDb(), cfg, run_live_checks=False)
    names = [item["name"] for item in items]

    assert len(items) == 5
    assert "PostgreSQL 16" in names
    assert "Gemini API" in names
    assert "Gmail API (OAuth2)" in names
    assert "Telegram Bot HITL" in names
    assert "Generador PDF ATS" in names
    assert isinstance(SimpleNamespace(items=items).items, list)
