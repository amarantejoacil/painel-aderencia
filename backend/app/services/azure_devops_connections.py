from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.models import AzureDevOpsConnection, AzureDevOpsSettings, Collaborator, CollaboratorAzureSource
from app.services.azure_import_constants import IMPORT_MODE_ALL_PROJECT, IMPORT_MODE_SELECTED
from app.services.azure_devops import AzureDevOpsService, normalize_project_names
from app.services.azure_devops_config import resolve_pat
from app.services.azure_devops_errors import AzureDevOpsConfigError


@dataclass
class ConnectionView:
    id: int
    base_url: str
    organization: str
    project: str | None
    projects: list[str]
    sync_enabled: bool
    is_primary: bool
    pat_configured: bool
    pat_expires_at: date | None
    work_date_field: str | None
    activity_field: str | None
    completed_hours_field: str | None
    last_test_at: datetime | None
    last_test_ok: bool | None
    configured: bool


def resolve_connection_projects(row: AzureDevOpsConnection) -> list[str]:
    return normalize_project_names(
        row.projects if isinstance(row.projects, list) else None,
        row.project,
    )


def _pat_configured(db: Session) -> tuple[bool, date | None]:
    settings_row = db.get(AzureDevOpsSettings, 1)
    if settings_row and settings_row.encrypted_pat:
        return True, settings_row.pat_expires_at
    return False, settings_row.pat_expires_at if settings_row else None


def to_connection_view(db: Session, row: AzureDevOpsConnection) -> ConnectionView:
    projects = resolve_connection_projects(row)
    pat_ok, pat_expires = _pat_configured(db)
    configured = bool(row.base_url and row.organization and projects and pat_ok)
    return ConnectionView(
        id=row.id,
        base_url=row.base_url,
        organization=row.organization,
        project=projects[0] if projects else row.project,
        projects=projects,
        sync_enabled=row.sync_enabled,
        is_primary=row.is_primary,
        pat_configured=pat_ok,
        pat_expires_at=pat_expires,
        work_date_field=row.work_date_field,
        activity_field=row.activity_field,
        completed_hours_field=row.completed_hours_field,
        last_test_at=row.last_test_at,
        last_test_ok=row.last_test_ok,
        configured=configured,
    )


def list_connections(db: Session) -> list[AzureDevOpsConnection]:
    return list(
        db.scalars(
            select(AzureDevOpsConnection).order_by(
                AzureDevOpsConnection.is_primary.desc(),
                AzureDevOpsConnection.organization.asc(),
            )
        ).all()
    )


def get_connection(db: Session, connection_id: int) -> AzureDevOpsConnection | None:
    return db.get(AzureDevOpsConnection, connection_id)


def get_primary_connection(db: Session) -> AzureDevOpsConnection | None:
    row = db.scalars(
        select(AzureDevOpsConnection).where(AzureDevOpsConnection.is_primary.is_(True)).limit(1)
    ).first()
    if row:
        return row
    return db.scalars(select(AzureDevOpsConnection).order_by(AzureDevOpsConnection.id.asc()).limit(1)).first()


def list_active_for_sync(db: Session) -> list[AzureDevOpsConnection]:
    rows = list_connections(db)
    return [row for row in rows if row.sync_enabled and resolve_connection_projects(row)]


def build_service_for_connection(db: Session, connection: AzureDevOpsConnection) -> AzureDevOpsService:
    pat = resolve_pat(db.get(AzureDevOpsSettings, 1))
    projects = resolve_connection_projects(connection)
    if not pat or not connection.base_url or not connection.organization or not projects:
        raise AzureDevOpsConfigError(
            f"Coleção {connection.organization} não configurada (URL, projetos ou PAT)."
        )
    return AzureDevOpsService(
        base_url=connection.base_url,
        organization=connection.organization,
        projects=projects,
        pat=pat,
        work_date_field=(connection.work_date_field or "").strip(),
        activity_field=connection.activity_field or settings.azure_devops_field_activity,
        completed_hours_field=connection.completed_hours_field or "",
    )


