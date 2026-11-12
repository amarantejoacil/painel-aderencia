from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models import AzureDevOpsConnection
from app.services.activity_normalization import NormalizedActivity
from app.services.azure_devops_connections import (
    build_service_for_connection,
    get_connection_ignored_assignees,
    list_active_for_sync,
    persist_connection_discovered_fields,
    resolve_connection_projects,
)
from app.services.azure_devops import label_work_date_field
from app.services.azure_devops_errors import AzureDevOpsConfigError, AzureDevOpsError
from app.services.azure_import_targets import resolve_import_targets
from app.services.azure_mapper import SyncIgnoredItem
from app.services.azure_sync_preview import fetch_and_map_period, filter_by_ignored_assignees
from app.services.collaborator_azure_sources import filter_by_collaborator_sources


@dataclass
class CollectionSyncResult:
    organization: str
    connection_id: int
    ok: bool
    tasks_found: int = 0
    mappable_tasks: int = 0
    mapper_ignored_count: int = 0
    errors: list[str] = field(default_factory=list)
    mapped: list[NormalizedActivity] = field(default_factory=list)
    mapper_ignored: list[SyncIgnoredItem] = field(default_factory=list)
    source_filtered: list[SyncIgnoredItem] = field(default_factory=list)
    assignee_ignored: list[SyncIgnoredItem] = field(default_factory=list)
    import_mode: str | None = None
    wiql_queries_count: int | None = None
    assignee_count: int = 0
    projects: list[str] = field(default_factory=list)
    work_date_field: str | None = None
    work_date_field_label: str | None = None


def connections_for_sync(
    db: Session,
    connection_ids: list[int] | None = None,
) -> list[AzureDevOpsConnection]:
    active = list_active_for_sync(db)
    if not connection_ids:
        return active
    requested = set(connection_ids)
    selected = [row for row in active if row.id in requested]
    found_ids = {row.id for row in selected}
    missing = sorted(requested - found_ids)
    if missing:
        raise AzureDevOpsConfigError(
            f"Coleção(ões) inválida(s), inativa(s) ou sem projetos: {', '.join(str(i) for i in missing)}."
        )
    if not selected:
        raise AzureDevOpsConfigError("Selecione ao menos uma fonte para sincronização.")
    return selected


@dataclass
class MultiCollectionSyncResult:
    collections: list[CollectionSyncResult] = field(default_factory=list)
    all_mapped: list[NormalizedActivity] = field(default_factory=list)
    all_mapper_ignored: list[SyncIgnoredItem] = field(default_factory=list)
    all_source_filtered: list[SyncIgnoredItem] = field(default_factory=list)
    all_assignee_ignored: list[SyncIgnoredItem] = field(default_factory=list)
    total_tasks_found: int = 0


def sync_collections_for_period(
    db: Session,
    *,
    year: int,
    month: int,
    extra_ignore_assignees: list[str] | None = None,
    persist_fields: bool = True,
    connection_ids: list[int] | None = None,
) -> MultiCollectionSyncResult:
    connections = connections_for_sync(db, connection_ids)
    outcome = MultiCollectionSyncResult()

    for connection in connections:
        projects = resolve_connection_projects(connection)
        coll_result = CollectionSyncResult(
            organization=connection.organization,
            connection_id=connection.id,
            ok=True,
            projects=projects,
        )
        try:
            target_resolution = resolve_import_targets(db, connection)
            coll_result.import_mode = target_resolution.mode
            coll_result.wiql_queries_count = target_resolution.wiql_queries_count or None

            service = build_service_for_connection(db, connection)
            mapped, mapper_ignored, tasks_found, mapping = fetch_and_map_period(
                service,
                year=year,
                month=month,
                azure_organization=connection.organization,
                assignee_literals_by_project=target_resolution.assignee_literals_by_project,
            )
            if persist_fields:
                persist_connection_discovered_fields(db, connection, mapping)

            work_date_ref = (mapping.get("work_date_field") or "").strip() or None
            coll_result.work_date_field = work_date_ref
            coll_result.work_date_field_label = (
                label_work_date_field(work_date_ref) if work_date_ref else None
            )

            mapped, source_filtered = filter_by_collaborator_sources(
                db,
                connection.id,
                connection.organization,
                mapped,
                import_mode=target_resolution.mode,
            )

            ignored_names = list(
                dict.fromkeys(
                    [
                        *get_connection_ignored_assignees(connection),
                        *(extra_ignore_assignees or []),
                    ]
                )
            )
            mapped, assignee_ignored = filter_by_ignored_assignees(mapped, ignored_names)

            coll_result.tasks_found = tasks_found
            coll_result.mappable_tasks = len(mapped)
            coll_result.assignee_count = len({item.assignee_name for item in mapped if item.assignee_name})
            coll_result.mapper_ignored_count = len(mapper_ignored)
            coll_result.mapped = mapped
            coll_result.mapper_ignored = mapper_ignored
            coll_result.source_filtered = source_filtered
            coll_result.assignee_ignored = assignee_ignored

            outcome.all_mapped.extend(mapped)
            outcome.all_mapper_ignored.extend(mapper_ignored)
            outcome.all_source_filtered.extend(source_filtered)
            outcome.all_assignee_ignored.extend(assignee_ignored)
            outcome.total_tasks_found += tasks_found
        except AzureDevOpsConfigError as exc:
            coll_result.ok = False
            coll_result.errors.append(str(exc))
        except AzureDevOpsError as exc:
            coll_result.ok = False
            coll_result.errors.append(str(exc))
        except Exception as exc:
            coll_result.ok = False
            coll_result.errors.append(str(exc) or "Erro desconhecido na sincronização.")

        outcome.collections.append(coll_result)

    return outcome


def connection_label(connection: AzureDevOpsConnection) -> str:
    projects = resolve_connection_projects(connection)
    return f"{connection.organization} ({', '.join(projects)})"
