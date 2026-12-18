import json
import logging
import time

from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.domain.guardrails import enforce_evaluation_honesty, load_master_profile
from app.domain.models import Job, JobEvaluation
from app.domain.schemas import EvaluationOutput, MasterProfile
from app.services.runtime_config import apply_runtime_rules, get_or_create_app_settings

logger = logging.getLogger(__name__)


def build_evaluation_prompt(job: Job, profile: MasterProfile) -> str:
    """Build a strict honesty-focused evaluation prompt for Gemini."""
    profile_json = json.dumps(profile.model_dump(), ensure_ascii=False, indent=2)
    return (
        "Eres un evaluador técnico senior y honesto de talento TI.\n"
        "Contrasta la siguiente vacante laboral ESTRICTAMENTE contra el perfil verificado "
        "del candidato en JSON.\n\n"
        "REGLAS OBLIGATORIAS:\n"
        "1. NUNCA inventes experiencia ni asumas tecnologías que no figuran en el perfil.\n"
        "2. Si la oferta exige tecnologías fuera de producción del candidato "
        f"({', '.join(profile.honesty_rules.excluded_production_stacks)}) o seniority alto "
        "(ej. 5-7+ años, jefatura, arquitectura), PENALIZA fuertemente el `viability_score` "
        "(por debajo de 65) y reporta la brecha en `missing_gaps`.\n"
        "3. `recommended_focus` debe ser exactamente uno de: "
        "'fullstack', 'datos_banca', 'seguridad_owasp', 'soporte_infra'.\n"
        "4. `interview_study_guide` debe listar 3 a 5 temas concretos a repasar.\n\n"
        f"PERFIL VERIFICADO:\n{profile_json}\n\n"
        f"VACANTE:\nEmpresa: {job.company}\nPuesto: {job.title}\n"
        f"Ubicación: {job.location or 'No especificada'}\n"
        f"Descripción:\n{job.raw_description}\n"
    )


_FALLBACK_MODELS = (
    "gemini-3.5-flash",
    "gemini-flash-lite-latest",
)


def call_gemini_evaluator(
    prompt: str,
    api_key: str,
    model_name: str,
) -> tuple[EvaluationOutput, str]:
    """Invoke Gemini API with fallback models on transient 503/429 spikes."""
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY is not configured in .env")

    client = genai.Client(api_key=api_key)
    candidates = list(dict.fromkeys([model_name, *_FALLBACK_MODELS]))
    last_exc: Exception | None = None

    for idx, candidate_model in enumerate(candidates):
        try:
            response = client.models.generate_content(
                model=candidate_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=EvaluationOutput,
                    temperature=0.1,
                ),
            )
            if not response.text:
                raise RuntimeError("Gemini returned an empty evaluation response.")
            return EvaluationOutput.model_validate_json(response.text), candidate_model
        except genai_errors.APIError as exc:
            last_exc = exc
            if exc.code in (429, 500, 503, 504) and idx + 1 < len(candidates):
                logger.warning(
                    "Gemini %s devolvió %s; probando modelo alternativo %s.",
                    candidate_model,
                    exc.code,
                    candidates[idx + 1],
                )
                time.sleep(1.5)
                continue
            raise

    raise last_exc or RuntimeError("No se pudo evaluar la vacante con Gemini.")


def evaluate_job(
    db: Session,
    job: Job,
    settings: Settings | None = None,
) -> JobEvaluation:
    """Evaluate a job against perfil_maestro.json, enforce guardrails, and persist result."""
    if job.evaluation is not None:
        return job.evaluation

    cfg = settings or get_settings()
    runtime = get_or_create_app_settings(db, cfg)
    profile = apply_runtime_rules(load_master_profile(cfg.master_profile_path), runtime)
    prompt = build_evaluation_prompt(job, profile)

    raw_eval, used_model = call_gemini_evaluator(
        prompt=prompt,
        api_key=cfg.gemini_api_key,
        model_name=cfg.gemini_model,
    )
    honest_eval = enforce_evaluation_honesty(
        evaluation=raw_eval,
        job_description=f"{job.title}\n{job.raw_description}",
        profile=profile,
        viability_threshold=runtime.viability_threshold,
    )

    evaluation = JobEvaluation(
        job_id=job.id,
        viability_score=honest_eval.viability_score,
        recommended_focus=honest_eval.recommended_focus.value,
        matched_skills=honest_eval.matched_skills,
        missing_gaps=honest_eval.missing_gaps,
        verdict_summary=honest_eval.verdict_summary,
        interview_study_guide=honest_eval.interview_study_guide,
        model_name=used_model,
    )
    db.add(evaluation)

    is_viable = honest_eval.viability_score > runtime.viability_threshold
    job.status = "viable" if is_viable else "discarded"
    db.commit()
    db.refresh(evaluation)
    db.refresh(job)

    logger.info(
        "Evaluated job %s (%s - %s): score=%s status=%s",
        job.id,
        job.company,
        job.title,
        honest_eval.viability_score,
        job.status,
    )
    return evaluation
