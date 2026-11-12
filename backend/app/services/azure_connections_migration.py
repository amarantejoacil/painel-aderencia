from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import (
    Activity,
    AzureDevOpsConnection,
    AzureDevOpsSettings,
    Collaborator,
    CollaboratorAzureSource,
)
from app.services.azure_devops import normalize_project_names


def migrate_connections_from_settings(db: Session) -> None:
    existing = db.scalar(select(AzureDevOpsConnection.id).limit(1))
    if existing is not None:
        return

    row = db.get(AzureDevOpsSettings, 1)
    if row is None or not row.organization or not row.base_url:
        return

    projects = normalize_project_names(
        row.projects if isinstance(row.projects, list) else None,
        row.project,
    )
    if not projects:
        return

    connection = AzureDevOpsConnection(
        base_url=row.base_url.strip().rstrip("/"),
        organization=row.organization.strip(),
        project=projects[0],
        projects=projects,
        sync_enabled=True,
        is_primary=True,
        work_date_field=row.work_date_field,
        activity_field=row.activity_field,
        completed_hours_field=row.completed_hours_field,
        ignored_assignees=row.ignored_assignees if isinstance(row.ignored_assignees, list) else None,
        ignored_project_scope_keys=(
            row.ignored_project_scope_keys
            if isinstance(row.ignored_project_scope_keys, list)
            else None
        ),
        last_test_at=row.last_test_at,
        last_test_ok=row.last_test_ok,
        updated_at=row.updated_at,
    )
    db.add(connection)
    db.flush()

    collaborators = list(db.scalars(select(Collaborator)).all())
    for collab in collaborators:
        for project_name in projects:
            db.add(
                CollaboratorAzureSource(
                    collaborator_id=collab.id,
                    connection_id=connection.id,
                    team_project=project_name,
                )
            )

    org = connection.organization
    primary_projects = set(projects)
    azure_activities = db.scalars(
        select(Activity).where(Activity.source == "azure_api", Activity.azure_organization.is_(None))
    ).all()
    for activity in azure_activities:
        activity.azure_organization = org
        if not activity.azure_team_project and activity.project:
            proj = activity.project.split("\\")[0].strip()
            if proj in primary_projects:
                activity.azure_team_project = proj
            else:
                activity.azure_team_project = proj or activity.project

    db.commit()


def backfill_activity_origins(db: Session) -> None:
    primary = db.scalars(
        select(AzureDevOpsConnection).where(AzureDevOpsConnection.is_primary.is_(True)).limit(1)
    ).first()
    if primary is None:
        return

    projects = normalize_project_names(
        primary.projects if isinstance(primary.projects, list) else None,
        primary.project,
    )
    project_set = set(projects)
    rows = db.scalars(
        select(Activity).where(Activity.source == "azure_api", Activity.azure_organization.is_(None))
    ).all()
    if not rows:
        return
    for activity in rows:
        activity.azure_organization = primary.organization
        if not activity.azure_team_project and activity.project:
            proj = activity.project.split("\\")[0].strip()
            activity.azure_team_project = proj if proj in project_set or proj else activity.project
    db.commit()
