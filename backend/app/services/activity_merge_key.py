from __future__ import annotations


def activity_merge_key(
    task_id: str,
    *,
    azure_organization: str | None = None,
    azure_team_project: str | None = None,
) -> str:
    org = (azure_organization or "").strip()
    project = (azure_team_project or "").strip()
    tid = str(task_id).strip()
    if org and project:
        return f"{org}::{project}::{tid}"
    return tid
