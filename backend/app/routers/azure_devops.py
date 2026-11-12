from fastapi import APIRouter, Depends, HTTPException, Query

from sqlalchemy.orm import Session

from app.database import get_db
from app.schemas import (
    AzureDevOpsFieldProbeOut,
    AzureDevOpsStatusOut,
    AzureDevOpsSyncCollectionOut,
    AzureDevOpsSyncIn,
    AzureDevOpsSyncPreviewOut,
    AzureSyncPreviewAssigneeOut,
    AzureDevOpsSyncIgnoredOut,
    AzureDevOpsSyncOut,
    AzureDevOpsTestOut,
)
from app.services.activity_persistence import azure_period_label, latest_azure_sync, persist_azure_merge
from app.services.azure_devops_config import (
    build_service,
    get_ignored_assignees,
    is_configured,
    save_ignored_assignees,
)
from app.services.azure_devops_connections import (
    build_service_for_connection,
    build_service_for_organization,
    get_connection,
    get_primary_connection,
    list_active_for_sync,
    save_connection_ignored_assignees,
)
from app.services.azure_devops_errors import AzureDevOpsConfigError, AzureDevOpsError
from app.services.azure_multi_collection_sync import sync_collections_for_period
from app.services.azure_sync_preview import summarize_assignees

router = APIRouter(prefix="/azure-devops", tags=["azure-devops"])

GENERIC_CONNECTION_MESSAGE = "Não foi possível conectar ao Azure DevOps."
GENERIC_SYNC_MESSAGE = "Não foi possível sincronizar com o Azure DevOps."


def _service_or_error(db: Session):
    try:
        return build_service(db)
    except AzureDevOpsConfigError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc


def _collection_outcomes(multi_result) -> list[AzureDevOpsSyncCollectionOut]:
    return [
        AzureDevOpsSyncCollectionOut(
            organization=item.organization,
            connection_id=item.connection_id,
            ok=item.ok,
            tasks_found=item.tasks_found,
            mappable_tasks=item.mappable_tasks,
            errors=item.errors,
            import_mode=item.import_mode,
            wiql_queries_count=item.wiql_queries_count,
            assignee_count=item.assignee_count,
            projects=item.projects,
            work_date_field=item.work_date_field,
            work_date_field_label=item.work_date_field_label,
        )
        for item in multi_result.collections
    ]


def _build_sync_metadata(multi_result, connection_ids: list[int]) -> dict:
    ok_collections = [item for item in multi_result.collections if item.ok]
    failures = [
        {"organization": item.organization, "messages": item.errors}
        for item in multi_result.collections
        if not item.ok
    ]
    return {
        "connection_ids": connection_ids or [item.connection_id for item in multi_result.collections],
        "organizations": [item.organization for item in ok_collections],
        "projects_by_organization": {item.organization: item.projects for item in ok_collections},
        "tasks_by_organization": {item.organization: item.tasks_found for item in ok_collections},
        "assignees_by_organization": {item.organization: item.assignee_count for item in ok_collections},
        "failures": failures,
    }


def _connection_ids_payload(payload: AzureDevOpsSyncIn) -> list[int] | None:
    return payload.connection_ids if payload.connection_ids else None


