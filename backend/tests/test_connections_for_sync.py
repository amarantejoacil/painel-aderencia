from unittest.mock import MagicMock, patch

import pytest

from app.models import AzureDevOpsConnection
from app.services.azure_devops_errors import AzureDevOpsConfigError
from app.services.azure_multi_collection_sync import connections_for_sync


@patch("app.services.azure_multi_collection_sync.list_active_for_sync")
def test_connections_for_sync_all_when_empty_ids(mock_active) -> None:
    conn = AzureDevOpsConnection(
        id=1,
        base_url="https://azure.test",
        organization="NucleoIA",
        projects=["A"],
        sync_enabled=True,
    )
    mock_active.return_value = [conn]
    db = MagicMock()
    result = connections_for_sync(db, [])
    assert result == [conn]


@patch("app.services.azure_multi_collection_sync.list_active_for_sync")
def test_connections_for_sync_filters_by_id(mock_active) -> None:
    a = AzureDevOpsConnection(
        id=1,
        base_url="https://azure.test",
        organization="NucleoIA",
        projects=["A"],
        sync_enabled=True,
    )
    b = AzureDevOpsConnection(
        id=2,
        base_url="https://azure.test",
        organization="DAPI",
        projects=["B"],
        sync_enabled=True,
    )
    mock_active.return_value = [a, b]
    db = MagicMock()
    result = connections_for_sync(db, [2])
    assert len(result) == 1
    assert result[0].organization == "DAPI"


@patch("app.services.azure_multi_collection_sync.list_active_for_sync")
def test_connections_for_sync_rejects_unknown_id(mock_active) -> None:
    mock_active.return_value = []
    db = MagicMock()
    with pytest.raises(AzureDevOpsConfigError, match="inválida"):
        connections_for_sync(db, [99])
