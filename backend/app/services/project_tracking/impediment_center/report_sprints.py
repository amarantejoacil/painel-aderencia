from __future__ import annotations

from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ProjectImpediment
from app.services.azure_devops_config import is_configured
from app.services.azure_devops_connections import build_service_for_organization, list_connections
from app.services.project_tracking.facade import load_scopes
from app.services.project_tracking.impediment_center.logic import initiative_scopes
from app.services.project_tracking.impediment_center.report_builder import impediment_matches_sprint
from app.services.project_tracking.sprint_analytics import sprint_row_from_iteration
from app.services.project_tracking.azure_wit import DatedIteration, list_dated_iterations
from app.services.project_tracking.dates import parse_azure_calendar_date, sprint_status
from app.services.project_tracking.sprint_scope import sprint_matches_area


def _impediment_counts(db: Session) -> dict[str, int]:
    counts: dict[str, int] = defaultdict(int)
    for row in db.scalars(select(ProjectImpediment)).all():
        for path, name, start, finish in (
            (row.sprint_path, row.sprint_name, row.sprint_start, row.sprint_finish),
            (row.current_sprint_path, row.current_sprint_name, row.current_sprint_start, row.current_sprint_finish),
        ):
            if not path or not row.team_project:
                continue
            import base64

            raw = f"{row.team_project}\n{path}".encode("utf-8")
            sprint_key = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
            counts[f"{row.organization}::{sprint_key}"] += 1
    return counts


def _sprint_from_impediment(row: ProjectImpediment, *, current: bool) -> dict | None:
    if current:
        path = row.current_sprint_path
        name = row.current_sprint_name
        start = row.current_sprint_start
        finish = row.current_sprint_finish
    else:
        path = row.sprint_path
        name = row.sprint_name
        start = row.sprint_start
        finish = row.sprint_finish
    if not path or not name or start is None or finish is None:
        return None
    import base64

    raw = f"{row.team_project}\n{path}".encode("utf-8")
    sprint_key = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return {
        "sprint_key": sprint_key,
        "organization": row.organization,
        "scope_key": row.scope_key,
        "initiative_label": row.initiative_label,
        "team_project": row.team_project,
        "name": name,
        "start_date": start.isoformat(),
        "finish_date": finish.isoformat(),
        "status": sprint_status(start, finish),
    }


def list_report_sprints(
    db: Session,
    *,
    year: int,
    month: int,
    organization: str | None = None,
    scope_key: str | None = None,
) -> list[dict]:
    """Lista sprints para o modal (Azure quando possível, fallback no banco)."""
    counts = _impediment_counts(db)
    merged: dict[str, dict] = {}

    for row in db.scalars(select(ProjectImpediment)):
        if organization and organization not in {"*", "all"} and row.organization != organization:
            continue
        if scope_key and row.scope_key != scope_key:
            continue
        for current in (False, True):
            item = _sprint_from_impediment(row, current=current)
            if item:
                merged[item["sprint_key"]] = item

    if is_configured(db):
        connections = list_connections(db)
        targets = [item.organization for item in connections if item.sync_enabled]
        if organization and organization not in {"*", "all"}:
            targets = [organization]
        for org in targets:
            try:
                service = build_service_for_organization(db, org)
                scopes = initiative_scopes(load_scopes(db, service, organization=org))
            except Exception:
                continue
            for scope in scopes:
                if scope_key and scope.key != scope_key:
                    continue
                try:
                    raw = list_dated_iterations(service, scope.team_project)
                except Exception:
                    continue
                for iteration in raw:
                    start = parse_azure_calendar_date(iteration.start)
                    finish = parse_azure_calendar_date(iteration.finish)
                    if start is None or finish is None:
                        continue
                    sprint = DatedIteration(
                        team_project=scope.team_project,
                        path=iteration.path,
                        name=iteration.name,
                        start=iteration.start,
                        finish=iteration.finish,
                    )
                    if scope.area_path and not sprint_matches_area(
                        sprint_path=sprint.path,
                        team_project=scope.team_project,
                        area_path=scope.area_path,
                    ):
                        continue
                    base = sprint_row_from_iteration(sprint)
                    if not base:
                        continue
                    key = str(base["sprint_key"])
                    merged[key] = {
                        "sprint_key": key,
                        "organization": org,
                        "scope_key": scope.key,
                        "initiative_label": scope.label,
                        "team_project": scope.team_project,
                        "name": base["name"],
                        "start_date": base["start_date"],
                        "finish_date": base["finish_date"],
                        "status": base["status"],
                    }

    rows = list(merged.values())
    for item in rows:
        count_key = f"{item['organization']}::{item['sprint_key']}"
        item["impediment_count"] = counts.get(count_key, 0)
        if item["impediment_count"] == 0:
            for imp in db.scalars(select(ProjectImpediment).where(ProjectImpediment.organization == item["organization"])):
                if impediment_matches_sprint(imp, item["sprint_key"]):
                    item["impediment_count"] += 1

    rows.sort(
        key=lambda item: (
            str(item.get("initiative_label") or "").casefold(),
            item.get("start_date") or "",
            item.get("name") or "",
        )
    )
    return rows