@router.get("/projects", response_model=list[str])
def list_projects(
    organization: str | None = Query(default=None),
    connection_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[str]:
    if not is_configured(db):
        raise HTTPException(status_code=503, detail="Integração Azure DevOps não configurada.")
    try:
        if connection_id is not None:
            row = get_connection(db, connection_id)
            if row is None:
                raise HTTPException(status_code=404, detail="Coleção não encontrada.")
            service = build_service_for_connection(db, row)
        elif organization:
            service = build_service_for_organization(db, organization)
        else:
            service = _service_or_error(db)
        return service.list_team_projects()
    except AzureDevOpsError as exc:
        raise HTTPException(status_code=502, detail=GENERIC_CONNECTION_MESSAGE) from exc


@router.get("/status", response_model=AzureDevOpsStatusOut)
def get_status(db: Session = Depends(get_db)) -> AzureDevOpsStatusOut:
    last_sync = latest_azure_sync(db)
    return AzureDevOpsStatusOut(
        configured=is_configured(db),
        last_sync_at=last_sync.imported_at if last_sync else None,
    )


@router.post("/test-connection", response_model=AzureDevOpsTestOut)
def test_connection(db: Session = Depends(get_db)) -> AzureDevOpsTestOut:
    if not is_configured(db):
        return AzureDevOpsTestOut(ok=False, message="Integração não configurada.")
    try:
        service = _service_or_error(db)
        service.test_connection()
        return AzureDevOpsTestOut(ok=True, message="Conexão realizada com sucesso")
    except AzureDevOpsError:
        return AzureDevOpsTestOut(ok=False, message=GENERIC_CONNECTION_MESSAGE)


@router.get("/sample-fields", response_model=AzureDevOpsFieldProbeOut)
def sample_fields(db: Session = Depends(get_db)) -> AzureDevOpsFieldProbeOut:
    if not is_configured(db):
        raise HTTPException(status_code=503, detail="Integração Azure DevOps não configurada.")
    try:
        service = _service_or_error(db)
        service.test_connection()
        probe = service.probe_field_names()
        return AzureDevOpsFieldProbeOut(**probe)
    except AzureDevOpsError as exc:
        raise HTTPException(status_code=502, detail=GENERIC_CONNECTION_MESSAGE) from exc


@router.post("/sync-preview", response_model=AzureDevOpsSyncPreviewOut)
def preview_azure_sync(payload: AzureDevOpsSyncIn, db: Session = Depends(get_db)) -> AzureDevOpsSyncPreviewOut:
    if not is_configured(db):
        raise HTTPException(status_code=503, detail="Integração Azure DevOps não configurada.")
    try:
        multi = sync_collections_for_period(
            db,
            year=payload.year,
            month=payload.month,
            persist_fields=False,
            connection_ids=_connection_ids_payload(payload),
        )
        saved_ignored = get_ignored_assignees(db)
        assignees = summarize_assignees(db, multi.all_mapped, saved_ignored)
        mapper_ignored_count = len(multi.all_mapper_ignored)
        return AzureDevOpsSyncPreviewOut(
            period_label=azure_period_label(payload.year, payload.month),
            year=payload.year,
            month=payload.month,
            tasks_found=multi.total_tasks_found,
            mappable_tasks=len(multi.all_mapped),
            mapper_ignored_count=mapper_ignored_count,
            assignees=[AzureSyncPreviewAssigneeOut(**item) for item in assignees],
            saved_ignored_assignees=saved_ignored,
            collections=_collection_outcomes(multi),
        )
    except AzureDevOpsConfigError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AzureDevOpsError as exc:
        raise HTTPException(status_code=502, detail=GENERIC_SYNC_MESSAGE) from exc


@router.post("/sync", response_model=AzureDevOpsSyncOut)
def sync_azure_devops(payload: AzureDevOpsSyncIn, db: Session = Depends(get_db)) -> AzureDevOpsSyncOut:
    if not is_configured(db):
        raise HTTPException(status_code=503, detail="Integração Azure DevOps não configurada.")
    try:
        connection_ids = _connection_ids_payload(payload)
        multi = sync_collections_for_period(
            db,
            year=payload.year,
            month=payload.month,
            extra_ignore_assignees=payload.ignore_assignee_names,
            persist_fields=True,
            connection_ids=connection_ids,
        )

        ok_collections = [coll for coll in multi.collections if coll.ok]
        if not ok_collections:
            messages = [
                f"{coll.organization}: {'; '.join(coll.errors) or 'falha desconhecida'}"
                for coll in multi.collections
            ]
            raise HTTPException(
                status_code=422,
                detail={
                    "message": "Nenhuma coleção foi sincronizada com sucesso.",
                    "details": messages,
                },
            )

        incoming = []
        for coll in ok_collections:
            incoming.extend(coll.mapped)
        synced_organizations = {coll.organization for coll in ok_collections}

        primary = get_primary_connection(db)
        if primary is not None and payload.ignore_assignee_names:
            merged_ignore = list(
                dict.fromkeys([*get_ignored_assignees(db), *payload.ignore_assignee_names])
            )
            save_connection_ignored_assignees(db, primary, merged_ignore)
            save_ignored_assignees(db, merged_ignore)

        extra_warnings: list[dict] = []
        if multi.all_mapper_ignored:
            extra_warnings.append(
                {
                    "kind": "skipped",
                    "message": f"{len(multi.all_mapper_ignored)} Task(s) ignorada(s) por dados incompletos ou inválidos.",
                    "row": None,
                }
            )
        if multi.all_source_filtered:
            extra_warnings.append(
                {
                    "kind": "source_filter",
                    "message": (
                        f"{len(multi.all_source_filtered)} Task(s) ignorada(s) "
                        "por falta de vínculo colaborador/coleção."
                    ),
                    "row": None,
                }
            )
        if multi.all_assignee_ignored:
            extra_warnings.append(
                {
                    "kind": "ignored_assignee",
                    "message": f"{len(multi.all_assignee_ignored)} Task(s) ignorada(s) por regra de responsável.",
                    "row": None,
                }
            )
        for coll in multi.collections:
            if not coll.ok:
                extra_warnings.append(
                    {
                        "kind": "collection_error",
                        "message": f"Coleção {coll.organization}: {'; '.join(coll.errors)}",
                        "row": None,
                    }
                )

        collection_count = max(len(ok_collections), 1)
        sync_metadata = _build_sync_metadata(multi, payload.connection_ids)
        batch, stats = persist_azure_merge(
            db,
            year=payload.year,
            month=payload.month,
            incoming=incoming,
            extra_warnings=extra_warnings,
            collection_count=collection_count,
            synced_organizations=synced_organizations,
            sync_metadata=sync_metadata,
        )

        stats.tasks_found = sum(coll.tasks_found for coll in ok_collections)
        ignored_items = [
            AzureDevOpsSyncIgnoredOut(task_id=item.task_id, title=item.title, reason=item.reason)
            for item in [
                *multi.all_mapper_ignored,
                *multi.all_source_filtered,
                *multi.all_assignee_ignored,
                *stats.ignored_items,
            ]
        ]

        return AzureDevOpsSyncOut(
            period_label=azure_period_label(payload.year, payload.month),
            tasks_found=stats.tasks_found,
            created=stats.created,
            updated=stats.updated,
            ignored=len(ignored_items),
            ignored_items=ignored_items,
            last_sync_at=batch.imported_at,
            import_id=batch.id,
            collections=_collection_outcomes(multi),
        )

    except HTTPException:
        db.rollback()
        raise
    except AzureDevOpsConfigError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except AzureDevOpsError as exc:
        db.rollback()
        raise HTTPException(status_code=502, detail=GENERIC_SYNC_MESSAGE) from exc

    except Exception:
        db.rollback()
        raise HTTPException(status_code=502, detail=GENERIC_SYNC_MESSAGE)
