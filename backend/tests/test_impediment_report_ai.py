from unittest.mock import MagicMock, patch

from app.services.project_tracking.impediment_center.report_ai import (
    ImpedimentReportAiResponse,
    ImpedimentReportAiResult,
    SystemAiBlock,
    count_by_system,
    generate_ai_analysis,
)
from app.services.project_tracking.impediment_center.report_builder import ReportContext, ReportRequest
from app.services.project_tracking.impediment_center.report_markdown import build_impediment_report_markdown
from app.services.project_tracking.impediment_center.report_pdf import build_impediment_report_pdf


def _row(scope: str, label: str, status: str, wid: int) -> dict:
    return {
        "scope_key": scope,
        "initiative_label": label,
        "management_status": status,
        "work_item_id": wid,
        "work_item_title": "Título",
        "comment_text": "Impedimento de teste",
        "sprint_label": "Sprint A",
    }


def test_count_by_system_matches_rows() -> None:
    rows = [
        _row("a::x", "Protocolo PAV", "pending", 1),
        _row("a::x", "Protocolo PAV", "tracking", 2),
        _row("a::x", "Protocolo PAV", "resolved", 3),
        _row("b::y", "Hannah", "pending", 4),
    ]
    stats = count_by_system(rows)
    pav = next(item for item in stats if item["label"] == "Protocolo PAV")
    assert pav["total"] == 3
    assert pav["pending"] == 1
    assert pav["tracking"] == 1
    assert pav["resolved"] == 1


def test_pdf_with_ai_failure_still_builds() -> None:
    request = ReportRequest(year=2026, month=11, sprint_keys=["k"], include_ai_analysis=True)
    context = ReportContext(
        request=request,
        generated_at=__import__("datetime").datetime(2026, 11, 1),
        last_sync_at=None,
        sync_status="partial",
        collections=["NucleoIA"],
        limitations=["sync parcial"],
        sprint_meta=[],
        main_rows=[_row("a::x", "PAV", "pending", 5660)],
        prior_rows=[],
        metrics={"total": 1, "by_project": []},
        attention={},
        params={},
        ai_analysis=None,
        ai_error="IA indisponível",
    )
    pdf = build_impediment_report_pdf(context)
    assert pdf.getvalue()[:4] == b"%PDF"


@patch("app.services.project_tracking.impediment_center.report_ai.is_enabled_for_use", return_value=True)
@patch("app.services.project_tracking.impediment_center.report_ai.AiService")
def test_generate_ai_merges_counts(mock_service, _enabled) -> None:
    mock_service.return_value.generate_structured.return_value.parsed = ImpedimentReportAiResponse(
        systems=[
            SystemAiBlock(
                scope_key="a::x",
                summary_bullets=["CIA indisponível afeta testes."],
                suggested_actions=["Acompanhar normalização do CIA."],
                evidence_work_item_ids=[5660],
            )
        ],
        executive_conclusion=["Priorizar dependências externas."],
    )
    request = ReportRequest(year=2026, month=11, sprint_keys=["k"])
    context = ReportContext(
        request=request,
        generated_at=__import__("datetime").datetime(2026, 11, 1),
        last_sync_at=None,
        sync_status="completed",
        collections=[],
        limitations=[],
        sprint_meta=[],
        main_rows=[
            {
                **_row("a::x", "Protocolo PAV", "tracking", 5660),
                "stable_key": "k1",
                "comment_created_at": "2026-11-01T10:00:00",
            }
        ],
        prior_rows=[],
        metrics={},
        attention={},
        params={},
    )
    result, err = generate_ai_analysis(MagicMock(), context)
    assert err is None
    assert result is not None
    assert result.systems[0]["pending"] == 0
    assert result.systems[0]["tracking"] == 1
    assert result.systems[0]["summary_bullets"]


def test_markdown_includes_ai_section() -> None:
    request = ReportRequest(year=2026, month=12, sprint_keys=["k"], include_ai_analysis=True)
    context = ReportContext(
        request=request,
        generated_at=__import__("datetime").datetime(2026, 12, 1),
        last_sync_at=None,
        sync_status="completed",
        collections=[],
        limitations=[],
        sprint_meta=[],
        main_rows=[_row("a::x", "Protocolo PAV", "tracking", 5660)],
        prior_rows=[],
        metrics={"total": 1, "sprint_names": []},
        attention={},
        params={},
        ai_analysis=ImpedimentReportAiResult(
            systems=[
                {
                    "label": "Protocolo PAV",
                    "scope_key": "a::x",
                    "total": 1,
                    "pending": 0,
                    "tracking": 1,
                    "resolved": 0,
                    "summary_bullets": ["CIA indisponível afeta testes."],
                    "suggested_actions": ["Acompanhar CIA."],
                    "evidence_work_item_ids": [5660],
                }
            ],
            executive_conclusion=["Priorizar dependências externas."],
        ),
    )
    md = build_impediment_report_markdown(context).getvalue().decode("utf-8")
    assert "## Análise Inteligente dos Impedimentos por Sistema" in md
    assert "**Principais pontos:**" in md
    assert "CIA indisponível afeta testes." in md
    assert "## Conclusão gerencial" in md