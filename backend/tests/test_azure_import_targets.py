from unittest.mock import MagicMock

import pytest

from app.models import AzureDevOpsConnection
from app.services.azure_devops_errors import AzureDevOpsConfigError
from app.services.azure_import_constants import IMPORT_MODE_ALL_PROJECT, IMPORT_MODE_SELECTED
from app.services.azure_import_targets import resolve_import_targets
from app.services.collaborator_azure_sources import ConnectionImportCollaboratorView


def test_resolve_all_project_returns_no_assignee_filter() -> None:
    db = MagicMock()
    connection = AzureDevOpsConnection(
        id=1,
        base_url="https://azure.example",
        organization="NucleoIA",
        projects=["ProjA"],
        import_collaborator_mode=IMPORT_MODE_ALL_PROJECT,
    )
    result = resolve_import_targets(db, connection)
    assert result.mode == IMPORT_MODE_ALL_PROJECT
    assert result.assignee_literals_by_project is None
    assert result.wiql_queries_count == 0


def test_resolve_selected_requires_validated_links(monkeypatch: pytest.MonkeyPatch) -> None:
    db = MagicMock()
    connection = AzureDevOpsConnection(
        id=2,
        base_url="https://azure.example",
        organization="DAPI",
        projects=["IAA"],
        import_collaborator_mode=IMPORT_MODE_SELECTED,
    )

    monkeypatch.setattr(
        "app.services.azure_import_targets.list_connection_import_collaborators",
        lambda _db, _cid: [
            ConnectionImportCollaboratorView(
                collaborator_id=10,
                collaborator_name="Ivan",
                team_project="IAA",
                azure_unique_name=None,
                azure_wiql_assignee=None,
            )
        ],
    )

    with pytest.raises(AzureDevOpsConfigError, match="valide a identidade"):
        resolve_import_targets(db, connection)


def test_resolve_selected_builds_wiql_map(monkeypatch: pytest.MonkeyPatch) -> None:
    db = MagicMock()
    connection = AzureDevOpsConnection(
        id=2,
        base_url="https://azure.example",
        organization="DAPI",
        projects=["IAA"],
        import_collaborator_mode=IMPORT_MODE_SELECTED,
    )

    monkeypatch.setattr(
        "app.services.azure_import_targets.list_connection_import_collaborators",
        lambda _db, _cid: [
            ConnectionImportCollaboratorView(
                collaborator_id=10,
                collaborator_name="Ivan",
                team_project="IAA",
                azure_unique_name="DOMAIN\\ivan",
                azure_wiql_assignee="Ivan Figueiredo Borges",
            )
        ],
    )

    result = resolve_import_targets(db, connection)
    assert result.assignee_literals_by_project == {"IAA": ["Ivan Figueiredo Borges"]}
    assert result.wiql_queries_count == 1
