from pathlib import Path

from app.domain.guardrails import load_master_profile
from app.domain.models import Job
from app.domain.schemas import EvaluationOutput, JobFocus
from app.services.evaluator import build_evaluation_prompt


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