def build_service_for_connection_id(db: Session, connection_id: int) -> AzureDevOpsService:
    row = get_connection(db, connection_id)
    if row is None:
        raise AzureDevOpsConfigError("Conexão Azure DevOps não encontrada.")
    return build_service_for_connection(db, row)


def build_service_for_organization(db: Session, organization: str) -> AzureDevOpsService:
    """Cliente para uma coleção, mesmo antes de existir linha em azure_devops_connections."""
    from app.config import settings as app_settings
    from app.services.azure_devops_config import get_settings_row, resolve_pat

    org = organization.strip()
    if not org:
        raise AzureDevOpsConfigError("Informe a coleção Azure DevOps.")

    row = db.scalars(
        select(AzureDevOpsConnection).where(AzureDevOpsConnection.organization == org).limit(1)
    ).first()
    if row is not None:
        return build_service_for_connection(db, row)

    settings_row = get_settings_row(db)
    pat = resolve_pat(settings_row)
    primary = get_primary_connection(db)
    base_url = (primary.base_url if primary else None) or (
        settings_row.base_url if settings_row else None
    )
    if not base_url:
        base_url = (app_settings.azure_devops_url or "").strip().rstrip("/") or None
    if not base_url or not pat:
        raise AzureDevOpsConfigError("Configure o PAT e a URL do Azure DevOps.")

    placeholder_projects = resolve_connection_projects(primary) if primary else [org]
    if not placeholder_projects:
        placeholder_projects = [org]

    work_date_field = ""
    if primary and primary.organization.strip().casefold() == org.casefold():
        work_date_field = (primary.work_date_field or "").strip()
    if not work_date_field and settings_row:
        settings_org = (settings_row.organization or "").strip()
        if not settings_org or settings_org.casefold() == org.casefold():
            work_date_field = (
                settings_row.work_date_field or app_settings.azure_devops_field_work_date or ""
            ).strip()

    return AzureDevOpsService(
        base_url=base_url,
        organization=org,
        projects=placeholder_projects[:1],
        pat=pat,
        work_date_field=work_date_field,
        activity_field=(primary.activity_field if primary else None)
        or (settings_row.activity_field if settings_row else None)
        or app_settings.azure_devops_field_activity,
        completed_hours_field=(primary.completed_hours_field if primary else None)
        or (settings_row.completed_hours_field if settings_row else None)
        or "",
    )


def get_connection_ignored_assignees(connection: AzureDevOpsConnection) -> list[str]:
    if not connection.ignored_assignees:
        return []
    return [str(name).strip() for name in connection.ignored_assignees if str(name).strip()]


def save_connection_ignored_assignees(db: Session, connection: AzureDevOpsConnection, names: list[str]) -> None:
    cleaned = sorted({name.strip() for name in names if name and name.strip()}, key=str.casefold)
    connection.ignored_assignees = cleaned
    connection.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()


def get_connection_ignored_scope_keys(connection: AzureDevOpsConnection) -> list[str]:
    if not connection.ignored_project_scope_keys:
        return []
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in connection.ignored_project_scope_keys:
        key = str(raw or "").strip()
        if not key or key in seen:
            continue
        seen.add(key)
        cleaned.append(key)
    return cleaned


def save_connection_ignored_scope_keys(
    db: Session, connection: AzureDevOpsConnection, keys: list[str]
) -> list[str]:
    seen: set[str] = set()
    cleaned: list[str] = []
    for raw in keys:
        key = str(raw or "").strip()
        if not key or key in seen:
            continue
        seen.add(key)
        cleaned.append(key)
    connection.ignored_project_scope_keys = cleaned
    connection.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    return cleaned


def record_connection_test_result(db: Session, connection: AzureDevOpsConnection, *, ok: bool) -> None:
    connection.last_test_at = datetime.now(timezone.utc).replace(tzinfo=None)
    connection.last_test_ok = ok
    connection.updated_at = connection.last_test_at
    db.commit()


