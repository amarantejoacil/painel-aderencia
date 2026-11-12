import pytest

from app.services.azure_assignee_identity import pick_unique_identity_match
from app.services.azure_devops_errors import AzureDevOpsConfigError


def test_pick_unique_identity_by_display_name() -> None:
    people = [
        {"display_name": "Ivan Figueiredo Borges", "unique_name": "DOMAIN\\ivan"},
        {"display_name": "Outra Pessoa", "unique_name": "DOMAIN\\other"},
    ]
    match = pick_unique_identity_match(people, panel_name="Ivan Figueiredo Borges")
    assert match["unique_name"] == "DOMAIN\\ivan"


def test_pick_unique_identity_ambiguous_raises() -> None:
    people = [
        {"display_name": "Ivan A", "unique_name": "a"},
        {"display_name": "Ivan B", "unique_name": "b"},
    ]
    with pytest.raises(AzureDevOpsConfigError, match="Várias identidades"):
        pick_unique_identity_match(people, panel_name="Ivan Silva")


def test_pick_unique_identity_none_raises() -> None:
    with pytest.raises(AzureDevOpsConfigError, match="Nenhuma identidade"):
        pick_unique_identity_match([], panel_name="Ivan")
