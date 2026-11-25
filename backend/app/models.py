from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class Collaborator(Base):
    __tablename__ = "collaborators"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200))
    azure_name: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    daily_hours: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("8.00"))
    active: Mapped[bool] = mapped_column(Boolean, default=True)

    activities: Mapped[list["Activity"]] = relationship(back_populates="collaborator")
    absences: Mapped[list["CollaboratorAbsence"]] = relationship(
        back_populates="collaborator", cascade="all, delete-orphan"
    )
    azure_sources: Mapped[list["CollaboratorAzureSource"]] = relationship(
        back_populates="collaborator", cascade="all, delete-orphan"
    )


class CollaboratorAbsence(Base):
    __tablename__ = "collaborator_absences"

    id: Mapped[int] = mapped_column(primary_key=True)
    collaborator_id: Mapped[int] = mapped_column(
        ForeignKey("collaborators.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(30))
    start_date: Mapped[date] = mapped_column(Date, index=True)
    end_date: Mapped[date] = mapped_column(Date, index=True)
    note: Mapped[str | None] = mapped_column(String(500), nullable=True)
    excused_hours: Mapped[Decimal | None] = mapped_column(Numeric(6, 2), nullable=True)

    collaborator: Mapped[Collaborator] = relationship(back_populates="absences")


class CalendarException(Base):
    __tablename__ = "calendar_exceptions"
    __table_args__ = (UniqueConstraint("date", name="uq_calendar_exception_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[date] = mapped_column(Date, index=True)
    type: Mapped[str] = mapped_column(String(30))
    description: Mapped[str] = mapped_column(String(300))


class ImportBatch(Base):
    __tablename__ = "imports"

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(300))
    imported_at: Mapped[datetime] = mapped_column(DateTime)
    row_count: Mapped[int] = mapped_column(default=0)
    mapped_count: Mapped[int] = mapped_column(default=0)
    unmapped_count: Mapped[int] = mapped_column(default=0)
    warning_count: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String(30), default="success")
    reference_year: Mapped[int | None] = mapped_column(nullable=True)
    reference_month: Mapped[int | None] = mapped_column(nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="csv", index=True)
    warnings: Mapped[list] = mapped_column(JSONB, default=list)
    sync_metadata: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    activities: Mapped[list["Activity"]] = relationship(
        back_populates="import_batch", cascade="all, delete-orphan"
    )


class Activity(Base):
    __tablename__ = "activities"

    id: Mapped[int] = mapped_column(primary_key=True)
    import_id: Mapped[int] = mapped_column(ForeignKey("imports.id", ondelete="CASCADE"), index=True)
    task_id: Mapped[str] = mapped_column(String(50), index=True)
    title: Mapped[str] = mapped_column(Text)
    work_item_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    azure_assignee: Mapped[str] = mapped_column(String(300), index=True)
    collaborator_id: Mapped[int | None] = mapped_column(
        ForeignKey("collaborators.id", ondelete="SET NULL"), nullable=True, index=True
    )
    work_date: Mapped[date] = mapped_column(Date, index=True)
    estimated_hours: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    completed_hours: Mapped[Decimal | None] = mapped_column(Numeric(8, 2), nullable=True)
    state: Mapped[str | None] = mapped_column(String(80), nullable=True)
    project: Mapped[str | None] = mapped_column(String(200), nullable=True)
    activity_category: Mapped[str | None] = mapped_column(String(200), nullable=True)
    source: Mapped[str] = mapped_column(String(20), default="csv", index=True)
    azure_organization: Mapped[str | None] = mapped_column(String(200), nullable=True, index=True)
    azure_team_project: Mapped[str | None] = mapped_column(String(200), nullable=True)

    import_batch: Mapped[ImportBatch] = relationship(back_populates="activities")
    collaborator: Mapped[Collaborator | None] = relationship(back_populates="activities")


class AzureDevOpsConnection(Base):
    __tablename__ = "azure_devops_connections"
    __table_args__ = (UniqueConstraint("organization", name="uq_azure_devops_connection_org"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    base_url: Mapped[str] = mapped_column(String(500))
    organization: Mapped[str] = mapped_column(String(200), index=True)
    project: Mapped[str | None] = mapped_column(String(200), nullable=True)
    projects: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    sync_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    work_date_field: Mapped[str | None] = mapped_column(String(200), nullable=True)
    activity_field: Mapped[str | None] = mapped_column(String(200), nullable=True)
    completed_hours_field: Mapped[str | None] = mapped_column(String(200), nullable=True)
    ignored_assignees: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    ignored_project_scope_keys: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    last_test_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    import_collaborator_mode: Mapped[str] = mapped_column(
        String(32), default="all_project", server_default="all_project"
    )

    collaborator_sources: Mapped[list["CollaboratorAzureSource"]] = relationship(
        back_populates="connection", cascade="all, delete-orphan"
    )


class CollaboratorAzureSource(Base):
    __tablename__ = "collaborator_azure_sources"
    __table_args__ = (
        UniqueConstraint(
            "collaborator_id",
            "connection_id",
            "team_project",
            name="uq_collaborator_azure_source",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    collaborator_id: Mapped[int] = mapped_column(
        ForeignKey("collaborators.id", ondelete="CASCADE"), index=True
    )
    connection_id: Mapped[int] = mapped_column(
        ForeignKey("azure_devops_connections.id", ondelete="CASCADE"), index=True
    )
    team_project: Mapped[str] = mapped_column(String(200))
    azure_unique_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    azure_wiql_assignee: Mapped[str | None] = mapped_column(String(300), nullable=True)

    collaborator: Mapped[Collaborator] = relationship(back_populates="azure_sources")
    connection: Mapped[AzureDevOpsConnection] = relationship(back_populates="collaborator_sources")


class AzureDevOpsSettings(Base):
    __tablename__ = "azure_devops_settings"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    base_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    organization: Mapped[str | None] = mapped_column(String(200), nullable=True)
    project: Mapped[str | None] = mapped_column(String(200), nullable=True)
    projects: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    encrypted_pat: Mapped[str | None] = mapped_column(Text, nullable=True)
    pat_expires_at: Mapped[date | None] = mapped_column(Date, nullable=True)
    work_date_field: Mapped[str | None] = mapped_column(String(200), nullable=True)
    activity_field: Mapped[str | None] = mapped_column(String(200), nullable=True)
    completed_hours_field: Mapped[str | None] = mapped_column(String(200), nullable=True)
    ignored_assignees: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    ignored_project_scope_keys: Mapped[list[str] | None] = mapped_column(JSONB, nullable=True)
    last_test_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


AI_PROVIDER_GOOGLE_GEMINI = "google_gemini"


class InconsistenciesReportSettings(Base):
    __tablename__ = "inconsistencies_report_settings"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    copy_intro_requires_review: Mapped[str | None] = mapped_column(Text, nullable=True)
    copy_intro_ok: Mapped[str | None] = mapped_column(Text, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class AiSettings(Base):
    __tablename__ = "ai_settings"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    provider: Mapped[str] = mapped_column(String(50), default=AI_PROVIDER_GOOGLE_GEMINI)
    encrypted_api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    model_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    last_test_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_test_ok: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_test_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class SprintAiReport(Base):
    __tablename__ = "sprint_ai_reports"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    fingerprint: Mapped[str] = mapped_column(String(64), index=True)
    scope_key: Mapped[str] = mapped_column(String(400))
    scope_label: Mapped[str] = mapped_column(String(300))
    team_project: Mapped[str] = mapped_column(String(200))
    area_path: Mapped[str | None] = mapped_column(String(400), nullable=True)
    year: Mapped[int] = mapped_column(Integer)
    month: Mapped[int] = mapped_column(Integer)
    sprint_keys: Mapped[list] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), index=True)
    model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    stories_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tasks_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evidence: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    pack: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    result: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ExecutiveReport(Base):
    __tablename__ = "executive_reports"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    report_type: Mapped[str] = mapped_column(String(30), index=True)
    scope_key: Mapped[str | None] = mapped_column(String(400), nullable=True)
    scope_keys: Mapped[list] = mapped_column(JSONB)
    scope_label: Mapped[str] = mapped_column(String(500))
    team_project: Mapped[str] = mapped_column(String(200))
    area_path: Mapped[str | None] = mapped_column(String(400), nullable=True)
    year: Mapped[int] = mapped_column(Integer)
    month: Mapped[int] = mapped_column(Integer)
    sprint_keys: Mapped[list] = mapped_column(JSONB)
    notes: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    stories_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tasks_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    evidence: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    pack: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    result: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    generated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class TimeEntrySettings(Base):
    __tablename__ = "time_entry_settings"

    id: Mapped[int] = mapped_column(primary_key=True, default=1)
    azure_display_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    azure_unique_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    azure_identity_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    story_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    story_title: Mapped[str | None] = mapped_column(String(256), nullable=True)
    story_state: Mapped[str | None] = mapped_column(String(80), nullable=True)
    story_project: Mapped[str | None] = mapped_column(String(200), nullable=True)
    story_area_path: Mapped[str | None] = mapped_column(String(400), nullable=True)
    story_iteration_path: Mapped[str | None] = mapped_column(String(400), nullable=True)
    story_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    story_accessible: Mapped[bool] = mapped_column(Boolean, default=True)
    suggested_hours: Mapped[Decimal] = mapped_column(Numeric(6, 2), default=Decimal("8.00"))
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class TimeEntryOperation(Base):
    __tablename__ = "time_entry_operations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    operation_key: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    story_id: Mapped[int] = mapped_column(Integer, index=True)
    story_title: Mapped[str | None] = mapped_column(String(256), nullable=True)
    story_project: Mapped[str | None] = mapped_column(String(200), nullable=True)
    reference_date: Mapped[date] = mapped_column(Date, index=True)
    title: Mapped[str] = mapped_column(String(256))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    estimated_hours: Mapped[Decimal] = mapped_column(Numeric(6, 2))
    assignee_name: Mapped[str] = mapped_column(String(200))
    task_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    task_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    task_state: Mapped[str | None] = mapped_column(String(80), nullable=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)
    justification: Mapped[str | None] = mapped_column(String(500), nullable=True)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)


class IssueAuditValidation(Base):
    __tablename__ = "issue_audit_validations"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    query_id: Mapped[int] = mapped_column(ForeignKey("issue_audit_queries.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)


class IssueAuditQuery(Base):
    __tablename__ = "issue_audit_queries"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    requester: Mapped[str | None] = mapped_column(String(200), nullable=True)
    organization: Mapped[str] = mapped_column(String(200))
    project: Mapped[str] = mapped_column(String(300))
    work_item_type: Mapped[str] = mapped_column(String(100))
    period_criterion: Mapped[str] = mapped_column(String(20))
    year: Mapped[int] = mapped_column(Integer)
    comment_scope: Mapped[str] = mapped_column(String(20))
    person_name: Mapped[str] = mapped_column(String(300))
    person_identity_id: Mapped[str | None] = mapped_column(String(100), nullable=True)
    person_unique_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    profile_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    state_filter: Mapped[str | None] = mapped_column(String(200), nullable=True)
    period_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    period_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    issues_found: Mapped[int] = mapped_column(Integer, default=0)
    issues_processed: Mapped[int] = mapped_column(Integer, default=0)
    comments_analyzed: Mapped[int] = mapped_column(Integer, default=0)
    comments_matched: Mapped[int] = mapped_column(Integer, default=0)
    failure_count: Mapped[int] = mapped_column(Integer, default=0)
    progress_percent: Mapped[int] = mapped_column(Integer, default=0)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    limitations: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    failed_ids: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    result: Mapped[dict | None] = mapped_column(JSONB, nullable=True)


class AiUsageLog(Base):
    __tablename__ = "ai_usage_logs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    module: Mapped[str] = mapped_column(String(100), index=True)
    model: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(String(30))
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)


class ProjectImpediment(Base):
    __tablename__ = "project_impediments"
    __table_args__ = (UniqueConstraint("stable_key", name="uq_project_impediments_stable_key"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    stable_key: Mapped[str] = mapped_column(String(500), index=True)
    organization: Mapped[str] = mapped_column(String(200), index=True)
    team_project: Mapped[str] = mapped_column(String(200))
    area_path: Mapped[str | None] = mapped_column(String(400), nullable=True)
    initiative_label: Mapped[str] = mapped_column(String(300), index=True)
    scope_key: Mapped[str] = mapped_column(String(500))
    sprint_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    sprint_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    sprint_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    sprint_finish: Mapped[date | None] = mapped_column(Date, nullable=True)
    current_sprint_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    current_sprint_name: Mapped[str | None] = mapped_column(String(300), nullable=True)
    current_sprint_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    current_sprint_finish: Mapped[date | None] = mapped_column(Date, nullable=True)
    work_item_id: Mapped[int] = mapped_column(Integer, index=True)
    work_item_type: Mapped[str | None] = mapped_column(String(80), nullable=True)
    work_item_title: Mapped[str | None] = mapped_column(String(500), nullable=True)
    parent_work_item_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    parent_title: Mapped[str | None] = mapped_column(String(500), nullable=True)
    azure_url: Mapped[str | None] = mapped_column(String(800), nullable=True)
    comment_anchor: Mapped[str] = mapped_column(String(80))
    comment_text: Mapped[str] = mapped_column(Text)
    comment_author: Mapped[str | None] = mapped_column(String(300), nullable=True)
    comment_created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    source_kind: Mapped[str] = mapped_column(String(20))
    azure_status: Mapped[str] = mapped_column(String(40))
    management_status: Mapped[str] = mapped_column(String(20), index=True)
    identified_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    resolved_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    recurrence_suspected: Mapped[bool] = mapped_column(Boolean, default=False)
    related_comments: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    evidence_ids: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    latest_observation: Mapped[str | None] = mapped_column(Text, nullable=True)
    latest_observation_by: Mapped[str | None] = mapped_column(String(200), nullable=True)
    latest_observation_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    events: Mapped[list["ProjectImpedimentEvent"]] = relationship(
        back_populates="impediment", cascade="all, delete-orphan"
    )


class ProjectImpedimentEvent(Base):
    __tablename__ = "project_impediment_events"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    impediment_id: Mapped[int] = mapped_column(
        ForeignKey("project_impediments.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    kind: Mapped[str] = mapped_column(String(40))
    actor: Mapped[str | None] = mapped_column(String(200), nullable=True)
    message: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    impediment: Mapped[ProjectImpediment] = relationship(back_populates="events")


class ProjectImpedimentSyncRun(Base):
    __tablename__ = "project_impediment_sync_runs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, index=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    status: Mapped[str] = mapped_column(String(20), index=True)
    year: Mapped[int] = mapped_column(Integer)
    month: Mapped[int] = mapped_column(Integer)
    organization: Mapped[str] = mapped_column(String(200))
    progress: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    summary: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    error_message: Mapped[str | None] = mapped_column(String(500), nullable=True)


class ProjectImpedimentScanCache(Base):
    __tablename__ = "project_impediment_scan_cache"
    __table_args__ = (
        UniqueConstraint(
            "organization",
            "team_project",
            "work_item_id",
            name="uq_project_impediment_scan_cache_item",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    organization: Mapped[str] = mapped_column(String(200))
    team_project: Mapped[str] = mapped_column(String(200))
    work_item_id: Mapped[int] = mapped_column(Integer)
    changed_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    comment_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    comments: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class ProjectImpedimentAiCache(Base):
    __tablename__ = "project_impediment_ai_cache"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    content_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    classification: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime)
