from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models import Activity

LEGACY_DEFAULT_ORGANIZATION = "NucleoIA"


def organization_key(organization: str | None) -> str:
    return (organization or "").strip().casefold()


def effective_organization(organization: str | None) -> str:
    text = (organization or "").strip()
    return text or LEGACY_DEFAULT_ORGANIZATION


def parse_azure_organizations_query(
    values: str | list[str] | None,
) -> set[str] | None:
    """None = todas as coleções; conjunto não vazio = filtrar por essas organizações."""
    if values is None:
        return None
    if isinstance(values, str):
        parts = [segment.strip() for segment in values.split(",") if segment.strip()]
    else:
        parts = [str(item).strip() for item in values if str(item).strip()]
    if not parts:
        return None
    if any(part.casefold() == "all" for part in parts):
        return None
    selected: set[str] = set()
    for part in parts:
        selected.add(part)
    return selected


def activity_matches_organization(
    organization: str | None,
    selected: set[str] | None,
) -> bool:
    if not selected:
        return True
    effective = effective_organization(organization)
    selected_keys = {organization_key(item) for item in selected}
    return organization_key(effective) in selected_keys


def activity_row_matches_organization(row: Activity, selected: set[str] | None) -> bool:
    return activity_matches_organization(row.azure_organization, selected)
