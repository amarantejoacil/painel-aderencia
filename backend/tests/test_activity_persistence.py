from datetime import date
from decimal import Decimal
from pathlib import Path

from sqlalchemy import func, select

from app.models import Activity, ImportBatch
from app.services.activity_normalization import NormalizedActivity, from_parsed_csv
from app.services.activity_persistence import persist_azure_merge, persist_csv_snapshot
from app.services.csv_parser import parse_csv
from tests.conftest import TestingSession

SAMPLE = Path(__file__).resolve().parents[1] / "samples" / "relatorio-contrato-exemplo.csv"


def _item(
    task_id: str,
    work_date: date,
    title: str = "Task",
    *,
    azure_organization: str | None = "NucleoIA",
    azure_team_project: str | None = "Projeto A",
) -> NormalizedActivity:
    return NormalizedActivity(
        task_id=task_id,
        title=title,
        azure_assignee="Ana Souza <PJMT\\1001>",
        assignee_name="Ana Souza",
        work_date=work_date,
        source="azure_api",
        azure_organization=azure_organization,
        azure_team_project=azure_team_project,
    )


def test_persist_csv_snapshot_creates_batch(client) -> None:
    db = TestingSession()
    try:
        parsed = parse_csv(SAMPLE.read_bytes())
        items = [from_parsed_csv(item) for item in parsed.activities]
        batch = persist_csv_snapshot(
            db,
            filename="exemplo.csv",
            year=2026,
            month=8,
            items=items,
            extra_warnings=list(parsed.warnings),
        )
        assert batch.source == "csv"
        assert batch.row_count == 13
        assert db.scalar(select(func.count()).select_from(Activity)) == 13
    finally:
        db.close()


def test_persist_azure_merge_is_idempotent(client) -> None:
    db = TestingSession()
    try:
        incoming = [_item("1001", date(2026, 8, 3)), _item("1002", date(2026, 8, 4))]
        orgs = {"NucleoIA"}
        first, stats_first = persist_azure_merge(
            db, year=2026, month=8, incoming=incoming, synced_organizations=orgs
        )
        second, stats_second = persist_azure_merge(
            db, year=2026, month=8, incoming=incoming, synced_organizations=orgs
        )

        assert stats_first.created == 2
        assert stats_first.updated == 0
        assert stats_second.created == 0
        assert stats_second.updated == 2
        assert db.scalar(select(func.count()).select_from(Activity)) == 4
        assert first.source == "azure_api"
        assert second.source == "azure_api"
    finally:
        db.close()


def test_persist_azure_merge_reports_out_of_period_as_ignored(client) -> None:
    db = TestingSession()
    try:
        incoming = [_item("3001", date(2026, 8, 31), title="Fora do mês")]
        _, stats = persist_azure_merge(db, year=2026, month=9, incoming=incoming)
        assert stats.ignored == 1
        assert len(stats.ignored_items) == 1
        assert stats.ignored_items[0].task_id == "3001"
        assert "fora do período" in stats.ignored_items[0].reason.lower()
    finally:
        db.close()


def test_persist_azure_merge_counts_new_tasks_on_resync(client) -> None:
    db = TestingSession()
    try:
        incoming = [_item("2001", date(2026, 9, 2)), _item("2002", date(2026, 9, 3))]
        orgs = {"NucleoIA"}
        _, stats_first = persist_azure_merge(
            db, year=2026, month=9, incoming=incoming, synced_organizations=orgs
        )
        assert stats_first.created == 2
        assert stats_first.updated == 0

        incoming_with_new = incoming + [_item("2003", date(2026, 9, 4))]
        _, stats_second = persist_azure_merge(
            db, year=2026, month=9, incoming=incoming_with_new, synced_organizations=orgs
        )
        assert stats_second.created == 1
        assert stats_second.updated == 2
    finally:
        db.close()


def test_persist_azure_merge_drops_tasks_missing_from_resync(client) -> None:
    db = TestingSession()
    try:
        day = date(2026, 10, 1)
        incoming_first = [
            _item("4861", day, title="Task A"),
            _item("4864", day, title="Task excluída no Azure"),
        ]
        orgs = {"NucleoIA"}
        persist_azure_merge(
            db, year=2026, month=10, incoming=incoming_first, synced_organizations=orgs
        )
        incoming_resync = [_item("4861", day, title="Task A")]
        persist_azure_merge(
            db, year=2026, month=10, incoming=incoming_resync, synced_organizations=orgs
        )

        latest = db.scalars(select(ImportBatch).order_by(ImportBatch.imported_at.desc())).first()
        assert latest is not None
        task_ids = set(
            db.scalars(select(Activity.task_id).where(Activity.import_id == latest.id)).all()
        )
        october_ids = set(
            db.scalars(
                select(Activity.task_id).where(
                    Activity.import_id == latest.id,
                    Activity.work_date == day,
                )
            ).all()
        )
        assert "4864" not in october_ids
        assert "4861" in october_ids
        assert "4864" not in task_ids or "4864" not in october_ids
    finally:
        db.close()


def test_persist_azure_merge_updates_existing_task_from_csv(client) -> None:
    db = TestingSession()
    try:
        parsed = parse_csv(SAMPLE.read_bytes())
        csv_items = [from_parsed_csv(item) for item in parsed.activities[:1]]
        persist_csv_snapshot(
            db,
            filename="csv.csv",
            year=2026,
            month=8,
            items=csv_items,
        )
        updated = NormalizedActivity(
            task_id=csv_items[0].task_id,
            title="Título atualizado via Azure",
            azure_assignee=csv_items[0].azure_assignee,
            assignee_name=csv_items[0].assignee_name,
            work_date=csv_items[0].work_date,
            completed_hours=Decimal("4.00"),
            source="azure_api",
        )
        _, stats = persist_azure_merge(
            db,
            year=2026,
            month=8,
            incoming=[updated],
            synced_organizations={"NucleoIA"},
        )
        assert stats.updated == 1
        assert stats.created == 0
        latest = db.scalars(select(Activity).order_by(Activity.id.desc())).first()
        assert latest is not None
        assert latest.title == "Título atualizado via Azure"
        assert latest.completed_hours == Decimal("4.00")
        assert latest.source == "azure_api"
    finally:
        db.close()


def test_persist_azure_merge_partial_preserves_other_organization(client) -> None:
    db = TestingSession()
    try:
        day = date(2026, 11, 5)
        nucleo = _item("9001", day, title="NucleoIA task", azure_organization="NucleoIA")
        dapi = _item(
            "9002",
            day,
            title="DAPI task",
            azure_organization="DAPI",
            azure_team_project="IAA",
        )
        persist_azure_merge(
            db,
            year=2026,
            month=11,
            incoming=[nucleo, dapi],
            synced_organizations={"NucleoIA", "DAPI"},
        )

        dapi_resync = _item(
            "9003",
            day,
            title="DAPI only",
            azure_organization="DAPI",
            azure_team_project="IAA",
        )
        persist_azure_merge(
            db,
            year=2026,
            month=11,
            incoming=[dapi_resync],
            synced_organizations={"DAPI"},
        )

        latest = db.scalars(select(ImportBatch).order_by(ImportBatch.imported_at.desc())).first()
        assert latest is not None
        rows = db.scalars(select(Activity).where(Activity.import_id == latest.id)).all()
        task_ids = {row.task_id for row in rows}
        assert "9001" in task_ids
        assert "9003" in task_ids
        assert "9002" not in task_ids
    finally:
        db.close()
