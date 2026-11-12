from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock

from app.models import Collaborator, CollaboratorAzureSource
from app.services.activity_normalization import NormalizedActivity
from app.services.azure_import_constants import IMPORT_MODE_ALL_PROJECT, IMPORT_MODE_SELECTED
from app.services.collaborator_azure_sources import (
    _assignee_matches_link,
    filter_by_collaborator_sources,
)


def test_assignee_matches_by_azure_name() -> None:
    collab = Collaborator(
        id=1,
        name="Ivan",
        azure_name="Ivan Figueiredo Borges",
        start_date=date(2026, 1, 1),
        daily_hours=Decimal("8"),
    )
    link = CollaboratorAzureSource(
        collaborator_id=1,
        connection_id=1,
        team_project="Projeto IA",
    )
    item = NormalizedActivity(
        task_id="1",
        title="T",
        azure_assignee="Ivan Figueiredo Borges",
        assignee_name="Ivan Figueiredo Borges",
        work_date=date(2026, 10, 1),
    )
    assert _assignee_matches_link(item, link, collab) is True


def test_assignee_requires_unique_name_when_configured() -> None:
    collab = Collaborator(
        id=1,
        name="Ivan",
        azure_name="Ivan Figueiredo Borges",
        start_date=date(2026, 1, 1),
        daily_hours=Decimal("8"),
    )
    link = CollaboratorAzureSource(
        collaborator_id=1,
        connection_id=1,
        team_project="Projeto IA",
        azure_unique_name="ivan@tjmt.jus.br",
    )
    item = NormalizedActivity(
        task_id="1",
        title="T",
        azure_assignee="Ivan Figueiredo Borges",
        assignee_name="Ivan Figueiredo Borges",
        work_date=date(2026, 10, 1),
        assignee_unique_name="ivan@tjmt.jus.br",
    )
    assert _assignee_matches_link(item, link, collab) is True


def test_filter_by_collaborator_sources_with_mock_db() -> None:
    collab = Collaborator(
        id=1,
        name="Ivan",
        azure_name="Ivan Figueiredo Borges",
        start_date=date(2026, 1, 1),
        daily_hours=Decimal("8"),
    )
    link = CollaboratorAzureSource(
        id=1,
        collaborator_id=1,
        connection_id=2,
        team_project="Projeto IA",
    )
    link.collaborator = collab

    db = MagicMock()
    db.scalars.return_value.unique.return_value.all.return_value = [link]

    item = NormalizedActivity(
        task_id="1001",
        title="Task",
        azure_assignee="Ivan Figueiredo Borges",
        assignee_name="Ivan Figueiredo Borges",
        work_date=date(2026, 10, 1),
        azure_organization="DAPI",
        azure_team_project="Projeto IA",
    )
    kept, skipped = filter_by_collaborator_sources(
        db, 2, "DAPI", [item], import_mode=IMPORT_MODE_SELECTED
    )
    assert len(kept) == 1
    assert skipped == []


def test_all_project_without_links_keeps_items() -> None:
    db = MagicMock()
    db.scalars.return_value.unique.return_value.all.return_value = []
    item = NormalizedActivity(
        task_id="1001",
        title="Task",
        azure_assignee="Alguém",
        assignee_name="Alguém",
        work_date=date(2026, 10, 1),
        azure_team_project="Projeto IA",
    )
    kept, skipped = filter_by_collaborator_sources(
        db, 1, "NucleoIA", [item], import_mode=IMPORT_MODE_ALL_PROJECT
    )
    assert kept == [item]
    assert skipped == []
