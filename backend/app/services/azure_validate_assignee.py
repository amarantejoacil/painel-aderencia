from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Collaborator, CollaboratorAzureSource
from app.services.azure_assignee_identity import (
    pick_unique_identity_match,
    wiql_literal_from_identity,
)
from app.services.azure_devops import AzureDevOpsService
from app.services.azure_devops_errors import AzureDevOpsConfigError


def validate_and_persist_assignee(
    db: Session,
    *,
    service: AzureDevOpsService,
    connection_id: int,
    collaborator_id: int,
    team_project: str,
) -> dict[str, str]:
    collaborator = db.get(Collaborator, collaborator_id)
    if collaborator is None:
        raise AzureDevOpsConfigError("Colaborador não encontrado.")

    project = team_project.strip()
    if not project:
        raise AzureDevOpsConfigError("Informe o projeto Azure.")

    people = service.search_identities(collaborator.name)
    link = db.scalars(
        select(CollaboratorAzureSource)
        .where(
            CollaboratorAzureSource.connection_id == connection_id,
            CollaboratorAzureSource.collaborator_id == collaborator_id,
            CollaboratorAzureSource.team_project == project,
        )
        .limit(1)
    ).first()
    existing_unique = link.azure_unique_name if link else None

    identity = pick_unique_identity_match(
        people,
        panel_name=collaborator.name,
        existing_unique_name=existing_unique,
    )
    unique_name = (identity.get("unique_name") or "").strip()
    if not unique_name:
        raise AzureDevOpsConfigError(
            f"Identidade Azure de «{collaborator.name}» sem uniqueName — não é possível importar com segurança."
        )
    wiql_literal = wiql_literal_from_identity(identity)
    display_name = (identity.get("display_name") or wiql_literal).strip()

    if link is None:
        link = CollaboratorAzureSource(
            collaborator_id=collaborator_id,
            connection_id=connection_id,
            team_project=project,
        )
        db.add(link)
    link.azure_unique_name = unique_name
    link.azure_wiql_assignee = wiql_literal
    db.commit()

    return {
        "display_name": display_name,
        "unique_name": unique_name,
        "wiql_literal": wiql_literal,
    }
