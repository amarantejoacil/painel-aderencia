from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import (
    AzureDevOpsSettings,
    ProjectImpediment,
    ProjectImpedimentEvent,
    ProjectImpedimentScanCache,
    ProjectImpedimentSyncRun,
)
from app.services.azure_devops import API_VERSION, AzureDevOpsService
from app.services.azure_devops_connections import build_service_for_organization, list_connections
from app.services.azure_devops_errors import AzureDevOpsError
from app.services.project_tracking.azure_wit import (
    fetch_work_items,
    list_dated_iterations,
    wiql_child_work_item_ids,
    wiql_story_ids,
    work_item_web_url,
)
from app.services.project_tracking.catalog import ProjectScope
from app.services.project_tracking.dates import parse_azure_calendar_date, parse_azure_datetime
from app.services.project_tracking.facade import load_scopes
from app.services.project_tracking.impediment_center.ai_classify import classify_ambiguous
from app.services.project_tracking.impediment_center.logic import (
    Incident,
    IterationWindow,
    build_incidents,
    comment_anchor,
    cuiaba_today,
    eligible_iterations,
    first_field_signal,
    initiative_scopes,
    iteration_in_scope,
    mark_cross_sync_recurrence,
    plan_upsert,
    plain_text,
    public_error,
    run_scope_loop,
    stable_key,
)

_BASE_FIELDS = [
    "System.Id",
    "System.Title",
    "System.State",
    "System.WorkItemType",
    "System.AreaPath",
    "System.IterationPath",
    "System.Parent",
    "System.CommentCount",
    "System.ChangedDate",
    "System.Tags",
]
_EVENT_MESSAGE = {
    "identified": "Impedimento identificado a partir do Azure DevOps.",
    "evidence_updated": "Evidências atualizadas na sincronização. A situação gerencial foi preservada.",
    "azure_status_changed": "A situação identificada no Azure DevOps foi atualizada.",
    "recurrence_suspected": "Possível reincidência sinalizada para avaliação. O impedimento não foi reaberto.",
}


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def fail_interrupted_syncs(db: Session) -> None:
    rows = list(
        db.scalars(
            select(ProjectImpedimentSyncRun).where(ProjectImpedimentSyncRun.status.in_(("pending", "running")))
        ).all()
    )
    if not rows:
        return
    moment = utcnow()
    for row in rows:
        row.status = "failed"
        row.error_message = "Sincronização interrompida antes da conclusão."
        row.finished_at = moment
    db.commit()


def target_organizations(db: Session, organization: str | None) -> list[str]:
    wanted = (organization or "").strip()
    if wanted in {"", "*"}:
        wanted = ""
    enabled = [item.organization for item in list_connections(db) if item.sync_enabled and item.organization]
    if wanted:
        match = [name for name in enabled if name.casefold() == wanted.casefold()]
        return match or [wanted]
    if enabled:
        return enabled
    settings_row = db.get(AzureDevOpsSettings, 1)
    if settings_row and settings_row.organization:
        return [settings_row.organization]
    return []


def _naive(raw: str | None) -> datetime | None:
    parsed = parse_azure_datetime(raw)
    if parsed is None:
        return None
    return parsed.astimezone(timezone.utc).replace(tzinfo=None)


def _parent_id(raw: object) -> int | None:
    if isinstance(raw, int):
        return raw
    if str(raw or "").isdigit():
        return int(str(raw))
    return None


def impediment_field_refs(service: AzureDevOpsService, team_project: str) -> list[str]:
    url = f"{service.project_base(team_project)}/_apis/wit/fields?api-version={API_VERSION}"
    try:
        payload = service._request("GET", url)
    except AzureDevOpsError:
        return ["Custom.TemouTeveimpedimentoUS"]
    refs: list[str] = []
    for item in payload.get("value") or []:
        blob = f"{item.get('name') or ''} {item.get('referenceName') or ''}".casefold()
        reference = item.get("referenceName")
        if reference and "imped" in blob and reference not in refs:
            refs.append(str(reference))
    if "Custom.TemouTeveimpedimentoUS" not in refs:
        refs.append("Custom.TemouTeveimpedimentoUS")
    return refs


