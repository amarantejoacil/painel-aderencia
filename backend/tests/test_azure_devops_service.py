from unittest.mock import MagicMock, patch

import httpx
import pytest

from app.services.azure_devops import AzureDevOpsService
from app.services.azure_devops_errors import AzureDevOpsAuthError, AzureDevOpsConnectionError


@pytest.fixture
def service() -> AzureDevOpsService:
    return AzureDevOpsService(
        base_url="https://dev.azure.com",
        organization="NucleoIA",
        project="Inteligência Artificial",
        pat="secret-pat",
        work_date_field="Custom.DataReferencia",
        activity_field="Custom.Atividade",
    )


def test_query_task_ids_merges_multiple_projects() -> None:
    service = AzureDevOpsService(
        base_url="https://dev.azure.com",
        organization="NucleoIA",
        projects=["Inteligência Artificial", "Hannah"],
        pat="secret-pat",
        work_date_field="Custom.DataReferencia",
        activity_field="Custom.Atividade",
    )
    response_a = MagicMock()
    response_a.status_code = 200
    response_a.json.return_value = {"workItems": [{"id": 10}]}
    response_b = MagicMock()
    response_b.status_code = 200
    response_b.json.return_value = {"workItems": [{"id": 10}, {"id": 11}]}

    with patch("app.services.azure_devops.httpx.Client") as client_cls:
        client = client_cls.return_value.__enter__.return_value
        client.request.side_effect = [response_a, response_b]
        ids = service.query_task_ids(2026, 9)

    assert ids == [10, 11]
    assert client.request.call_count == 2


def test_query_task_ids_uses_wiql(service: AzureDevOpsService) -> None:
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {"workItems": [{"id": 10}, {"id": 11}]}

    with patch("app.services.azure_devops.httpx.Client") as client_cls:
        client = client_cls.return_value.__enter__.return_value
        client.request.return_value = response
        ids = service.query_task_ids(2026, 8)

    assert ids == [10, 11]
    call_args = client.request.call_args
    assert call_args[0][0] == "POST"
    assert "wiql" in call_args[0][1]
    body = call_args[1]["json"]["query"]
    assert "Custom.DataReferencia" in body
    assert "2026-08-01" in body
    assert "2026-08-31" in body
    assert "Removed" in body


def test_query_task_ids_with_assignee_filter(service: AzureDevOpsService) -> None:
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {"workItems": [{"id": 42}]}

    with patch("app.services.azure_devops.httpx.Client") as client_cls:
        client = client_cls.return_value.__enter__.return_value
        client.request.return_value = response
        ids = service.query_task_ids(
            2026,
            8,
            assignee_literals_by_project={"Inteligência Artificial": ["Ivan Figueiredo Borges"]},
        )

    assert ids == [42]
    body = client.request.call_args[1]["json"]["query"]
    assert "[System.AssignedTo]" in body
    assert "Ivan Figueiredo Borges" in body


def test_test_connection_raises_auth_error(service: AzureDevOpsService) -> None:
    response = MagicMock()
    response.status_code = 401
    response.json.return_value = {}

    with patch("app.services.azure_devops.httpx.Client") as client_cls:
        client = client_cls.return_value.__enter__.return_value
        client.request.return_value = response
        with pytest.raises(AzureDevOpsAuthError):
            service.test_connection()


def test_request_raises_connection_error_on_network_failure(service: AzureDevOpsService) -> None:
    with patch("app.services.azure_devops.httpx.Client") as client_cls:
        client = client_cls.return_value.__enter__.return_value
        client.request.side_effect = httpx.ConnectError("offline", request=MagicMock())
        with pytest.raises(AzureDevOpsConnectionError):
            service._request("GET", "https://example.test")


def test_discover_field_mapping_uses_overrides(service: AzureDevOpsService) -> None:
    mapping = service.discover_field_mapping()
    assert mapping["work_date_field"] == "Custom.DataReferencia"
    assert mapping["activity_field"] == "Custom.Atividade"


