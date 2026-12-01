import base64
from datetime import date, datetime

from openpyxl import load_workbook
from sqlalchemy.orm import Session

from app.models import ProjectImpediment, ProjectImpedimentSyncRun
from app.services.project_tracking.impediment_center.report_builder import (
    ReportRequest,
    build_report_context,
    impediment_matches_sprint,
)
from app.services.project_tracking.impediment_center.report_excel import build_impediment_report_excel
from app.services.project_tracking.impediment_center.report_markdown import build_impediment_report_markdown
from app.services.project_tracking.impediment_center.report_pdf import build_impediment_report_pdf
from app.services.project_tracking.impediment_center.report_sprints import list_report_sprints


def _sprint_key(team_project: str, path: str) -> str:
    raw = f"{team_project}\n{path}".encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _seed_impediment(db: Session, *, stable_suffix: str, status: str = "pending") -> ProjectImpediment:
    path = f"Projeto\\Sprint A"
    row = ProjectImpediment(
        stable_key=f"NucleoIA::Projeto::{100 + stable_suffix}::c:{stable_suffix}",
        organization="NucleoIA",
        team_project="Projeto",
        initiative_label="Protocolo",
        scope_key="nucleo::protocolo",
        sprint_path=path,
        sprint_name="Sprint A",
        sprint_start=date(2026, 11, 3),
        sprint_finish=date(2026, 11, 16),
        work_item_id=100 + int(stable_suffix),
        work_item_type="User Story",
        work_item_title=f"História {stable_suffix}",
        comment_anchor=f"c:{stable_suffix}",
        comment_text=f"Impedimento {stable_suffix}",
        comment_author="Autor",
        comment_created_at=datetime(2026, 11, 10, 12, 0, 0),
        source_kind="comment",
        azure_status="active",
        management_status=status,
        identified_at=datetime(2026, 11, 10, 12, 0, 0),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def test_impediment_matches_sprint_by_path(db: Session) -> None:
    impediment = _seed_impediment(db, stable_suffix="1")
    key = _sprint_key("Projeto", impediment.sprint_path or "")
    assert impediment_matches_sprint(impediment, key)


def test_report_deduplicates_same_impediment_across_sprints(db: Session) -> None:
    impediment = _seed_impediment(db, stable_suffix="2")
    key = _sprint_key("Projeto", impediment.sprint_path or "")
    sprint_meta = [
        {
            "sprint_key": key,
            "organization": "NucleoIA",
            "scope_key": impediment.scope_key,
            "initiative_label": impediment.initiative_label,
            "name": "Sprint A",
        }
    ]
    request = ReportRequest(year=2026, month=11, sprint_keys=[key, key])
    context = build_report_context(db, request, sprint_meta=sprint_meta)
    assert len(context.main_rows) == 1


def test_report_situation_open_filters_resolved(db: Session) -> None:
    _seed_impediment(db, stable_suffix="3", status="pending")
    resolved = _seed_impediment(db, stable_suffix="4", status="resolved")
    key = _sprint_key("Projeto", resolved.sprint_path or "")
    sprint_meta = [{"sprint_key": key, "organization": "NucleoIA", "name": "Sprint A"}]
    request = ReportRequest(year=2026, month=11, sprint_keys=[key], situation="open")
    context = build_report_context(db, request, sprint_meta=sprint_meta)
    assert len(context.main_rows) == 1
    assert context.main_rows[0]["management_status"] == "pending"


def test_report_lists_limitations_for_partial_sync(db: Session) -> None:
    db.add(
        ProjectImpedimentSyncRun(
            created_at=datetime(2026, 11, 28, 10, 0, 0),
            finished_at=datetime(2026, 11, 28, 10, 5, 0),
            status="partial",
            year=2026,
            month=11,
            organization="DAPI",
            progress=None,
            summary={
                "notes": ["TF51535: Cannot find field Custom.TemouTeveimpedimentoUS."],
                "failures": [{"label": "Inteligência Artificial e Automação - IAA", "message": "campo ausente"}],
            },
            error_message=None,
        )
    )
    db.commit()
    impediment = _seed_impediment(db, stable_suffix="5")
    impediment.organization = "DAPI"
    db.commit()
    key = _sprint_key("Projeto", impediment.sprint_path or "")
    sprint_meta = [{"sprint_key": key, "organization": "DAPI", "name": "Sprint A"}]
    context = build_report_context(
        db,
        ReportRequest(year=2026, month=11, sprint_keys=[key]),
        sprint_meta=sprint_meta,
    )
    joined = " ".join(context.limitations).casefold()
    assert "tf51535" in joined
    assert "dapi" in joined or "sincronização parcial" in joined


def test_report_exports_pdf_and_excel(db: Session) -> None:
    impediment = _seed_impediment(db, stable_suffix="6")
    key = _sprint_key("Projeto", impediment.sprint_path or "")
    sprint_meta = [{"sprint_key": key, "organization": "NucleoIA", "name": "Sprint A"}]
    context = build_report_context(
        db,
        ReportRequest(year=2026, month=11, sprint_keys=[key], include_azure_comments=True),
        sprint_meta=sprint_meta,
    )
    xlsx = build_impediment_report_excel(context)
    workbook = load_workbook(xlsx)
    assert "Resumo executivo" in workbook.sheetnames
    assert "Impedimentos" in workbook.sheetnames
    assert workbook["Impedimentos"].max_row >= 2
    pdf = build_impediment_report_pdf(context)
    assert pdf.getvalue()[:4] == b"%PDF"
    md = build_impediment_report_markdown(context)
    text = md.getvalue().decode("utf-8")
    assert "# Relatório de Impedimentos dos Projetos" in text
    assert "## 6. Cobertura e limitações" in text


def test_list_report_sprints_from_database(db: Session) -> None:
    _seed_impediment(db, stable_suffix="7")
    rows = list_report_sprints(db, year=2026, month=11)
    assert any(item.get("name") == "Sprint A" for item in rows)