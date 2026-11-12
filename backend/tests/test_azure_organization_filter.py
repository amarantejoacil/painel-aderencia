from app.services.azure_organization_filter import (
    activity_matches_organization,
    parse_azure_organizations_query,
)


def test_parse_all_returns_none() -> None:
    assert parse_azure_organizations_query(None) is None
    assert parse_azure_organizations_query([]) is None
    assert parse_azure_organizations_query(["all"]) is None
    assert parse_azure_organizations_query("all") is None


def test_parse_single_organization() -> None:
    assert parse_azure_organizations_query(["DAPI"]) == {"DAPI"}
    assert parse_azure_organizations_query("NucleoIA,DAPI") == {"NucleoIA", "DAPI"}


def test_legacy_null_counts_as_nucleoia() -> None:
    selected = {"NucleoIA"}
    assert activity_matches_organization(None, selected) is True
    assert activity_matches_organization("NucleoIA", selected) is True
    assert activity_matches_organization("DAPI", selected) is False


def test_dapi_only() -> None:
    selected = {"DAPI"}
    assert activity_matches_organization("DAPI", selected) is True
    assert activity_matches_organization(None, selected) is False