def test_resolve_work_date_prefers_data_referencia_over_created_date() -> None:
    service = AzureDevOpsService(
        base_url="https://dev.azure.com",
        organization="NucleoIA",
        project="Inteligência Artificial",
        pat="secret-pat",
        work_date_field="",
        activity_field="",
    )
    catalog = [
        {"name": "Data referência", "referenceName": "Custom.DataReferencia"},
        {"name": "Created Date", "referenceName": "System.CreatedDate"},
    ]
    with patch.object(service, "_load_field_catalog", return_value=catalog):
        assert service.resolve_work_date_field() == "Custom.DataReferencia"


def test_resolve_work_date_ignores_foreign_configured_field() -> None:
    service = AzureDevOpsService(
        base_url="https://dev.azure.com",
        organization="DAPI",
        project="Projeto",
        pat="secret-pat",
        work_date_field="Custom.DataReferencia",
        activity_field="",
    )
    catalog = [
        {"name": "Data Referência", "referenceName": "Custom.DataReferenciaDapi"},
        {"name": "Created Date", "referenceName": "System.CreatedDate"},
    ]
    service._field_catalog = catalog
    assert service.resolve_work_date_field() == "Custom.DataReferenciaDapi"


def test_resolve_work_date_prefers_data_referencia_over_saved_created_date() -> None:
    service = AzureDevOpsService(
        base_url="https://dev.azure.com",
        organization="DAPI",
        project="Projeto",
        pat="secret-pat",
        work_date_field="System.CreatedDate",
        activity_field="",
    )
    catalog = [
        {"name": "Data Referência", "referenceName": "Custom.DataReferencia"},
        {"name": "Created Date", "referenceName": "System.CreatedDate"},
    ]
    with patch.object(service, "_load_field_catalog", return_value=catalog):
        assert service.resolve_work_date_field() == "Custom.DataReferencia"


def test_fetch_work_items_skips_unknown_tjmt_extra_fields(service: AzureDevOpsService) -> None:
    catalog = [
        {"name": "Completed Work", "referenceName": "Microsoft.VSTS.Scheduling.CompletedWork"},
        {"name": "Atividade", "referenceName": "Custom.Atividade"},
    ]
    service._field_catalog = catalog
  # Horasexecutadas not in catalog — must not be requested
    service.work_date_field = "System.CreatedDate"
    response = MagicMock()
    response.status_code = 200
    response.json.return_value = {"value": [{"id": 1, "fields": {}}]}

    with patch("app.services.azure_devops.httpx.Client") as client_cls:
        client = client_cls.return_value.__enter__.return_value
        client.request.return_value = response
        service.fetch_work_items([1])

    url = client.request.call_args[0][1]
    assert "Custom.Horasexecutadas" not in url
    assert "Custom.Atividade" in url or "System.CreatedDate" in url


def test_resolve_work_date_falls_back_to_created_date() -> None:
    service = AzureDevOpsService(
        base_url="https://dev.azure.com",
        organization="DAPI",
        project="Projeto",
        pat="secret-pat",
        work_date_field="",
        activity_field="",
    )
    catalog = [
        {"name": "Created Date", "referenceName": "System.CreatedDate"},
        {"name": "Title", "referenceName": "System.Title"},
    ]
    with patch.object(service, "_load_field_catalog", return_value=catalog):
        assert service.resolve_work_date_field() == "System.CreatedDate"


def test_resolve_work_date_uses_called_date_when_no_custom_reference() -> None:
    from app.services.azure_devops import WORK_DATE_CALLED_DATE_FIELD

    service = AzureDevOpsService(
        base_url="https://dev.azure.com",
        organization="DAPI",
        project="Projeto",
        pat="secret-pat",
        work_date_field="System.CreatedDate",
        activity_field="",
    )
    catalog = [
        {"name": "Called Date", "referenceName": WORK_DATE_CALLED_DATE_FIELD},
        {"name": "Created Date", "referenceName": "System.CreatedDate"},
    ]
    with patch.object(service, "_load_field_catalog", return_value=catalog):
        assert service.resolve_work_date_field() == WORK_DATE_CALLED_DATE_FIELD
