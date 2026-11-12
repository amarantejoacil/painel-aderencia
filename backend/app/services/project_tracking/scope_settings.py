from __future__ import annotations

from app.services.project_tracking.catalog import ProjectScope, _legacy_scope_key


def _scope_ignored(item: ProjectScope, ignored_keys: set[str]) -> bool:
    if item.key in ignored_keys:
        return True
    legacy_from_key: str | None = None
    if item.key.count("::") >= 2:
        legacy_from_key = item.key.split("::", 1)[1]
        if legacy_from_key in ignored_keys:
            return True
    legacy = _legacy_scope_key(item.team_project, item.area_path)
    return legacy in ignored_keys


def filter_scopes(scopes: list[ProjectScope], ignored_keys: set[str]) -> list[ProjectScope]:
    if not ignored_keys:
        return scopes
    return [item for item in scopes if not _scope_ignored(item, ignored_keys)]
