from __future__ import annotations

from fastapi import Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.azure_organization_filter import parse_azure_organizations_query


def azure_organizations_dependency(
    azure_organizations: list[str] | None = Query(
        default=None,
        description="Filtrar por coleção Azure (ex.: NucleoIA, DAPI). Omitir ou 'all' = todas.",
    ),
) -> set[str] | None:
    return parse_azure_organizations_query(azure_organizations)


def project_organization_dependency(
    organization: str | None = Query(
        default=None,
        description="Coleção Azure DevOps (ex.: NucleoIA, DAPI). Padrão: conexão primária.",
    ),
    db: Session = Depends(get_db),
) -> str:
    if organization and organization.strip():
        return organization.strip()
    from app.services.azure_devops_connections import get_primary_connection
    from app.services.azure_devops_config import get_settings_row

    primary = get_primary_connection(db)
    if primary is not None and primary.organization.strip():
        return primary.organization.strip()
    row = get_settings_row(db)
    if row and (row.organization or "").strip():
        return row.organization.strip()
    raise HTTPException(status_code=422, detail="Informe a coleção Azure DevOps (organization).")