def persist_connection_discovered_fields(db: Session, connection: AzureDevOpsConnection, mapping: dict) -> None:
    from app.services.azure_devops_config import (
        GENERIC_ACTIVITY_FIELDS,
        GENERIC_COMPLETED_HOURS_FIELDS,
        _should_persist_discovered_field,
    )

    changed = False
    work_date = (mapping.get("work_date_field") or "").strip()
    activity = (mapping.get("activity_field") or "").strip()
    completed_hours = (mapping.get("completed_hours_field") or "").strip()
    from app.services.azure_devops import should_persist_work_date_field

    if work_date and should_persist_work_date_field(connection.work_date_field, work_date):
        connection.work_date_field = work_date
        changed = True
    if _should_persist_discovered_field(connection.activity_field, activity, GENERIC_ACTIVITY_FIELDS):
        connection.activity_field = activity
        changed = True
    if _should_persist_discovered_field(
        connection.completed_hours_field,
        completed_hours,
        GENERIC_COMPLETED_HOURS_FIELDS,
    ):
        connection.completed_hours_field = completed_hours
        changed = True
    if changed:
        connection.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
        db.commit()


IVAN_SEED_NAME = "ivan figueiredo borges"


def seed_dapi_ivan_link(db: Session, connection: AzureDevOpsConnection) -> None:
    if connection.organization.strip().casefold() != "dapi":
        return
    projects = resolve_connection_projects(connection)
    if not projects:
        return
    project = projects[0]
    collaborators = list(db.scalars(select(Collaborator)).all())
    ivan = next(
        (c for c in collaborators if c.name.strip().casefold() == IVAN_SEED_NAME),
        None,
    )
    if ivan is None:
        ivan = next(
            (c for c in collaborators if IVAN_SEED_NAME in c.name.strip().casefold()),
            None,
        )
    if ivan is None:
        return
    existing = db.scalars(
        select(CollaboratorAzureSource)
        .where(
            CollaboratorAzureSource.connection_id == connection.id,
            CollaboratorAzureSource.collaborator_id == ivan.id,
            CollaboratorAzureSource.team_project == project,
        )
        .limit(1)
    ).first()
    if existing is not None:
        return
    db.add(
        CollaboratorAzureSource(
            collaborator_id=ivan.id,
            connection_id=connection.id,
            team_project=project,
        )
    )
    db.commit()


