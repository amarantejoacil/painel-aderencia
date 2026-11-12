from __future__ import annotations

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from app.models import AzureDevOpsConnection
from app.services.azure_devops_connections import resolve_connection_projects
from app.services.azure_devops_errors import AzureDevOpsConfigError
from app.services.azure_import_constants import IMPORT_MODE_ALL_PROJECT, IMPORT_MODE_SELECTED, VALID_IMPORT_MODES
from app.services.collaborator_azure_sources import list_connection_import_collaborators


@dataclass(frozen=True)
class ImportAssigneeTarget:
    team_project: str
    collaborator_id: int
    collaborator_name: str
    azure_unique_name: str | None
    wiql_assignee_literal: str


@dataclass
class ImportTargetResolution:
    mode: str
    assignee_literals_by_project: dict[str, list[str]] | None = None
    targets: list[ImportAssigneeTarget] = field(default_factory=list)
    wiql_queries_count: int = 0


def normalize_import_mode(raw: str | None) -> str:
    mode = (raw or IMPORT_MODE_ALL_PROJECT).strip()
    if mode not in VALID_IMPORT_MODES:
        raise AzureDevOpsConfigError(f"Modo de importação inválido: {mode}")
    return mode


def resolve_import_targets(db: Session, connection: AzureDevOpsConnection) -> ImportTargetResolution:
    mode = normalize_import_mode(connection.import_collaborator_mode)
    projects = set(resolve_connection_projects(connection))

    if mode == IMPORT_MODE_ALL_PROJECT:
        return ImportTargetResolution(mode=mode, assignee_literals_by_project=None)

    links = list_connection_import_collaborators(db, connection.id)
    if not links:
        raise AzureDevOpsConfigError(
            f"Coleção {connection.organization}: selecione ao menos um colaborador para importação."
        )

    targets: list[ImportAssigneeTarget] = []
    by_project: dict[str, list[str]] = {}

    for link in links:
        project = link.team_project.strip()
        if project not in projects:
            raise AzureDevOpsConfigError(
                f"Coleção {connection.organization}: projeto «{project}» não está entre os projetos sincronizados."
            )
        unique = (link.azure_unique_name or "").strip()
        wiql = (link.azure_wiql_assignee or "").strip()
        if not unique or not wiql:
            raise AzureDevOpsConfigError(
                f"Coleção {connection.organization}: valide a identidade Azure de "
                f"«{link.collaborator_name}» no projeto «{project}» antes de importar."
            )
        targets.append(
            ImportAssigneeTarget(
                team_project=project,
                collaborator_id=link.collaborator_id,
                collaborator_name=link.collaborator_name,
                azure_unique_name=unique,
                wiql_assignee_literal=wiql,
            )
        )
        literals = by_project.setdefault(project, [])
        if wiql not in literals:
            literals.append(wiql)

    query_count = sum(len(literals) for literals in by_project.values())
    return ImportTargetResolution(
        mode=mode,
        assignee_literals_by_project=by_project,
        targets=targets,
        wiql_queries_count=query_count,
    )
