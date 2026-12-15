from pathlib import Path

import pytest

from app.domain.guardrails import (
    GuardrailViolationError,
    enforce_evaluation_honesty,
    load_master_profile,
    validate_deliverable_text,
    validate_master_profile,
)
from app.domain.schemas import EvaluationOutput, JobFocus, MasterProfile


def _sample_profile() -> MasterProfile:
    return load_master_profile(Path("data/perfil_maestro.example.json"))


def test_real_profile_passes_guardrails_if_present() -> None:
    real_path = Path("data/perfil_maestro.json")
    if not real_path.exists():
        pytest.skip("Local private profile not present in CI")
    profile = load_master_profile(real_path)
    assert profile.candidate.full_name == "Grover Limbert Hernani Medina"
    assert "La Casa del Camba" in profile.honesty_rules.prohibited_entities


def test_prohibited_entity_in_profile_raises() -> None:
    profile = _sample_profile()
    profile.honesty_rules.prohibited_entities = ["La Casa del Camba"]
    profile.experience[0].company = "Restaurante La Casa del Camba"

    with pytest.raises(GuardrailViolationError, match="Prohibited entity"):
        validate_master_profile(profile)


def test_deliverable_text_blocks_prohibited_entity_and_excluded_stack() -> None:
    profile = _sample_profile()
    profile.honesty_rules.prohibited_entities = ["La Casa del Camba"]

    with pytest.raises(GuardrailViolationError, match="prohibited entity"):
        validate_deliverable_text("Experiencia previa en la casa del camba en sistemas.", profile)

    with pytest.raises(GuardrailViolationError, match="excluded production stack"):
        validate_deliverable_text(
            "Amplia experiencia en producción con Spring Boot y Java.", profile
        )


def test_honesty_guardrail_penalizes_excluded_stack_and_high_seniority() -> None:
    profile = _sample_profile()
    optimistic_llm = EvaluationOutput(
        viability_score=88,
        recommended_focus=JobFocus.FULLSTACK,
        matched_skills=["Python", "Java", "Spring Boot", "Docker"],
        missing_gaps=[],
        verdict_summary="Buen encaje general.",
        interview_study_guide=["Repasar APIs REST"],
    )

    corrected = enforce_evaluation_honesty(
        evaluation=optimistic_llm,
        job_description=(
            "Buscamos Desarrollador Senior Java con Spring Boot y 7 años de experiencia."
        ),
        profile=profile,
        viability_threshold=70,
    )

    assert corrected.viability_score <= 55
    assert "Java" not in corrected.matched_skills
    assert "Spring Boot" not in corrected.matched_skills
    assert any("Java" in gap for gap in corrected.missing_gaps)
    assert any(
        "seniority" in gap.lower() or "7 años" in gap.lower()
        for gap in corrected.missing_gaps
    )