def read_comments(
    service: AzureDevOpsService,
    team_project: str,
    work_item_id: int,
) -> tuple[list[dict], str | None]:
    from urllib.parse import urlencode

    collected: list[dict] = []
    continuation: str | None = None
    try:
        for _page in range(20):
            params: dict[str, str | int] = {"$top": 200, "order": "asc", "api-version": "7.1-preview.4"}
            if continuation:
                params["continuationToken"] = continuation
            url = (
                f"{service.project_base(team_project)}/_apis/wit/workItems/{int(work_item_id)}/comments"
                f"?{urlencode(params)}"
            )
            payload = service._request("GET", url)
            collected.extend(payload.get("comments") or [])
            continuation = str(payload.get("continuationToken") or "").strip() or None
            if not continuation:
                break
    except AzureDevOpsError as exc:
        return [], public_error(exc)
    rows: list[dict] = []
    for item in collected:
        text = plain_text(item.get("text"))
        if not text:
            continue
        author = item.get("createdBy") or {}
        name = author.get("displayName") if isinstance(author, dict) else None
        rows.append(
            {
                "comment_id": item.get("id"),
                "author": str(name).strip() if name else None,
                "created_at": item.get("createdDate"),
                "text": text[:12000],
            }
        )
    return rows, None


def _tag_signal(raw: object) -> str | None:
    for part in str(raw or "").split(";"):
        text = part.strip()
        if text and "imped" in text.casefold():
            return text
    return None


def _load_cache(db: Session, organization: str, team_project: str, work_item_id: int):
    return db.scalar(
        select(ProjectImpedimentScanCache).where(
            ProjectImpedimentScanCache.organization == organization,
            ProjectImpedimentScanCache.team_project == team_project,
            ProjectImpedimentScanCache.work_item_id == work_item_id,
        )
    )


def _store_cache(
    db: Session,
    *,
    organization: str,
    team_project: str,
    work_item_id: int,
    changed_at: str | None,
    comment_count: int | None,
    comments: list[dict],
) -> None:
    row = _load_cache(db, organization, team_project, work_item_id)
    if row is None:
        row = ProjectImpedimentScanCache(
            organization=organization,
            team_project=team_project,
            work_item_id=work_item_id,
        )
        db.add(row)
    row.changed_at = changed_at
    row.comment_count = comment_count
    row.comments = comments
    row.updated_at = utcnow()


def _cache_hit(row, changed_at: str | None, comment_count: int | None) -> bool:
    if row is None or comment_count is None or not changed_at:
        return False
    return row.changed_at == changed_at and row.comment_count == comment_count


def _add_event(db: Session, impediment_id: int, kind: str, *, actor: str | None = None, message: str | None = None) -> None:
    db.add(
        ProjectImpedimentEvent(
            impediment_id=impediment_id,
            created_at=utcnow(),
            kind=kind,
            actor=actor,
            message=message or _EVENT_MESSAGE.get(kind, kind),
            payload=None,
        )
    )


