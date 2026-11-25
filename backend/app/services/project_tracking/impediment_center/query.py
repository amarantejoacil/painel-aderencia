from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ProjectImpediment, ProjectImpedimentEvent, ProjectImpedimentSyncRun
from app.services.project_tracking.impediment_center.logic import (
    cuiaba_date,
    cuiaba_today,
    days_between,
    matches_period,
    matches_prior,
    situation_matches,
    summarize,
)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat()


def _latest_azure_replies(db: Session, impediment_ids: list[int]) -> dict[int, ProjectImpedimentEvent]:
    if not impediment_ids:
        return {}
    rows = db.scalars(
        select(ProjectImpedimentEvent)
        .where(
            ProjectImpedimentEvent.impediment_id.in_(impediment_ids),
            ProjectImpedimentEvent.kind == "azure_reply",
        )
        .order_by(
            ProjectImpedimentEvent.impediment_id.asc(),
            ProjectImpedimentEvent.created_at.desc(),
            ProjectImpedimentEvent.id.desc(),
        )
    ).all()
    latest: dict[int, ProjectImpedimentEvent] = {}
    for row in rows:
        latest.setdefault(row.impediment_id, row)
    return latest


def _row_view(item: ProjectImpediment, *, azure_reply: ProjectImpedimentEvent | None = None) -> dict:
    return {
        "id": item.id,
        "organization": item.organization,
        "team_project": item.team_project,
        "initiative_label": item.initiative_label,
        "scope_key": item.scope_key,
        "management_status": item.management_status,
        "azure_status": item.azure_status,
        "work_item_id": item.work_item_id,
        "work_item_type": item.work_item_type,
        "work_item_title": item.work_item_title,
        "parent_work_item_id": item.parent_work_item_id,
        "parent_title": item.parent_title,
        "sprint_name": item.sprint_name,
        "current_sprint_name": item.current_sprint_name,
        "sprint_start": item.sprint_start,
        "sprint_finish": item.sprint_finish,
        "current_sprint_start": item.current_sprint_start,
        "current_sprint_finish": item.current_sprint_finish,
        "comment_text": item.comment_text or "",
        "comment_author": item.comment_author,
        "comment_on": cuiaba_date(item.comment_created_at),
        "identified_on": cuiaba_date(item.identified_at),
        "resolved_on": cuiaba_date(item.resolved_at),
        "comment_created_at": _iso(item.comment_created_at),
        "identified_at": _iso(item.identified_at),
        "resolved_at": _iso(item.resolved_at),
        "resolved_by": item.resolved_by,
        "azure_url": item.azure_url,
        "source_kind": item.source_kind,
        "recurrence_suspected": bool(item.recurrence_suspected),
        "evidence_ids": item.evidence_ids or [],
        "latest_observation": item.latest_observation,
        "latest_observation_by": item.latest_observation_by,
        "latest_observation_at": _iso(item.latest_observation_at),
        "area_path": item.area_path,
        "azure_replied": azure_reply is not None,
        "azure_reply_at": _iso(azure_reply.created_at) if azure_reply else None,
        "azure_reply_by": azure_reply.actor if azure_reply else None,
    }


def _matches_search(row: dict, term: str) -> bool:
    sample = term.casefold().strip()
    if not sample:
        return True
    haystack = " ".join(
        [
            str(row.get("work_item_id") or ""),
            str(row.get("work_item_title") or ""),
            str(row.get("comment_text") or ""),
            str(row.get("comment_author") or ""),
            str(row.get("initiative_label") or ""),
        ]
    ).casefold()
    return sample in haystack


def _latest_sync(db: Session, year: int, month: int, organization: str | None) -> ProjectImpedimentSyncRun | None:
    stmt = (
        select(ProjectImpedimentSyncRun)
        .where(ProjectImpedimentSyncRun.year == year, ProjectImpedimentSyncRun.month == month)
        .order_by(ProjectImpedimentSyncRun.created_at.desc())
    )
    if organization and organization not in {"*", "all"}:
        stmt = stmt.where(ProjectImpedimentSyncRun.organization.in_([organization, "*"]))
    return db.scalars(stmt).first()


