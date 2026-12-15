from pathlib import Path
from uuid import uuid4

from app.domain.guardrails import load_master_profile
from app.domain.models import Job, JobEvaluation
from app.services.cv_generator import (
    generate_cover_letter,
    generate_cv_pdf,
    render_cv_html,
)


def _sample_job_and_eval(focus: str = "datos_banca") -> tuple[Job, JobEvaluation]:
    job = Job(
        id=uuid4(),
        source="trabajopolis",
        canonical_url="https://www.trabajopolis.bo/oferta/dev-finanzas",
        url_hash="1" * 64,
        company="Financiera Andina S.A.",
        title="Desarrollador Backend Python / PHP",
        location="La Paz, Bolivia",
        raw_description="Python, PHP CodeIgniter, MySQL, Docker y normativa ASFI.",
        application_channel="direct_email",
        application_target="talento@financieraandina.bo",
    )
    evaluation = JobEvaluation(
        job_id=job.id,
        viability_score=92,
        recommended_focus=focus,
        matched_skills=["Python", "PHP", "CodeIgniter", "MySQL", "Docker"],
        missing_gaps=[],
        verdict_summary="Excelente coincidencia técnica.",
        interview_study_guide=["Optimización SQL", "APIs REST"],
        model_name="gemini-3.5-flash-lite",
    )
    return job, evaluation


def test_ats_html_is_single_column_clean_and_honest() -> None:
    profile = load_master_profile(Path("data/perfil_maestro.example.json"))
    _, evaluation = _sample_job_and_eval("fullstack")

    html = render_cv_html(
        profile=profile,
        evaluation=evaluation,
        templates_dir=Path("templates/cv"),
    )

    assert "<table" not in html.lower()
    assert "<img" not in html.lower()
    assert "<svg" not in html.lower()
    assert "PERFIL PROFESIONAL" in html
    assert "HABILIDADES TÉCNICAS" in html
    assert "EXPERIENCIA LABORAL" in html
    assert "FORMACIÓN ACADÉMICA" in html
    assert "CERTIFICACIONES" in html
    assert "la casa del camba" not in html.lower()


def test_real_profile_certifications_are_clean_and_pdf_is_one_page(tmp_path: Path) -> None:
    real_path = Path("data/perfil_maestro.json")
    profile = load_master_profile(
        real_path if real_path.exists() else Path("data/perfil_maestro.example.json")
    )
    job, evaluation = _sample_job_and_eval("seguridad_owasp")

    pdf_path, page_count = generate_cv_pdf(
        profile=profile,
        job=job,
        evaluation=evaluation,
        output_dir=tmp_path,
        templates_dir=Path("templates/cv"),
    )

    assert page_count == 1
    assert pdf_path.exists()
    assert pdf_path.read_bytes().startswith(b"%PDF-")

    html = render_cv_html(profile, evaluation, Path("templates/cv"))
    if real_path.exists():
        assert "Hacker Ético — Cisco Networking Academy" in html
        assert "Introducción a la Ciberseguridad — Cisco Networking Academy" in html


def test_cover_letter_adapts_channel_and_respects_honesty() -> None:
    profile = load_master_profile(Path("data/perfil_maestro.example.json"))
    job, evaluation = _sample_job_and_eval("datos_banca")

    letter = generate_cover_letter(profile, job, evaluation)
    assert "Financiera Andina S.A." in letter
    assert "Adjunto mi currículum vitae" in letter
    assert "la casa del camba" not in letter.lower()