def _upsert(
    db: Session,
    *,
    organization: str,
    scope: ProjectScope,
    sprint: IterationWindow,
    incident: Incident,
) -> str:
    key = stable_key(organization, scope.team_project, incident.work_item_id, incident.anchor)
    existing = db.scalar(select(ProjectImpediment).where(ProjectImpediment.stable_key == key))
    if existing is not None and existing.management_status == "discarded":
        return "skipped"
    incoming = incident.as_dict()
    plan = plan_upsert(
        None
        if existing is None
        else {
            "management_status": existing.management_status,
            "azure_status": existing.azure_status,
            "recurrence_suspected": existing.recurrence_suspected,
            "related": existing.related_comments or [],
            "comment_text": existing.comment_text,
            "comment_author": existing.comment_author,
            "comment_created_at": existing.comment_created_at.isoformat() if existing.comment_created_at else None,
        },
        incoming,
    )
    moment = utcnow()
    if existing is None:
        row = ProjectImpediment(
            stable_key=key,
            organization=organization,
            team_project=scope.team_project,
            area_path=scope.area_path,
            initiative_label=scope.label,
            scope_key=scope.key,
            sprint_path=sprint.path,
            sprint_name=sprint.name,
            sprint_start=sprint.start,
            sprint_finish=sprint.finish,
            current_sprint_path=sprint.path,
            current_sprint_name=sprint.name,
            current_sprint_start=sprint.start,
            current_sprint_finish=sprint.finish,
            work_item_id=incident.work_item_id,
            work_item_type=incident.work_item_type,
            work_item_title=incident.work_item_title,
            parent_work_item_id=incident.parent_work_item_id,
            parent_title=incident.parent_title,
            azure_url=incident.azure_url,
            comment_anchor=incident.anchor,
            comment_text=plan["comment_text"],
            comment_author=plan["comment_author"],
            comment_created_at=_naive(plan["comment_created_at"]),
            source_kind=incident.source_kind,
            azure_status=plan["azure_status"],
            management_status="pending",
            identified_at=moment,
            recurrence_suspected=plan["recurrence_suspected"],
            related_comments=plan["related"],
            evidence_ids=incident.evidence_ids,
            last_synced_at=moment,
            updated_at=moment,
        )
        db.add(row)
        db.flush()
        for kind in plan["events"]:
            _add_event(db, row.id, kind, actor="Sincronização")
        return "create"
    existing.azure_status = plan["azure_status"]
    existing.recurrence_suspected = plan["recurrence_suspected"]
    existing.related_comments = plan["related"]
    existing.comment_text = plan["comment_text"]
    existing.comment_author = plan["comment_author"]
    created = _naive(plan["comment_created_at"])
    if created is not None:
        existing.comment_created_at = created
    existing.evidence_ids = incident.evidence_ids
    existing.current_sprint_path = sprint.path
    existing.current_sprint_name = sprint.name
    existing.current_sprint_start = sprint.start
    existing.current_sprint_finish = sprint.finish
    existing.work_item_title = incident.work_item_title or existing.work_item_title
    existing.azure_url = incident.azure_url or existing.azure_url
    existing.last_synced_at = moment
    existing.updated_at = moment
    for kind in plan["events"]:
        _add_event(db, existing.id, kind, actor="Sincronização")
    return "update"


def _previous_for_story(db: Session, organization: str, team_project: str, work_item_ids: list[int]) -> list[dict]:
    if not work_item_ids:
        return []
    rows = db.scalars(
        select(ProjectImpediment).where(
            ProjectImpediment.organization == organization,
            ProjectImpediment.team_project == team_project,
            ProjectImpediment.work_item_id.in_(work_item_ids),
        )
    ).all()
    return [
        {
            "anchor": row.comment_anchor,
            "management_status": row.management_status,
            "azure_status": row.azure_status,
            "comment_text": row.comment_text,
            "work_item_id": row.work_item_id,
        }
        for row in rows
    ]


def _comment_count(raw: object) -> int | None:
    if raw is None or raw == "":
        return None
    try:
        return int(raw)
    except (TypeError, ValueError):
        return None


def _comments_for_item(
    db: Session,
    service: AzureDevOpsService,
    *,
    organization: str,
    team_project: str,
    work_item_id: int,
    changed_at: str | None,
    comment_count: int | None,
    base: dict,
) -> tuple[list[dict], str | None]:
    cached = _load_cache(db, organization, team_project, work_item_id)
    if _cache_hit(cached, changed_at, comment_count):
        stored = list(cached.comments or [])
    else:
        stored, error = read_comments(service, team_project, work_item_id)
        if error:
            return [], error
        _store_cache(
            db,
            organization=organization,
            team_project=team_project,
            work_item_id=work_item_id,
            changed_at=changed_at,
            comment_count=comment_count,
            comments=stored,
        )
    rows = []
    for item in stored:
        rows.append({**base, **item, "work_item_id": work_item_id})
    return rows, None


