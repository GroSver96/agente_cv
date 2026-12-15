from pathlib import Path
from types import SimpleNamespace

from google.genai import errors as genai_errors

from app.domain.guardrails import load_master_profile
from app.domain.models import Job
from app.domain.schemas import EvaluationOutput, JobFocus
from app.services import evaluator as evaluator_mod
from app.services.evaluator import build_evaluation_prompt, call_gemini_evaluator


def test_evaluation_output_schema_and_prompt() -> None:
    profile = load_master_profile(Path("data/perfil_maestro.example.json"))
    job = Job(
        source="trabajopolis",
        canonical_url="https://www.trabajopolis.bo/oferta/1",
        url_hash="0" * 64,
        company="Fintech Bolivia",
        title="Desarrollador Backend Python / PHP",
        location="La Paz",
        raw_description="Se requiere Python, APIs REST, PostgreSQL o MySQL y Docker.",
    )
    prompt = build_evaluation_prompt(job, profile)

    assert "Fintech Bolivia" in prompt
    assert "Oracle PL/SQL" in prompt

    parsed = EvaluationOutput(
        viability_score=85,
        recommended_focus=JobFocus.DATOS_BANCA,
        matched_skills=["Python", "APIs REST", "Docker"],
        missing_gaps=["PostgreSQL avanzado"],
        verdict_summary="Fuerte coincidencia con experiencia en sistemas financieros y Python.",
        interview_study_guide=["SQL optimización en PostgreSQL", "Diseño de APIs REST en FastAPI"],
    )
    assert parsed.viability_score == 85
    assert parsed.recommended_focus == JobFocus.DATOS_BANCA


def test_gemini_fallback_on_503(monkeypatch) -> None:
    sample_json = EvaluationOutput(
        viability_score=80,
        recommended_focus=JobFocus.FULLSTACK,
        matched_skills=["Python"],
        missing_gaps=[],
        verdict_summary="Perfil compatible con los requisitos principales.",
        interview_study_guide=["Repasar FastAPI"],
    ).model_dump_json()

    called_models: list[str] = []

    class FakeModels:
        def generate_content(self, model: str, contents: str, config: object) -> object:
            called_models.append(model)
            if len(called_models) == 1:
                raise genai_errors.ServerError(503, {"error": {"message": "High demand"}}, None)
            return SimpleNamespace(text=sample_json)

    class FakeClient:
        def __init__(self, api_key: str) -> None:
            self.models = FakeModels()

    monkeypatch.setattr(evaluator_mod.genai, "Client", FakeClient)
    monkeypatch.setattr(evaluator_mod.time, "sleep", lambda _s: None)

    result, used_model = call_gemini_evaluator(
        prompt="Evalúa oferta",
        api_key="fake-key",
        model_name="gemini-3.5-flash-lite",
    )
    assert result.viability_score == 80
    assert called_models == ["gemini-3.5-flash-lite", "gemini-3.5-flash"]
    assert used_model == "gemini-3.5-flash"
