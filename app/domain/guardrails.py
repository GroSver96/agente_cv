import json
import re
import unicodedata
from pathlib import Path

from app.domain.schemas import EvaluationOutput, MasterProfile


class GuardrailViolationError(ValueError):
    """Raised when generated content violates candidate honesty or privacy rules."""


_HIGH_SENIORITY_PATTERNS = [
    re.compile(r"\b([5-9]|1\d)\s*\+?\s*anos?\b", re.IGNORECASE),
    re.compile(r"\b(jefatura|jefe\s+de|gerente|director|tech\s+lead|architect)\b", re.IGNORECASE),
]


def _normalize_text(value: str) -> str:
    """Lowercase and strip diacritics for reliable substring checks."""
    decomposed = unicodedata.normalize("NFKD", value)
    ascii_only = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", ascii_only).strip().lower()


def load_master_profile(profile_path: Path) -> MasterProfile:
    """Load and validate the master candidate profile JSON."""
    if not profile_path.exists():
        raise FileNotFoundError(
            f"Master profile not found at '{profile_path}'. "
            "Create it locally from data/perfil_maestro.example.json."
        )
    raw = json.loads(profile_path.read_text(encoding="utf-8"))
    profile = MasterProfile.model_validate(raw)
    validate_master_profile(profile)
    return profile


def validate_master_profile(profile: MasterProfile) -> None:
    """Ensure the master profile itself never contains prohibited entities."""
    prohibited = [_normalize_text(item) for item in profile.honesty_rules.prohibited_entities]
    if not prohibited:
        return

    for exp in profile.experience:
        company_norm = _normalize_text(exp.company)
        for forbidden in prohibited:
            if forbidden and forbidden in company_norm:
                raise GuardrailViolationError(
                    f"Prohibited entity '{exp.company}' found inside master profile."
                )


def validate_deliverable_text(text: str, profile: MasterProfile) -> None:
    """Block prohibited entities or unverified production stacks in CVs/letters."""
    normalized = _normalize_text(text)

    for entity in profile.honesty_rules.prohibited_entities:
        if _normalize_text(entity) in normalized:
            raise GuardrailViolationError(
                f"Deliverable text references prohibited entity '{entity}'."
            )

    for stack in profile.honesty_rules.excluded_production_stacks:
        pattern = re.compile(rf"(?<!\w){re.escape(_normalize_text(stack))}(?!\w)")
        if pattern.search(normalized):
            raise GuardrailViolationError(
                f"Deliverable text claims excluded production stack '{stack}'."
            )


def enforce_evaluation_honesty(
    evaluation: EvaluationOutput,
    job_description: str,
    profile: MasterProfile,
    viability_threshold: int = 70,
) -> EvaluationOutput:
    """Apply deterministic post-LLM checks so excluded stacks/seniority penalize viability."""
    excluded_norm = {
        _normalize_text(stack): stack for stack in profile.honesty_rules.excluded_production_stacks
    }
    desc_norm = _normalize_text(job_description)

    cleaned_matched: list[str] = []
    for skill in evaluation.matched_skills:
        skill_norm = _normalize_text(skill)
        if any(ex in skill_norm for ex in excluded_norm):
            continue
        cleaned_matched.append(skill)

    gaps = list(evaluation.missing_gaps)
    gaps_norm = _normalize_text(" ".join(gaps))
    penalty = 0

    for ex_norm, ex_original in excluded_norm.items():
        pattern = re.compile(rf"(?<!\w){re.escape(ex_norm)}(?!\w)")
        if pattern.search(desc_norm):
            penalty += 25
            if ex_norm not in gaps_norm:
                gaps.append(
                    f"Requiere {ex_original} en producción (fuera del stack verificado del perfil)."
                )
                gaps_norm = _normalize_text(" ".join(gaps))

    for seniority_re in _HIGH_SENIORITY_PATTERNS:
        match = seniority_re.search(desc_norm)
        if match:
            penalty += 25
            matched_phrase = match.group(0)
            if "seniority" not in gaps_norm and _normalize_text(matched_phrase) not in gaps_norm:
                gaps.append(
                    f"Requiere seniority o experiencia superior ({matched_phrase})."
                )
            break

    adjusted_score = evaluation.viability_score
    if penalty > 0:
        cap = max(0, viability_threshold - 15)
        adjusted_score = min(adjusted_score, max(0, 100 - penalty), cap)

    return EvaluationOutput(
        viability_score=adjusted_score,
        recommended_focus=evaluation.recommended_focus,
        matched_skills=cleaned_matched,
        missing_gaps=gaps,
        verdict_summary=evaluation.verdict_summary,
        interview_study_guide=evaluation.interview_study_guide,
    )