def _scan_scope(
    db: Session,
    service: AzureDevOpsService,
    scope: ProjectScope,
    iterations: list[IterationWindow],
    field_refs: list[str],
    *,
    year: int,
    month: int,
    today,
) -> dict:
    selected = [
        item
        for item in eligible_iterations(iterations, year=year, month=month, today=today)
        if iteration_in_scope(item.path, scope.team_project, scope.area_path)
    ]
    created = updated = recurrences = 0
    work_items = 0
    comments_seen = 0
    notes: list[str] = []
    partial = False
    fields = list(dict.fromkeys([*_BASE_FIELDS, *field_refs]))
    ambiguous = lambda text: classify_ambiguous(db, text)
    for sprint in selected:
        try:
            story_ids = wiql_story_ids(
                service,
                scope.team_project,
                iteration_path=sprint.path,
                area_path=scope.area_path,
            )
        except AzureDevOpsError as exc:
            raise RuntimeError(public_error(exc)) from exc
        if not story_ids:
            continue
        try:
            stories = fetch_work_items(service, story_ids, fields=fields)
        except AzureDevOpsError as exc:
            raise RuntimeError(public_error(exc)) from exc
        story_rows = [item for item in stories if item.get("id") is not None]
        work_items += len(story_rows)
        parent_ids = [int(item["id"]) for item in story_rows]
        tasks_by_parent: dict[int, list[dict]] = {parent: [] for parent in parent_ids}
        try:
            child_ids = wiql_child_work_item_ids(service, scope.team_project, parent_ids)
            if child_ids:
                children = fetch_work_items(service, child_ids, fields=fields)
            else:
                children = []
        except AzureDevOpsError:
            children = []
            partial = True
            notes.append(f"{scope.label}: tasks da sprint {sprint.name} não puderam ser lidas.")
        for child in children:
            if child.get("id") is None:
                continue
            child_fields = child.get("fields") or {}
            if str(child_fields.get("System.WorkItemType") or "") not in {"Task", "Bug"}:
                continue
            parent = _parent_id(child_fields.get("System.Parent"))
            if parent in tasks_by_parent:
                tasks_by_parent[parent].append(child)
        work_items += sum(len(items) for items in tasks_by_parent.values())
        for story in story_rows:
            story_fields = story.get("fields") or {}
            story_id = int(story["id"])
            title = story_fields.get("System.Title")
            url = work_item_web_url(service, scope.team_project, story_id)
            signal = first_field_signal(story_fields, field_refs) or _tag_signal(story_fields.get("System.Tags"))
            comments, error = _comments_for_item(
                db,
                service,
                organization=scope.organization,
                team_project=scope.team_project,
                work_item_id=story_id,
                changed_at=str(story_fields.get("System.ChangedDate") or "") or None,
                comment_count=_comment_count(story_fields.get("System.CommentCount")),
                base={
                    "work_item_type": story_fields.get("System.WorkItemType") or "User Story",
                    "work_item_title": title,
                    "azure_url": url,
                    "parent_work_item_id": None,
                    "parent_title": None,
                },
            )
            if error:
                partial = True
                notes.append(f"{scope.label}: comentários do item {story_id} indisponíveis ({error}).")
                continue
            failed_tasks: set[int] = set()
            for task in tasks_by_parent.get(story_id, []):
                task_fields = task.get("fields") or {}
                task_id = int(task["id"])
                task_comments, task_error = _comments_for_item(
                    db,
                    service,
                    organization=scope.organization,
                    team_project=scope.team_project,
                    work_item_id=task_id,
                    changed_at=str(task_fields.get("System.ChangedDate") or "") or None,
                    comment_count=_comment_count(task_fields.get("System.CommentCount")),
                    base={
                        "work_item_type": task_fields.get("System.WorkItemType") or "Task",
                        "work_item_title": task_fields.get("System.Title"),
                        "azure_url": work_item_web_url(service, scope.team_project, task_id),
                        "parent_work_item_id": story_id,
                        "parent_title": title,
                    },
                )
                if task_error:
                    partial = True
                    failed_tasks.add(task_id)
                    notes.append(f"{scope.label}: comentários do item {task_id} indisponíveis ({task_error}).")
                    continue
                comments.extend(task_comments)
            comments_seen += len(comments)
            ids = [story_id, *[int(task["id"]) for task in tasks_by_parent.get(story_id, [])]]
            previous = _previous_for_story(db, scope.organization, scope.team_project, ids)
            incidents = build_incidents(
                comments,
                field_label=signal,
                story={
                    "work_item_id": story_id,
                    "work_item_type": story_fields.get("System.WorkItemType") or "User Story",
                    "work_item_title": title,
                    "azure_url": url,
                },
                resolve_ambiguous=ambiguous,
            )
            for task in tasks_by_parent.get(story_id, []):
                task_fields = task.get("fields") or {}
                task_id = int(task["id"])
                task_signal = first_field_signal(task_fields, field_refs) or _tag_signal(task_fields.get("System.Tags"))
                if not task_signal:
                    continue
                if any(item.work_item_id == task_id for item in incidents):
                    continue
                incidents.extend(
                    build_incidents(
                        [],
                        field_label=task_signal,
                        story={
                            "work_item_id": task_id,
                            "work_item_type": task_fields.get("System.WorkItemType") or "Task",
                            "work_item_title": task_fields.get("System.Title"),
                            "azure_url": work_item_web_url(service, scope.team_project, task_id),
                        },
                        resolve_ambiguous=ambiguous,
                    )
                )
                for incident in incidents:
                    if incident.work_item_id == task_id and incident.parent_work_item_id is None:
                        incident.parent_work_item_id = story_id
                        incident.parent_title = title
            for incident in incidents:
                mark_cross_sync_recurrence(
                    incident,
                    [item for item in previous if item["work_item_id"] == incident.work_item_id],
                )
                outcome = _upsert(
                    db,
                    organization=scope.organization,
                    scope=scope,
                    sprint=sprint,
                    incident=incident,
                )
                if outcome == "create":
                    created += 1
                    if incident.recurrence_hint:
                        recurrences += 1
                else:
                    updated += 1
            produced = {
                stable_key(scope.organization, scope.team_project, incident.work_item_id, incident.anchor)
                for incident in incidents
            }
            readable_ids = [story_id, *[item for item in ids if item not in failed_tasks and item != story_id]]
            stale_rows = db.scalars(
                select(ProjectImpediment).where(
                    ProjectImpediment.organization == scope.organization,
                    ProjectImpediment.team_project == scope.team_project,
                    ProjectImpediment.work_item_id.in_(readable_ids or [-1]),
                    ProjectImpediment.management_status == "pending",
                    ProjectImpediment.latest_observation.is_(None),
                )
            ).all()
            for stale in stale_rows:
                if stale.stable_key not in produced:
                    db.delete(stale)
            db.commit()
    return {
        "created": created,
        "updated": updated,
        "recurrences": recurrences,
        "sprints": len(selected),
        "work_items": work_items,
        "comments": comments_seen,
        "notes": notes[:8],
        "partial": partial,
        "sprint_rows": [{"scope_key": scope.key, "name": item.name} for item in selected],
    }


