from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models import Collaborator, CollaboratorAzureSource
from app.services.activity_normalization import NormalizedActivity
from app.services.azure_mapper import SyncIgnoredItem
from app.services.collaborator_matching import find_collaborator_by_assignee
from app.services.azure_import_constants import IMPORT_MODE_ALL_PROJECT, IMPORT_MODE_SELECTED
from app.services.csv_parser import normalize_name


@dataclass(frozen=True)
class ConnectionImportCollaboratorView:
    collaborator_id: int
    collaborator_name: str
    team_project: str
    azure_unique_name: str | None
    azure_wiql_assignee: str | None


@dataclass(frozen=True)
class SourceLinkView:
    id: int
    connection_id: int
    organization: str
    team_project: str
    azure_unique_name: str | None


def list_source_views(db: Session, collaborator_id: int) -> list[SourceLinkView]:
    rows = db.scalars(
        select(CollaboratorAzureSource)
        .options(joinedload(CollaboratorAzureSource.connection))
        .where(CollaboratorAzureSource.collaborator_id == collaborator_id)
        .order_by(
            CollaboratorAzureSource.connection_id.asc(),
            CollaboratorAzureSource.team_project.asc(),
        )
    ).unique().all()
    result: list[SourceLinkView] = []
    for row in rows:
        if row.connection is None:
            continue
        result.append(
            SourceLinkView(
                id=row.id,
                connection_id=row.connection_id,
                organization=row.connection.organization,
                team_project=row.team_project,
                azure_unique_name=row.azure_unique_name,
            )
        )
    return result


def list_connection_import_collaborators(
    db: Session,
    connection_id: int,
) -> list[ConnectionImportCollaboratorView]:
    rows = db.scalars(
        select(CollaboratorAzureSource)
        .options(joinedload(CollaboratorAzureSource.collaborator))
        .where(CollaboratorAzureSource.connection_id == connection_id)
        .order_by(CollaboratorAzureSource.team_project.asc(), CollaboratorAzureSource.id.asc())
    ).unique().all()
    result: list[ConnectionImportCollaboratorView] = []
    for row in rows:
        if row.collaborator is None:
            continue
        result.append(
            ConnectionImportCollaboratorView(
                collaborator_id=row.collaborator_id,
                collaborator_name=row.collaborator.name,
                team_project=row.team_project,
                azure_unique_name=row.azure_unique_name,
                azure_wiql_assignee=row.azure_wiql_assignee,
            )
        )
    return result


def replace_connection_import_sources(
    db: Session,
    connection_id: int,
    *,
    import_collaborator_mode: str,
    collaborators: list[dict],
) -> list[ConnectionImportCollaboratorView]:
    from app.models import AzureDevOpsConnection

    connection = db.get(AzureDevOpsConnection, connection_id)
    if connection is None:
        raise ValueError("Conexão não encontrada.")

    connection.import_collaborator_mode = import_collaborator_mode.strip()
    existing = list(
        db.scalars(
            select(CollaboratorAzureSource).where(CollaboratorAzureSource.connection_id == connection_id)
        ).all()
    )
    for row in existing:
        db.delete(row)
    db.flush()

    seen: set[tuple[int, str]] = set()
    for item in collaborators:
        collaborator_id = int(item["collaborator_id"])
        team_project = str(item["team_project"]).strip()
        if not team_project:
            continue
        key = (collaborator_id, team_project)
        if key in seen:
            continue
        seen.add(key)
        unique = item.get("azure_unique_name")
        wiql = item.get("azure_wiql_assignee")
        db.add(
            CollaboratorAzureSource(
                collaborator_id=collaborator_id,
                connection_id=connection_id,
                team_project=team_project,
                azure_unique_name=str(unique).strip() if unique else None,
                azure_wiql_assignee=str(wiql).strip() if wiql else None,
            )
        )
    db.commit()
    return list_connection_import_collaborators(db, connection_id)


def replace_sources(
    db: Session,
    collaborator_id: int,
    sources: list[dict],
) -> list[SourceLinkView]:
    existing = list(
        db.scalars(
            select(CollaboratorAzureSource).where(CollaboratorAzureSource.collaborator_id == collaborator_id)
        ).all()
    )
    for row in existing:
        db.delete(row)
    db.flush()

    seen: set[tuple[int, str]] = set()
    for item in sources:
        connection_id = int(item["connection_id"])
        team_project = str(item["team_project"]).strip()
        if not team_project:
            continue
        key = (connection_id, team_project)
        if key in seen:
            continue
        seen.add(key)
        unique = item.get("azure_unique_name")
        unique_clean = str(unique).strip() if unique else None
        wiql = item.get("azure_wiql_assignee")
        wiql_clean = str(wiql).strip() if wiql else None
        db.add(
            CollaboratorAzureSource(
                collaborator_id=collaborator_id,
                connection_id=connection_id,
                team_project=team_project,
                azure_unique_name=unique_clean or None,
                azure_wiql_assignee=wiql_clean or None,
            )
        )
    db.commit()
    return list_source_views(db, collaborator_id)


def _assignee_matches_link(
    item: NormalizedActivity,
    link: CollaboratorAzureSource,
    collaborator: Collaborator,
) -> bool:
    if link.azure_unique_name:
        if not item.assignee_unique_name:
            return False
        return normalize_name(item.assignee_unique_name) == normalize_name(link.azure_unique_name)
    match = find_collaborator_by_assignee([collaborator], item.assignee_name)
    return match is not None and match.id == collaborator.id


def filter_by_collaborator_sources(
    db: Session,
    connection_id: int,
    organization: str,
    items: list[NormalizedActivity],
    *,
    import_mode: str = IMPORT_MODE_ALL_PROJECT,
) -> tuple[list[NormalizedActivity], list[SyncIgnoredItem]]:
    links = list(
        db.scalars(
            select(CollaboratorAzureSource)
            .options(joinedload(CollaboratorAzureSource.collaborator))
            .where(CollaboratorAzureSource.connection_id == connection_id)
        ).unique().all()
    )
    if not links:
        if import_mode == IMPORT_MODE_ALL_PROJECT:
            return items, []
        return [], [
            SyncIgnoredItem(
                task_id=item.task_id,
                title=item.title,
                reason=f"Nenhum colaborador vinculado à coleção {organization}.",
            )
            for item in items
        ]

    by_project: dict[str, list[tuple[CollaboratorAzureSource, Collaborator]]] = {}
    for link in links:
        if link.collaborator is None:
            continue
        by_project.setdefault(link.team_project, []).append((link, link.collaborator))

    kept: list[NormalizedActivity] = []
    skipped: list[SyncIgnoredItem] = []
    for item in items:
        project = (item.azure_team_project or "").strip()
        if not project:
            skipped.append(
                SyncIgnoredItem(
                    task_id=item.task_id,
                    title=item.title,
                    reason="Task sem TeamProject definido.",
                )
            )
            continue
        candidates = by_project.get(project)
        if not candidates:
            skipped.append(
                SyncIgnoredItem(
                    task_id=item.task_id,
                    title=item.title,
                    reason=f"Projeto {project} sem colaboradores vinculados nesta coleção.",
                )
            )
            continue
        matched = any(_assignee_matches_link(item, link, collab) for link, collab in candidates)
        if matched:
            kept.append(item)
        else:
            skipped.append(
                SyncIgnoredItem(
                    task_id=item.task_id,
                    title=item.title,
                    reason=(
                        f"Responsável {item.assignee_name} não possui vínculo "
                        f"com {organization}/{project}."
                    ),
                )
            )
    return kept, skipped