def _sync_payload(row: ProjectImpedimentSyncRun | None) -> dict | None:
    if row is None:
        return None
    return {
        "id": row.id,
        "status": row.status,
        "created_at": _iso(row.created_at),
        "finished_at": _iso(row.finished_at),
        "organization": row.organization,
        "year": row.year,
        "month": row.month,
        "progress": row.progress,
        "summary": row.summary,
        "error_message": row.error_message,
    }


def _sprints_analyzed(summary: dict | None, scope_key: str) -> int | None:
    if not summary:
        return None
    rows = summary.get("sprint_rows") or []
    if rows:
        selected = [item for item in rows if not scope_key or item.get("scope_key") == scope_key]
        names = {item.get("name") for item in selected if item.get("name")}
        return len(names)
    if scope_key:
        return None
    if summary.get("sprints_analyzed") is None:
        return None
    return int(summary.get("sprints_analyzed") or 0)


def dashboard(
    db: Session,
    *,
    year: int,
    month: int,
    organization: str | None,
    scope_key: str,
    sprint_name: str,
    situation: str,
    search: str,
    prior: bool,
) -> dict:
    stmt = select(ProjectImpediment)
    if organization and organization not in {"*", "all"}:
        stmt = stmt.where(ProjectImpediment.organization == organization)
    persisted = list(db.scalars(stmt).all())
    reply_map = _latest_azure_replies(db, [row.id for row in persisted])
    items = [_row_view(row, azure_reply=reply_map.get(row.id)) for row in persisted]
    if prior:
        period_rows = [row for row in items if matches_prior(row, year, month)]
    else:
        period_rows = [row for row in items if matches_period(row, year, month)]
    projects = sorted(
        {row["scope_key"]: {"scope_key": row["scope_key"], "label": row["initiative_label"]} for row in period_rows}.values(),
        key=lambda item: item["label"].casefold(),
    )
    sprints = sorted(
        {
            name
            for row in period_rows
            for name in (row.get("sprint_name"), row.get("current_sprint_name"))
            if name
        }
    )
    filtered = period_rows
    if scope_key:
        filtered = [row for row in filtered if row["scope_key"] == scope_key]
    if sprint_name:
        filtered = [
            row
            for row in filtered
            if row.get("sprint_name") == sprint_name or row.get("current_sprint_name") == sprint_name
        ]
    if search.strip():
        filtered = [row for row in filtered if _matches_search(row, search)]
    today = cuiaba_today()
    for_metrics = [row for row in filtered if row.get("management_status") != "discarded"]
    metrics = summarize(for_metrics, today=today)
    listed = [row for row in filtered if situation_matches(row["management_status"], situation)]
    rank = {"pending": 0, "tracking": 1, "resolved": 2, "discarded": 3}

    def sort_key(row: dict) -> tuple:
        opened = days_between(row.get("comment_on") or row.get("identified_on"), today) or 0
        return (rank.get(row["management_status"], 9), -opened, str(row.get("comment_created_at") or ""))

    listed.sort(key=sort_key)
    cards = []
    for row in listed:
        opened = days_between(row.get("comment_on") or row.get("identified_on"), today)
        cards.append(
            {
                **{key: value for key, value in row.items() if not isinstance(value, date)},
                "days_open": opened if row["management_status"] not in {"resolved", "discarded"} else None,
            }
        )
    sync = _latest_sync(db, year, month, organization)
    return {
        "year": year,
        "month": month,
        "prior": prior,
        "situation": situation,
        "indicators": {
            "total": metrics["total"],
            "pending": metrics["pending"],
            "tracking": metrics["tracking"],
            "resolved": metrics["resolved"],
            "impacted_projects": metrics["impacted_projects"],
        },
        "by_project": metrics["by_project"],
        "follow_up": {
            "avg_resolution_days": metrics["avg_resolution_days"],
            "oldest_open_days": metrics["oldest_open_days"],
            "sprints_analyzed": _sprints_analyzed(sync.summary if sync else None, scope_key),
            "work_items_with_impediment": metrics["work_items_with_impediment"],
        },
        "options": {"projects": projects, "sprints": sprints},
        "total_found": len(cards),
        "items": cards,
        "sync": _sync_payload(sync),
    }
