from types import SimpleNamespace
from unittest.mock import MagicMock

from app.core.config import Settings
from app.domain.schemas import CollectedJob, JobSource
from app.services import scheduler as scheduler_mod


def test_run_full_cycle_counts_metrics_and_handles_errors(monkeypatch) -> None:
    sample_jobs = [
        CollectedJob(
            source=JobSource.TRABAJOPOLIS,
            url="https://www.trabajopolis.bo/oferta/1",
            company="Empresa A",
            title="Dev Python",
            raw_description="Python y Docker",
        ),
        CollectedJob(
            source=JobSource.TRABAJITO,
            url="https://www.trabajito.com.bo/empleo/2",
            company="Empresa B",
            title="Dev Java",
            raw_description="Java Spring",
        ),
    ]

    monkeypatch.setattr(scheduler_mod, "is_gmail_configured", lambda _cfg: False)
    monkeypatch.setattr(
        scheduler_mod,
        "get_or_create_app_settings",
        lambda _db, _cfg=None: SimpleNamespace(
            viability_threshold=70,
            search_keywords=["python"],
            scan_interval_minutes=360,
            scheduler_paused=False,
        ),
    )
    monkeypatch.setattr(
        scheduler_mod,
        "collect_all_portals",
        lambda keywords=None, limit_per_portal=8: sample_jobs,
    )

    call_count = {"n": 0}

    def fake_ingest(_db, item):
        call_count["n"] += 1
        job = SimpleNamespace(
            id=f"id-{call_count['n']}",
            title=item.title,
            evaluation=None,
            deliverable=None,
        )
        return job, False

    def fake_evaluate(_db, job, settings=None):
        if "Java" in job.title:
            raise RuntimeError("Fallo simulado en evaluación")
        return SimpleNamespace(is_viable=True, viability_score=85)

    processed = []
    monkeypatch.setattr(scheduler_mod, "ingest_job", fake_ingest)
    monkeypatch.setattr(scheduler_mod, "evaluate_job", fake_evaluate)
    monkeypatch.setattr(
        scheduler_mod,
        "process_viable_job",
        lambda _db, job, send_telegram, settings=None: processed.append(job.id),
    )

    db = MagicMock()
    db.scalars.return_value.all.return_value = []
    metrics = scheduler_mod.run_full_cycle(db, settings=Settings(gemini_api_key="test"))

    assert metrics["fetched"] == 2
    assert metrics["inserted"] == 2
    assert metrics["duplicates"] == 0
    assert metrics["evaluated"] == 1
    assert metrics["notified"] == 1
    assert metrics["errors"] == 1
    assert processed == ["id-1"]
    db.rollback.assert_called_once()