def execute_sync(db: Session, run: ProjectImpedimentSyncRun) -> dict:
    organizations = target_organizations(db, None if run.organization == "*" else run.organization)
    if not organizations:
        raise RuntimeError("Nenhuma coleção do acompanhamento de projetos está configurada.")
    today = cuiaba_today()
    jobs: dict[str, tuple[str, AzureDevOpsService, ProjectScope, list[IterationWindow], list[str]]] = {}
    coverage: list[str] = []
    pre_failures: list[dict] = []
    for organization in organizations:
        try:
            service = build_service_for_organization(db, organization)
            scopes = initiative_scopes(load_scopes(db, service, organization=organization))
        except Exception as exc:
            coverage.append(f"{organization}: {public_error(exc)}")
            continue
        by_project: dict[str, list[IterationWindow]] = {}
        field_refs_by_project: dict[str, list[str]] = {}
        failed_projects: set[str] = set()
        for scope in scopes:
            if scope.team_project in failed_projects:
                continue
            if scope.team_project not in by_project:
                try:
                    raw = list_dated_iterations(service, scope.team_project)
                except AzureDevOpsError as exc:
                    failed_projects.add(scope.team_project)
                    pre_failures.append({"label": scope.team_project, "message": public_error(exc)})
                    continue
                windows = []
                for item in raw:
                    start = parse_azure_calendar_date(item.start)
                    finish = parse_azure_calendar_date(item.finish)
                    if start is None or finish is None:
                        continue
                    windows.append(IterationWindow(path=item.path, name=item.name, start=start, finish=finish))
                by_project[scope.team_project] = windows
                try:
                    field_refs_by_project[scope.team_project] = impediment_field_refs(service, scope.team_project)
                except Exception:
                    field_refs_by_project[scope.team_project] = ["Custom.TemouTeveimpedimentoUS"]
                    coverage.append(f"{scope.team_project}: campos de impedimento não puderam ser listados. A varredura usou o campo conhecido e os comentários.")
            job_key = scope.key
            jobs[job_key] = (
                scope.label,
                service,
                scope,
                by_project.get(scope.team_project) or [],
                field_refs_by_project.get(scope.team_project) or ["Custom.TemouTeveimpedimentoUS"],
            )
    order = list(jobs)
    total = max(len(order), 1)
    sprint_rows: list[dict] = []

    def process(job_key: str) -> dict:
        label, service, scope, iterations, refs = jobs[job_key]
        index = order.index(job_key)
        run.progress = {
            "current_label": label,
            "organization": scope.organization,
            "completed": index,
            "total": total,
        }
        db.commit()
        result = _scan_scope(
            db,
            service,
            scope,
            iterations,
            refs,
            year=run.year,
            month=run.month,
            today=today,
        )
        sprint_rows.extend(result.get("sprint_rows") or [])
        return result

    summary = run_scope_loop(order, process)
    labels = {key: jobs[key][0] for key in jobs}
    summary["projects_consulted"] = [labels.get(item, item) for item in summary["projects_consulted"]]
    for failure in summary["failures"]:
        failure["label"] = labels.get(failure["label"], failure["label"])
    summary["failures"] = [*pre_failures, *summary["failures"]]
    if pre_failures or coverage:
        summary["complete"] = False
    summary["sprint_rows"] = sprint_rows
    summary["notes"] = list(dict.fromkeys([*coverage, *summary.get("notes", [])]))
    if coverage:
        summary["complete"] = False
    summary["projects_failed"] = summary.get("failures") or []
    return summary


def run_impediment_sync(run_id: int) -> None:
    db = SessionLocal()
    try:
        run = db.get(ProjectImpedimentSyncRun, run_id)
        if run is None:
            return
        run.status = "running"
        run.progress = {"current_label": "Preparando", "completed": 0, "total": 1}
        db.commit()
        try:
            summary = execute_sync(db, run)
            run = db.get(ProjectImpedimentSyncRun, run_id)
            if run is None:
                return
            run.summary = summary
            run.status = "completed" if summary.get("complete") else "partial"
            run.error_message = None
        except Exception as exc:
            db.rollback()
            run = db.get(ProjectImpedimentSyncRun, run_id)
            if run is None:
                return
            run.status = "failed"
            run.error_message = public_error(exc)
        run.finished_at = utcnow()
        run.progress = {**(run.progress or {}), "completed": (run.progress or {}).get("total") or 1}
        db.commit()
    finally:
        db.close()
