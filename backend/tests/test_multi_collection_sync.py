from unittest.mock import MagicMock, patch

from app.models import AzureDevOpsConnection
from app.services.azure_devops_errors import AzureDevOpsConnectionError
from app.services.azure_import_constants import IMPORT_MODE_ALL_PROJECT, IMPORT_MODE_SELECTED
from app.services.azure_import_targets import ImportTargetResolution
from app.services.azure_multi_collection_sync import sync_collections_for_period


@patch("app.services.azure_multi_collection_sync.resolve_import_targets")
@patch("app.services.azure_multi_collection_sync.filter_by_collaborator_sources")
@patch("app.services.azure_multi_collection_sync.fetch_and_map_period")
@patch("app.services.azure_multi_collection_sync.build_service_for_connection")
@patch("app.services.azure_multi_collection_sync.list_active_for_sync")
def test_dapi_failure_does_not_block_nucleoia(
    mock_list_active,
    mock_build,
    mock_fetch,
    mock_filter,
    mock_resolve,
) -> None:
    nucleo = AzureDevOpsConnection(
        id=1,
        base_url="https://azure.test",
        organization="NucleoIA",
        projects=["Hannah"],
        project="Hannah",
        sync_enabled=True,
        is_primary=True,
    )
    dapi = AzureDevOpsConnection(
        id=2,
        base_url="https://azure.test",
        organization="DAPI",
        projects=["Projeto IA"],
        project="Projeto IA",
        sync_enabled=True,
        is_primary=False,
    )
    mock_list_active.return_value = [nucleo, dapi]
    mock_resolve.side_effect = [
        ImportTargetResolution(mode=IMPORT_MODE_ALL_PROJECT),
        ImportTargetResolution(mode=IMPORT_MODE_SELECTED),
    ]
    mock_build.side_effect = [MagicMock(), AzureDevOpsConnectionError("DAPI indisponível")]
    mock_fetch.return_value = ([], [], 0, {})
    mock_filter.return_value = ([], [])

    db = MagicMock()
    result = sync_collections_for_period(db, year=2026, month=10)
    assert len(result.collections) == 2
    assert result.collections[0].ok is True
    assert result.collections[1].ok is False
    assert result.collections[1].errors


@patch("app.services.azure_multi_collection_sync.resolve_import_targets")
@patch("app.services.azure_multi_collection_sync.filter_by_collaborator_sources")
@patch("app.services.azure_multi_collection_sync.fetch_and_map_period")
@patch("app.services.azure_multi_collection_sync.build_service_for_connection")
@patch("app.services.azure_multi_collection_sync.list_active_for_sync")
def test_selected_mode_passes_assignee_literals_to_fetch(
    mock_list_active,
    mock_build,
    mock_fetch,
    mock_filter,
    mock_resolve,
) -> None:
    dapi = AzureDevOpsConnection(
        id=2,
        base_url="https://azure.test",
        organization="DAPI",
        projects=["IAA"],
        project="IAA",
        sync_enabled=True,
        import_collaborator_mode=IMPORT_MODE_SELECTED,
    )
    mock_list_active.return_value = [dapi]
    mock_resolve.return_value = ImportTargetResolution(
        mode=IMPORT_MODE_SELECTED,
        assignee_literals_by_project={"IAA": ["Ivan Figueiredo Borges"]},
        wiql_queries_count=1,
    )
    mock_build.return_value = MagicMock()
    mock_fetch.return_value = ([], [], 3, {})
    mock_filter.return_value = ([], [])

    db = MagicMock()
    result = sync_collections_for_period(db, year=2026, month=10)

    assert result.collections[0].ok is True
    assert result.collections[0].wiql_queries_count == 1
    mock_fetch.assert_called_once()
    assert mock_fetch.call_args.kwargs["assignee_literals_by_project"] == {
        "IAA": ["Ivan Figueiredo Borges"]
    }
