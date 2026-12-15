from uuid import uuid4

from app.domain.models import Job, JobDeliverable, JobEvaluation
from app.services.notifier import build_hitl_keyboard, format_telegram_job_message


def test_telegram_message_and_hitl_keyboard_format() -> None:
    job_id = uuid4()
    job = Job(
        id=job_id,
        source="trabajopolis",
        canonical_url="https://www.trabajopolis.bo/oferta/1",
        url_hash="2" * 64,
        company="Financiera <Andina> & Co",
        title="Desarrollador Python",
        raw_description="Python y Docker",
        application_channel="direct_email",
        application_target="rrhh@andina.bo",
    )
    evaluation = JobEvaluation(
        job_id=job_id,
        viability_score=88,
        recommended_focus="fullstack",
        matched_skills=["Python", "Docker"],
        missing_gaps=[],
        verdict_summary="Buen encaje.",
        interview_study_guide=["FastAPI", "Docker Compose"],
        model_name="gemini-3.5-flash-lite",
    )
    deliverable = JobDeliverable(
        job_id=job_id,
        cv_focus_used="fullstack",
        cv_pdf_path="storage/generated_pdfs/cv.pdf",
        cv_page_count=1,
        cover_letter="Carta",
        gmail_draft_id="r12345",
    )

    msg = format_telegram_job_message(job, evaluation, deliverable)
    assert "Financiera &lt;Andina&gt; &amp; Co" in msg
    assert "88%" in msg
    assert "Borrador creado en Gmail" in msg
    assert "FastAPI" in msg

    kb = build_hitl_keyboard(job_id, has_draft=True)
    buttons = kb["inline_keyboard"][0]
    assert len(buttons[0]["callback_data"].encode("utf-8")) <= 64
    assert len(buttons[1]["callback_data"].encode("utf-8")) <= 64