def create_connection(
    db: Session,
    *,
    base_url: str,
    organization: str,
    projects: list[str],
    sync_enabled: bool = True,
    is_primary: bool = False,
    import_collaborator_mode: str | None = None,
) -> AzureDevOpsConnection:
    normalized = normalize_project_names(projects)
    if not normalized:
        raise AzureDevOpsConfigError("Informe ao menos um projeto do Azure DevOps.")

    org = organization.strip()
    existing = db.scalars(
        select(AzureDevOpsConnection).where(AzureDevOpsConnection.organization == org).limit(1)
    ).first()
    if existing:
        raise AzureDevOpsConfigError(f"A coleção {org} já está cadastrada.")

    if is_primary:
        db.execute(
            update(AzureDevOpsConnection).values(is_primary=False).where(AzureDevOpsConnection.is_primary.is_(True))
        )

    mode = (import_collaborator_mode or "").strip()
    if not mode:
        mode = IMPORT_MODE_SELECTED if org.casefold() == "dapi" else IMPORT_MODE_ALL_PROJECT

    row = AzureDevOpsConnection(
        base_url=base_url.strip().rstrip("/"),
        organization=org,
        projects=normalized,
        project=normalized[0],
        sync_enabled=sync_enabled,
        is_primary=is_primary,
        import_collaborator_mode=mode,
        updated_at=datetime.now(timezone.utc).replace(tzinfo=None),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    if org.casefold() == "dapi":
        seed_dapi_ivan_link(db, row)
    return row


def update_connection(
    db: Session,
    connection: AzureDevOpsConnection,
    *,
    base_url: str | None = None,
    organization: str | None = None,
    projects: list[str] | None = None,
    sync_enabled: bool | None = None,
    is_primary: bool | None = None,
    import_collaborator_mode: str | None = None,
) -> AzureDevOpsConnection:
    if base_url is not None:
        connection.base_url = base_url.strip().rstrip("/")
    if organization is not None:
        org = organization.strip()
        if org != connection.organization:
            clash = db.scalars(
                select(AzureDevOpsConnection)
                .where(AzureDevOpsConnection.organization == org, AzureDevOpsConnection.id != connection.id)
                .limit(1)
            ).first()
            if clash:
                raise AzureDevOpsConfigError(f"A coleção {org} já está cadastrada.")
        connection.organization = org
    if projects is not None:
        normalized = normalize_project_names(projects)
        if not normalized:
            raise AzureDevOpsConfigError("Informe ao menos um projeto do Azure DevOps.")
        connection.projects = normalized
        connection.project = normalized[0]
    if sync_enabled is not None:
        connection.sync_enabled = sync_enabled
    if import_collaborator_mode is not None:
        from app.services.azure_import_targets import normalize_import_mode

        connection.import_collaborator_mode = normalize_import_mode(import_collaborator_mode)
    if is_primary is True:
        db.execute(
            update(AzureDevOpsConnection)
            .values(is_primary=False)
            .where(
                AzureDevOpsConnection.is_primary.is_(True),
                AzureDevOpsConnection.id != connection.id,
            )
        )
        connection.is_primary = True
    elif is_primary is False and connection.is_primary:
        others = db.scalars(
            select(AzureDevOpsConnection)
            .where(AzureDevOpsConnection.id != connection.id)
            .order_by(AzureDevOpsConnection.id.asc())
            .limit(1)
        ).first()
        if others is None:
            raise AzureDevOpsConfigError("Deve existir ao menos uma coleção primária.")
        connection.is_primary = False
        others.is_primary = True

    connection.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()
    db.refresh(connection)
    _sync_legacy_settings_from_primary(db, connection if connection.is_primary else get_primary_connection(db))
    return connection


def delete_connection(db: Session, connection: AzureDevOpsConnection) -> None:
    if connection.is_primary:
        raise AzureDevOpsConfigError("Não é possível excluir a coleção primária.")
    db.delete(connection)
    db.commit()


def _sync_legacy_settings_from_primary(db: Session, primary: AzureDevOpsConnection | None) -> None:
    if primary is None:
        return
    row = db.get(AzureDevOpsSettings, 1)
    if row is None:
        row = AzureDevOpsSettings(id=1)
        db.add(row)
    projects = resolve_connection_projects(primary)
    row.base_url = primary.base_url
    row.organization = primary.organization
    row.projects = projects
    row.project = projects[0] if projects else primary.project
    row.work_date_field = primary.work_date_field or row.work_date_field
    row.activity_field = primary.activity_field or row.activity_field
    row.completed_hours_field = primary.completed_hours_field or row.completed_hours_field
    row.ignored_assignees = primary.ignored_assignees
    row.ignored_project_scope_keys = primary.ignored_project_scope_keys
    row.last_test_at = primary.last_test_at
    row.last_test_ok = primary.last_test_ok
    row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()


def save_global_credentials(
    db: Session,
    *,
    pat: str | None,
    pat_expires_at: date | None,
) -> None:
    from app.services.azure_devops_config import _ensure_row
    from app.services.secret_encryption import encrypt_secret

    row = _ensure_row(db)
    if pat is not None and pat.strip():
        row.encrypted_pat = encrypt_secret(pat.strip())
    row.pat_expires_at = pat_expires_at
    row.updated_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.commit()


def is_any_connection_configured(db: Session) -> bool:
    pat_ok, _ = _pat_configured(db)
    if not pat_ok:
        return False
    for conn in list_connections(db):
        if resolve_connection_projects(conn):
            return True
    settings_row = db.get(AzureDevOpsSettings, 1)
    if settings_row and settings_row.organization and settings_row.base_url:
        from app.services.azure_devops_config import resolve_projects

        return bool(resolve_projects(settings_row))
    return False
