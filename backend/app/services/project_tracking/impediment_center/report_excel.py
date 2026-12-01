from __future__ import annotations

from datetime import date, datetime
from io import BytesIO

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from app.services.project_tracking.impediment_center.report_builder import ReportContext

HEADER_FILL = PatternFill("solid", fgColor="1F6B59")
HEADER_FONT = Font(bold=True, color="FFFFFF")
WRAP = Alignment(wrap_text=True, vertical="top")

STATUS_LABEL = {
    "pending": "Pendente",
    "tracking": "Em acompanhamento",
    "resolved": "Resolvido",
    "discarded": "Descartado",
}


def _safe_cell(value: object) -> str:
    if value is None:
        return ""
    text = str(value).replace("\r\n", "\n")
    if text.startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def _fmt_date(value: date | str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, date):
        return value.strftime("%d/%m/%Y")
    text = str(value).strip()
    if not text:
        return ""
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).strftime("%d/%m/%Y %H:%M")
    except ValueError:
        return text


def _autosize(ws: Worksheet, width: int = 18) -> None:
    for col in range(1, ws.max_column + 1):
        letter = get_column_letter(col)
        ws.column_dimensions[letter].width = width


def _header_row(ws: Worksheet, headers: list[str], row: int = 1) -> None:
    for col, label in enumerate(headers, start=1):
        cell = ws.cell(row=row, column=col, value=label)
        cell.fill = HEADER_FILL
        cell.font = HEADER_FONT
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)


def build_impediment_report_excel(context: ReportContext) -> BytesIO:
    wb = Workbook()
    summary = wb.active
    summary.title = "Resumo executivo"
    _header_row(
        summary,
        ["Indicador", "Valor"],
    )
    metrics = context.metrics
    rows = [
        ("Total de impedimentos", metrics.get("total")),
        ("Pendentes", metrics.get("pending")),
        ("Em acompanhamento", metrics.get("tracking")),
        ("Resolvidos", metrics.get("resolved")),
        ("Projetos impactados", metrics.get("impacted_projects")),
        ("Sprints selecionadas", metrics.get("sprints_selected")),
        ("Tempo médio de resolução (dias)", metrics.get("avg_resolution_days")),
        ("Impedimento aberto mais antigo (dias)", metrics.get("oldest_open_days")),
    ]
    for index, (label, value) in enumerate(rows, start=2):
        summary.cell(row=index, column=1, value=label)
        summary.cell(row=index, column=2, value=value if value is not None else "—")
    start = len(rows) + 3
    _header_row(summary, ["Projeto", "Pendentes", "Em acompanhamento", "Resolvidos", "Total"], row=start)
    for offset, item in enumerate(metrics.get("by_project") or [], start=start + 1):
        summary.cell(row=offset, column=1, value=item.get("label"))
        summary.cell(row=offset, column=2, value=item.get("pending"))
        summary.cell(row=offset, column=3, value=item.get("tracking"))
        summary.cell(row=offset, column=4, value=item.get("resolved"))
        summary.cell(row=offset, column=5, value=item.get("total"))
    _autosize(summary, 24)

    detail = wb.create_sheet("Impedimentos")
    headers = [
        "Coleção",
        "Projeto",
        "Sprint",
        "ID do Work Item",
        "Título",
        "Tipo",
        "História vinculada",
        "Situação",
        "Autor",
        "Data do registro",
        "Comentário original",
        "Tempo em aberto (dias)",
        "Devolutiva",
        "Observação gerencial",
        "Data da resolução",
        "Responsável pela resolução",
        "Link Azure",
        "Origem",
    ]
    _header_row(detail, headers)
    all_detail = [*context.main_rows, *(context.prior_rows if context.request.include_prior_pending else [])]
    for row_index, row in enumerate(all_detail, start=2):
        is_prior = row.get("sprint_key") == ""
        parent = ""
        if row.get("parent_work_item_id"):
            parent = f"#{row['parent_work_item_id']} {row.get('parent_title') or ''}".strip()
        values = [
            row.get("organization"),
            row.get("initiative_label"),
            ("[Anterior] " if is_prior else "") + str(row.get("sprint_label") or ""),
            row.get("work_item_id"),
            row.get("work_item_title"),
            row.get("work_item_type"),
            parent,
            STATUS_LABEL.get(str(row.get("management_status") or ""), row.get("management_status")),
            row.get("comment_author"),
            _fmt_date(row.get("comment_created_at") or row.get("identified_at")),
            row.get("comment_text"),
            row.get("days_open"),
            row.get("devolutiva"),
            row.get("latest_observation"),
            _fmt_date(row.get("resolved_at")),
            row.get("resolved_by"),
            row.get("azure_url"),
            "Período anterior" if is_prior else "Selecionado",
        ]
        for col, value in enumerate(values, start=1):
            cell = detail.cell(row=row_index, column=col, value=_safe_cell(value))
            cell.alignment = WRAP
            if col == 17 and row.get("azure_url"):
                cell.hyperlink = str(row["azure_url"])
                cell.font = Font(color="0563C1", underline="single")
    detail.freeze_panes = "A2"
    detail.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{max(1, len(all_detail) + 1)}"
    _autosize(detail, 20)

    params = wb.create_sheet("Parâmetros")
    _header_row(params, ["Parâmetro", "Valor"])
    param_rows = [
        ("Período", f"{context.request.month:02d}/{context.request.year}"),
        ("Situação", context.request.situation),
        ("Incluir comentários originais", context.request.include_azure_comments),
        ("Incluir observações e devolutivas", context.request.include_management_notes),
        ("Incluir pendências anteriores", context.request.include_prior_pending),
        ("Gerado em", _fmt_date(context.generated_at.isoformat())),
        ("Última sincronização", _fmt_date(context.last_sync_at.isoformat() if context.last_sync_at else None)),
        ("Status da sincronização", context.sync_status or "—"),
        ("Coleções", ", ".join(context.collections) or "—"),
        ("Sprints selecionadas", ", ".join(metrics.get("sprint_names") or [])),
    ]
    for idx, (label, value) in enumerate(param_rows, start=2):
        params.cell(row=idx, column=1, value=label)
        params.cell(row=idx, column=2, value=_safe_cell(value))
    if context.limitations:
        params.cell(row=len(param_rows) + 3, column=1, value="Limitações")
        for offset, note in enumerate(context.limitations, start=len(param_rows) + 4):
            params.cell(row=offset, column=1, value=_safe_cell(note))
            params.merge_cells(start_row=offset, start_column=1, end_row=offset, end_column=2)
    _autosize(params, 28)

    buffer = BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer