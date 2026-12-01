from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ProjectImpediment, ProjectImpedimentEvent, ProjectImpedimentSyncRun
from app.services.project_tracking.dates import month_bounds, periods_intersect
from app.services.project_tracking.impediment_center.logic import (
    cuiaba_date,
    cuiaba_today,
    days_between,
    matches_prior,
    summarize,
)
from app.services.project_tracking.impediment_center.query import _latest_azure_replies, _latest_sync, _row_view
from app.services.project_tracking.sprint_analytics import decode_sprint_key

SituationFilter = Literal["all", "open", "resolved"]

DAPI_FIELD_NOTICE = (
    "TF51535: Cannot find field Custom.TemouTeveimpedimentoUS "
    "(coleção DAPI, projeto Inteligência Artificial e Automação - IAA)."
)


@dataclass
class ReportRequest:
    year: int
    month: int
    sprint_keys: list[str]
    organization: str | None = None
    situation: SituationFilter = "all"
    include_azure_comments: bool = True
    include_management_notes: bool = True
    include_prior_pending: bool = False
    include_ai_analysis: bool = True


@dataclass
class ReportContext:
    request: ReportRequest
    generated_at: datetime
    last_sync_at: datetime | None
    sync_status: str | None
    collections: list[str]
    limitations: list[str]
    sprint_meta: list[dict[str, Any]]
    main_rows: list[dict[str, Any]]
    prior_rows: list[dict[str, Any]]
    metrics: dict[str, Any]
    attention: dict[str, Any]
    params: dict[str, Any]
    ai_analysis: Any | None = None
    ai_error: str | None = None


def _situation_filter(status: str, situation: SituationFilter) -> bool:
    if status == "discarded":
        return False
    if situation == "all":
        return True
    if situation == "open":
        return status in {"pending", "tracking"}
    return status == "resolved"


def impediment_matches_sprint(row: ProjectImpediment, sprint_key: str) -> bool:
    try:
        team_project, path = decode_sprint_key(sprint_key)
    except (ValueError, UnicodeDecodeError):
        return False
    if row.team_project != team_project:
        return False
    sprint_path = (row.sprint_path or "").strip()
    current_path = (row.current_sprint_path or "").strip()
    return path in {sprint_path, current_path}


def _sprint_organization(sprint_key: str, sprint_index: dict[str, dict[str, Any]]) -> str | None:
    meta = sprint_index.get(sprint_key)
    if meta:
        return str(meta.get("organization") or "").strip() or None
    return None


def _devolutiva(db: Session, impediment_id: int) -> str | None:
    rows = db.scalars(
        select(ProjectImpedimentEvent)
        .where(
            ProjectImpedimentEvent.impediment_id == impediment_id,
            ProjectImpedimentEvent.kind == "azure_reply",
        )
        .order_by(ProjectImpedimentEvent.created_at.desc(), ProjectImpedimentEvent.id.desc())
    ).all()
    if not rows:
        return None
    text = (rows[0].message or "").strip()
    return text or None


def _build_detail_row(
    db: Session,
    row: ProjectImpediment,
    *,
    sprint_key: str,
    sprint_label: str,
    azure_reply: ProjectImpedimentEvent | None,
    request: ReportRequest,
    today: date,
) -> dict[str, Any]:
    base = _row_view(row, azure_reply=azure_reply)
    opened = base.get("comment_on") or base.get("identified_on")
    days_open = (
        days_between(opened, today) if base.get("management_status") not in {"resolved", "discarded"} else None
    )
    detail = {
        **base,
        "stable_key": row.stable_key,
        "sprint_key": sprint_key,
        "sprint_label": sprint_label,
        "days_open": days_open,
        "devolutiva": _devolutiva(db, row.id) if request.include_management_notes else None,
    }
    if not request.include_azure_comments:
        detail["comment_text"] = ""
    if not request.include_management_notes:
        detail["latest_observation"] = None
        detail["latest_observation_by"] = None
        detail["latest_observation_at"] = None
        detail["devolutiva"] = None
    return detail


def _scope_keys_from_sprints(sprint_meta: list[dict[str, Any]], sprint_keys: list[str]) -> set[str]:
    keys = set(sprint_keys)
    return {str(item.get("scope_key") or "") for item in sprint_meta if str(item.get("sprint_key") or "") in keys}


def _collect_sync_limitations(
    db: Session,
    *,
    year: int,
    month: int,
    organizations: set[str],
) -> tuple[list[str], datetime | None, str | None]:
    limitations: list[str] = []
    latest_at: datetime | None = None
    latest_status: str | None = None
    for org in sorted(organizations):
        sync = _latest_sync(db, year, month, org)
        if sync is None:
            continue
        if latest_at is None or (sync.finished_at or sync.created_at) > latest_at:
            latest_at = sync.finished_at or sync.created_at
            latest_status = sync.status
        summary = sync.summary or {}
        for note in summary.get("notes") or []:
            text = str(note).strip()
            if text and text not in limitations:
                limitations.append(text)
        for failure in summary.get("failures") or summary.get("projects_failed") or []:
            message = str(failure.get("message") or "").strip()
            label = str(failure.get("label") or "").strip()
            joined = f"{label}: {message}" if label else message
            if joined and joined not in limitations:
                limitations.append(joined)
        if sync.status == "partial":
            limitations.append(f"Sincronização parcial registrada para {org} em {month:02d}/{year}.")
        if sync.error_message:
            limitations.append(str(sync.error_message).strip())
    if "DAPI" in {item.casefold() for item in organizations}:
        if not any(DAPI_FIELD_NOTICE.casefold() in item.casefold() for item in limitations):
            limitations.append(DAPI_FIELD_NOTICE)
    return limitations, latest_at, latest_status


