from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class JobSource(StrEnum):
    GMAIL_LINKEDIN = "gmail_linkedin"
    TRABAJOPOLIS = "trabajopolis"
    TRABAJITO = "trabajito"
    TRABAJANDO_BO = "trabajando_bo"
    MANUAL = "manual"


class ApplicationChannel(StrEnum):
    DIRECT_EMAIL = "direct_email"
    EVALUAR = "evaluar"
    YONDUR = "yondur"
    GOOGLE_FORMS = "google_forms"
    QR = "qr"
    PORTAL_INTERNAL = "portal_internal"
    UNKNOWN = "unknown"


class JobFocus(StrEnum):
    FULLSTACK = "fullstack"
    DATOS_BANCA = "datos_banca"
    SEGURIDAD_OWASP = "seguridad_owasp"
    SOPORTE_INFRA = "soporte_infra"


class CandidateInfo(BaseModel):
    full_name: str
    location: str
    phone: str
    email: str
    github: str
    linkedin: str
    portfolio: str


class EducationItem(BaseModel):
    degree: str
    institution: str
    status: str


class ExperienceItem(BaseModel):
    company: str
    role: str
    period: str
    stack: list[str]
    highlights: list[str]


class CertificationItem(BaseModel):
    name: str
    issuer: str


class HonestyRules(BaseModel):
    prohibited_entities: list[str] = Field(default_factory=list)
    excluded_production_stacks: list[str] = Field(default_factory=list)
    penalize_missing_stack_or_high_seniority: bool = True
    never_invent_experience: bool = True
    notes: str = ""


class MasterProfile(BaseModel):
    candidate: CandidateInfo
    education: list[EducationItem]
    experience: list[ExperienceItem]
    certifications: list[CertificationItem]
    honesty_rules: HonestyRules


class CollectedJob(BaseModel):
    """Normalized job offer collected from any portal or manual submission."""

    source: JobSource
    external_job_id: str | None = None
    url: str
    company: str
    title: str
    location: str | None = None
    raw_description: str
    application_channel: ApplicationChannel | None = None
    application_target: str | None = None


class EvaluationOutput(BaseModel):
    """Structured JSON schema returned by Gemini for job viability assessment."""

    viability_score: int = Field(ge=0, le=100)
    recommended_focus: JobFocus
    matched_skills: list[str] = Field(default_factory=list)
    missing_gaps: list[str] = Field(default_factory=list)
    verdict_summary: str = Field(min_length=10)
    interview_study_guide: list[str] = Field(default_factory=list)


class EvaluationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    viability_score: int
    is_viable: bool
    recommended_focus: str
    matched_skills: list[str]
    missing_gaps: list[str]
    verdict_summary: str
    interview_study_guide: list[str]
    model_name: str
    evaluated_at: datetime


class DeliverableRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    cv_focus_used: str
    cv_pdf_path: str
    cv_page_count: int
    cover_letter: str
    gmail_draft_id: str | None
    gmail_message_id: str | None
    human_approved_at: datetime | None
    created_at: datetime


class JobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    source: str
    external_job_id: str | None
    canonical_url: str
    company: str
    title: str
    location: str | None
    application_channel: str
    application_target: str | None
    status: str
    discovered_at: datetime
    evaluation: EvaluationRead | None = None
    deliverable: DeliverableRead | None = None


class IngestAndEvaluateResponse(BaseModel):
    job: JobRead
    is_duplicate: bool
    evaluated_now: bool
