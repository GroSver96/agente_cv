from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Computed,
    DateTime,
    ForeignKey,
    Integer,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class Job(Base):
    """Ingested job posting tracked for deduplication and pipeline state."""

    __tablename__ = "jobs"
    __table_args__ = (
        UniqueConstraint("source", "external_job_id", name="uq_jobs_source_external_id"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    external_job_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    canonical_url: Mapped[str] = mapped_column(Text, nullable=False)
    url_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    company: Mapped[str] = mapped_column(String(180), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    location: Mapped[str | None] = mapped_column(String(120), nullable=True)
    raw_description: Mapped[str] = mapped_column(Text, nullable=False)
    application_channel: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default="unknown", default="unknown"
    )
    application_target: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, server_default="ingested", default="ingested"
    )
    discovered_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )

    evaluation: Mapped["JobEvaluation | None"] = relationship(
        back_populates="job", uselist=False, cascade="all, delete-orphan"
    )
    deliverable: Mapped["JobDeliverable | None"] = relationship(
        back_populates="job", uselist=False, cascade="all, delete-orphan"
    )
    notifications: Mapped[list["NotificationLog"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )


class JobEvaluation(Base):
    """AI viability evaluation against the verified master profile."""

    __tablename__ = "job_evaluations"
    __table_args__ = (
        CheckConstraint("viability_score BETWEEN 0 AND 100", name="ck_viability_score_range"),
    )

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    job_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    viability_score: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    is_viable: Mapped[bool] = mapped_column(
        Computed("viability_score > 70", persisted=True), nullable=False
    )
    recommended_focus: Mapped[str] = mapped_column(String(32), nullable=False)
    matched_skills: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    missing_gaps: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    verdict_summary: Mapped[str] = mapped_column(Text, nullable=False)
    interview_study_guide: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    model_name: Mapped[str] = mapped_column(String(64), nullable=False)
    evaluated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    job: Mapped["Job"] = relationship(back_populates="evaluation")


class JobDeliverable(Base):
    """Generated 1-page PDF CV, cover letter, and Gmail HITL tracking."""

    __tablename__ = "job_deliverables"
    __table_args__ = (CheckConstraint("cv_page_count = 1", name="ck_cv_single_page"),)

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    job_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("jobs.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    cv_focus_used: Mapped[str] = mapped_column(String(32), nullable=False)
    cv_pdf_path: Mapped[str] = mapped_column(Text, nullable=False)
    cv_page_count: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    cover_letter: Mapped[str] = mapped_column(Text, nullable=False)
    gmail_draft_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    gmail_message_id: Mapped[str | None] = mapped_column(String(128), nullable=True)
    human_approved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    job: Mapped["Job"] = relationship(back_populates="deliverable")


class NotificationLog(Base):
    """Delivery audit log for Telegram notifications."""

    __tablename__ = "notification_logs"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    job_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False
    )
    channel: Mapped[str] = mapped_column(String(24), nullable=False)
    recipient: Mapped[str] = mapped_column(String(64), nullable=False)
    delivery_status: Mapped[str] = mapped_column(String(24), nullable=False)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

    job: Mapped["Job"] = relationship(back_populates="notifications")


class AppSetting(Base):
    """Runtime configuration editable from the web UI without restarting containers."""

    __tablename__ = "app_settings"

    id: Mapped[int] = mapped_column(SmallInteger, primary_key=True, default=1)
    viability_threshold: Mapped[int] = mapped_column(SmallInteger, nullable=False, default=70)
    scan_interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=360)
    poll_telegram_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=60)
    scheduler_paused: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    search_keywords: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    excluded_stacks: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    prohibited_entities: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), onupdate=func.now()
    )


class ScanRun(Base):
    """Execution history and error summary for scheduled and manual pipeline cycles."""

    __tablename__ = "scan_runs"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    trigger: Mapped[str] = mapped_column(String(24), nullable=False, default="scheduler")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="running")
    fetched: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    inserted: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    duplicates: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    evaluated: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    notified: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    errors: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    error_summary: Mapped[list[str]] = mapped_column(JSONB, nullable=False, default=list)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