def build_report_context(
    db: Session,
    request: ReportRequest,
    *,
    sprint_meta: list[dict[str, Any]],
) -> ReportContext:
    if not request.sprint_keys:
        raise ValueError("Selecione ao menos uma sprint.")

    sprint_index = {str(item["sprint_key"]): item for item in sprint_meta if item.get("sprint_key")}
    collections = sorted(
        {
            str(item.get("organization") or "").strip()
            for item in sprint_meta
            if str(item.get("sprint_key") or "") in set(request.sprint_keys) and item.get("organization")
        }
    )
    organizations = set(collections)
    limitations, last_sync_at, sync_status = _collect_sync_limitations(
        db, year=request.year, month=request.month, organizations=organizations
    )

    all_rows = list(db.scalars(select(ProjectImpediment)).all())
    reply_map = _latest_azure_replies(db, [row.id for row in all_rows])
    today = cuiaba_today()
    scope_keys = _scope_keys_from_sprints(sprint_meta, request.sprint_keys)

    selected_order = list(dict.fromkeys(request.sprint_keys))
    assigned: dict[str, list[dict[str, Any]]] = {key: [] for key in selected_order}
    seen_stable: set[str] = set()

    rank = {"pending": 0, "tracking": 1, "resolved": 2, "discarded": 9}

    def sort_impediments(rows: list[ProjectImpediment]) -> list[ProjectImpediment]:
        def key(row: ProjectImpediment) -> tuple:
            opened = cuiaba_date(row.comment_created_at) or cuiaba_date(row.identified_at)
            age = days_between(opened, today) or 0
            return (rank.get(row.management_status, 9), -age, row.identified_at.isoformat() if row.identified_at else "")

        return sorted(rows, key=key)

    candidates = sort_impediments(all_rows)
    for impediment in candidates:
        if impediment.stable_key in seen_stable:
            continue
        if request.organization and impediment.organization != request.organization:
            continue
        if not _situation_filter(impediment.management_status, request.situation):
            continue
        for sprint_key in selected_order:
            if not impediment_matches_sprint(impediment, sprint_key):
                continue
            org = _sprint_organization(sprint_key, sprint_index)
            if org and impediment.organization != org:
                continue
            meta = sprint_index.get(sprint_key) or {}
            detail = _build_detail_row(
                db,
                impediment,
                sprint_key=sprint_key,
                sprint_label=str(meta.get("name") or impediment.sprint_name or "Sprint"),
                azure_reply=reply_map.get(impediment.id),
                request=request,
                today=today,
            )
            assigned[sprint_key].append(detail)
            seen_stable.add(impediment.stable_key)
            break

    main_rows: list[dict[str, Any]] = []
    for sprint_key in selected_order:
        main_rows.extend(assigned.get(sprint_key) or [])

    prior_rows: list[dict[str, Any]] = []
    if request.include_prior_pending:
        prior_candidates = sort_impediments(all_rows)
        for impediment in prior_candidates:
            if impediment.stable_key in seen_stable:
                continue
            if request.organization and impediment.organization != request.organization:
                continue
            if impediment.scope_key not in scope_keys:
                continue
            view = _row_view(impediment, azure_reply=reply_map.get(impediment.id))
            if not matches_prior(view, request.year, request.month):
                continue
            if impediment.management_status not in {"pending", "tracking"}:
                continue
            detail = _build_detail_row(
                db,
                impediment,
                sprint_key="",
                sprint_label=impediment.sprint_name or "—",
                azure_reply=reply_map.get(impediment.id),
                request=request,
                today=today,
            )
            prior_rows.append(detail)
            seen_stable.add(impediment.stable_key)

    metrics_input = [
        row
        for row in main_rows
        if row.get("management_status") != "discarded"
    ]
    metrics = summarize(metrics_input, today=today)
    metrics["sprints_selected"] = len(selected_order)
    metrics["sprint_names"] = [
        str((sprint_index.get(key) or {}).get("name") or key) for key in selected_order
    ]

    by_project_map: dict[str, dict[str, Any]] = {}
    for row in metrics_input:
        label = str(row.get("initiative_label") or "Projeto")
        scope = str(row.get("scope_key") or label)
        bucket = by_project_map.setdefault(
            scope,
            {"label": label, "scope_key": scope, "pending": 0, "tracking": 0, "resolved": 0, "total": 0},
        )
        status = row.get("management_status")
        if status in bucket:
            bucket[status] += 1
            bucket["total"] += 1

    open_rows = [row for row in metrics_input if row.get("management_status") in {"pending", "tracking"}]
    without_reply = [
        row
        for row in open_rows
        if not row.get("devolutiva") and not row.get("azure_replied")
    ]
    oldest = None
    for row in open_rows:
        opened = row.get("comment_on") or row.get("identified_on")
        age = days_between(opened, today)
        if age is None:
            continue
        if oldest is None or age > oldest["days"]:
            oldest = {"days": age, "work_item_id": row.get("work_item_id"), "title": row.get("work_item_title")}

    project_totals = sorted(by_project_map.values(), key=lambda item: (-(item["pending"] + item["tracking"]), item["label"]))
    attention = {
        "projects_most_open": project_totals[:5],
        "oldest_open": oldest,
        "without_devolutiva": without_reply[:20],
        "tracking_count": metrics.get("tracking") or 0,
        "evidence_dependency_rows": [
            row
            for row in open_rows
            if row.get("source_kind") == "field" or "depend" in (row.get("comment_text") or "").casefold()
        ][:15],
    }

    selected_meta = [sprint_index[key] for key in selected_order if key in sprint_index]
    params = {
        "year": request.year,
        "month": request.month,
        "organization": request.organization,
        "situation": request.situation,
        "include_azure_comments": request.include_azure_comments,
        "include_management_notes": request.include_management_notes,
        "include_prior_pending": request.include_prior_pending,
        "sprint_keys": selected_order,
        "sprints": selected_meta,
    }

    return ReportContext(
        request=request,
        generated_at=datetime.now(timezone.utc).replace(tzinfo=None),
        last_sync_at=last_sync_at,
        sync_status=sync_status,
        collections=collections,
        limitations=limitations,
        sprint_meta=selected_meta,
        main_rows=main_rows,
        prior_rows=prior_rows,
        metrics=metrics,
        attention=attention,
        params=params,
    )


def count_report_impediments(
    db: Session,
    request: ReportRequest,
    *,
    sprint_meta: list[dict[str, Any]],
) -> int:
    try:
        context = build_report_context(db, request, sprint_meta=sprint_meta)
    except ValueError:
        return 0
    total = len(context.main_rows)
    if request.include_prior_pending:
        total += len(context.prior_rows)
    return total


def sprint_overlaps_month(start: date | None, finish: date | None, year: int, month: int) -> bool:
    if start is None or finish is None:
        return False
    month_start, month_end = month_bounds(year, month)
    return periods_intersect(start, finish, month_start, month_end)


def default_sprint_selection(sprints: list[dict[str, Any]], year: int, month: int) -> list[str]:
    selected: list[str] = []
    overlapping: list[str] = []
    for item in sprints:
        key = str(item.get("sprint_key") or "")
        if not key:
            continue
        start = date.fromisoformat(str(item["start_date"])) if item.get("start_date") else None
        finish = date.fromisoformat(str(item["finish_date"])) if item.get("finish_date") else None
        if not sprint_overlaps_month(start, finish, year, month):
            continue
        overlapping.append(key)
        if item.get("status") == "active":
            selected.append(key)
    if selected:
        return selected
    return overlapping