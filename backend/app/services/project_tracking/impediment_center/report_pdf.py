from __future__ import annotations

from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import KeepTogether, ListFlowable, ListItem, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.services.project_tracking.impediment_center.report_ai import ImpedimentReportAiResult
from app.services.project_tracking.impediment_center.report_builder import ReportContext

MONTHS = {
    1: "Janeiro",
    2: "Fevereiro",
    3: "Março",
    4: "Abril",
    5: "Maio",
    6: "Junho",
    7: "Julho",
    8: "Agosto",
    9: "Setembro",
    10: "Outubro",
    11: "Novembro",
    12: "Dezembro",
}


def _p(text: str, style: ParagraphStyle) -> Paragraph:
    safe = (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace("\n", "<br/>")
    )
    return Paragraph(safe or "—", style)


def _bold_p(text: str, parent: ParagraphStyle) -> Paragraph:
    style = ParagraphStyle(f"Bold_{parent.name}", parent=parent, fontName="Helvetica-Bold")
    return _p(text, style)


def _p_bold_label(label: str, suffix: str, style: ParagraphStyle) -> Paragraph:
    safe_suffix = suffix.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>")
    return Paragraph(f"<b>{label}</b> {safe_suffix}", style)


def _bullet_list(items: list[str], style: ParagraphStyle) -> ListFlowable:
    flow_items = [ListItem(_p(text, style), leftIndent=12) for text in items if text.strip()]
    return ListFlowable(flow_items, bulletType="bullet", start="•", leftIndent=18)


def _build_ai_section(
    context: ReportContext,
    *,
    h2: ParagraphStyle,
    body: ParagraphStyle,
    muted: ParagraphStyle,
) -> list:
    blocks: list = []
    blocks.append(_p("Análise Inteligente dos Impedimentos por Sistema", h2))
    ai = context.ai_analysis
    if ai is None and context.ai_error:
        blocks.append(
            _p(
                "Não foi possível gerar a análise inteligente neste momento. "
                f"O relatório foi concluído com as seções técnicas. Detalhe: {context.ai_error}",
                body,
            )
        )
        return blocks
    if not hasattr(ai, "systems"):
        return blocks

    for system in ai.systems:
        label = str(system.get("label") or "Projeto")
        stats = (
            f"Total: {system.get('total', 0)} impedimentos | "
            f"Pendentes: {system.get('pending', 0)} | "
            f"Em acompanhamento: {system.get('tracking', 0)} | "
            f"Resolvidos: {system.get('resolved', 0)}."
        )
        section: list = [
            _p(label, h2),
            _p(stats, body),
            _bold_p("Principais pontos:", body),
        ]
        bullets = system.get("summary_bullets") or []
        if bullets:
            section.append(_bullet_list(bullets, body))
        else:
            section.append(_p("Sem informações suficientes para resumir este sistema.", muted))
        actions = system.get("suggested_actions") or []
        if actions:
            section.append(_bold_p("Ações sugeridas (IA):", body))
            section.append(_bullet_list(actions, body))
        refs = system.get("evidence_work_item_ids") or []
        if refs:
            refs_text = ", ".join(f"#{wid}" for wid in refs[:30])
            section.append(_p_bold_label("Referências:", refs_text, muted))
        blocks.append(KeepTogether(section))
        blocks.append(Spacer(1, 8))

    if ai.executive_conclusion:
        conclusion_block: list = [
            _p("Conclusão gerencial", h2),
            _bullet_list(ai.executive_conclusion, body),
        ]
        blocks.append(KeepTogether(conclusion_block))

    blocks.append(_p("Conteúdo gerado com apoio de IA a partir dos registros exportados; sugestões não substituem decisão gerencial.", muted))
    return blocks


def build_impediment_report_pdf(context: ReportContext) -> BytesIO:
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=1.8 * cm,
        rightMargin=1.8 * cm,
        topMargin=1.5 * cm,
        bottomMargin=1.5 * cm,
        title="Relatório de Impedimentos",
    )
    styles = getSampleStyleSheet()
    title_style = ParagraphStyle(
        "TitleTJ",
        parent=styles["Heading1"],
        fontSize=16,
        textColor=colors.HexColor("#1F6B59"),
        spaceAfter=8,
        alignment=TA_CENTER,
    )
    h2 = ParagraphStyle("H2", parent=styles["Heading2"], fontSize=12, textColor=colors.HexColor("#1F6B59"), spaceBefore=10)
    body = ParagraphStyle("Body", parent=styles["BodyText"], fontSize=9, leading=12)
    muted = ParagraphStyle("Muted", parent=body, textColor=colors.grey)
    highlight = ParagraphStyle(
        "Highlight",
        parent=body,
        backColor=colors.HexColor("#FFF7ED"),
        borderPadding=6,
        borderColor=colors.HexColor("#FDBA74"),
        borderWidth=0.5,
    )

    story: list = []
    period = f"{MONTHS.get(context.request.month, str(context.request.month))}/{context.request.year}"
    story.append(_p("Tribunal de Justiça de Mato Grosso", muted))
    story.append(_p("Núcleo de Inteligência Artificial", muted))
    story.append(Spacer(1, 6))
    story.append(_p("Relatório de Impedimentos dos Projetos", title_style))
    story.append(_p(f"Período: {period}", body))
    story.append(
        _p(
            f"Gerado em: {context.generated_at.strftime('%d/%m/%Y %H:%M')} (UTC)"
            + (
                f" · Última sincronização: {context.last_sync_at.strftime('%d/%m/%Y %H:%M')}"
                if context.last_sync_at
                else ""
            ),
            muted,
        )
    )
    story.append(Spacer(1, 10))
    story.append(_p("1. Resumo executivo", h2))
    metrics = context.metrics
    summary_data = [
        ["Indicador", "Valor"],
        ["Total", str(metrics.get("total") or 0)],
        ["Pendentes", str(metrics.get("pending") or 0)],
        ["Em acompanhamento", str(metrics.get("tracking") or 0)],
        ["Resolvidos", str(metrics.get("resolved") or 0)],
        ["Projetos impactados", str(metrics.get("impacted_projects") or 0)],
        ["Sprints selecionadas", str(metrics.get("sprints_selected") or 0)],
        ["Tempo médio de resolução (dias)", str(metrics.get("avg_resolution_days") or "—")],
        ["Impedimento aberto mais antigo (dias)", str(metrics.get("oldest_open_days") or "—")],
    ]
    table = Table(summary_data, colWidths=[10 * cm, 6 * cm])
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F6B59")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ]
        )
    )
    story.append(table)
    story.append(Spacer(1, 8))
    story.append(_p("2. Impedimentos por projeto", h2))
    by_project = metrics.get("by_project") or []
    if by_project:
        project_table = [["Projeto", "Pend.", "Acomp.", "Res.", "Total"]]
        for item in by_project:
            project_table.append(
                [
                    str(item.get("label") or ""),
                    str(item.get("pending") or 0),
                    str(item.get("tracking") or 0),
                    str(item.get("resolved") or 0),
                    str(item.get("total") or 0),
                ]
            )
        pt = Table(project_table, repeatRows=1)
        pt.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E2E8F0")),
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                ]
            )
        )
        story.append(pt)
    else:
        story.append(_p("Nenhum impedimento no recorte selecionado.", body))

    story.append(Spacer(1, 8))
    story.append(_p("3. Detalhamento dos impedimentos", h2))

    grouped: dict[str, list[dict]] = {}
    for row in context.main_rows:
        label = str(row.get("initiative_label") or "Projeto")
        sprint = str(row.get("sprint_label") or "Sprint")
        grouped.setdefault(f"{label} · {sprint}", []).append(row)

    for group_label, rows in grouped.items():
        story.append(_p(group_label, h2))
        for row in rows:
            status = row.get("management_status")
            title = f"#{row.get('work_item_id')} — {row.get('work_item_title') or 'Sem título'}"
            meta = (
                f"Situação: {status} · Tipo: {row.get('work_item_type') or '—'} · "
                f"Autor: {row.get('comment_author') or '—'} · "
                f"Em aberto: {row.get('days_open') if row.get('days_open') is not None else '—'} dias"
            )
            story.append(_p(title, body))
            story.append(_p(meta, muted))
            if context.request.include_azure_comments and row.get("comment_text"):
                story.append(_p(str(row["comment_text"]), highlight))
            if context.request.include_management_notes and row.get("devolutiva"):
                story.append(_p(f"Devolutiva: {row['devolutiva']}", body))
            if context.request.include_management_notes and row.get("latest_observation"):
                story.append(_p(f"Observação gerencial: {row['latest_observation']}", body))
            if row.get("azure_url"):
                story.append(_p(f'<a href="{row["azure_url"]}">Abrir no Azure DevOps</a>', body))
            story.append(Spacer(1, 6))

    if context.request.include_prior_pending and context.prior_rows:
        story.append(_p("4. Pendências de períodos anteriores", h2))
        for row in context.prior_rows:
            story.append(
                _p(
                    f"#{row.get('work_item_id')} — {row.get('work_item_title')} · "
                    f"Sprint origem: {row.get('sprint_label')}",
                    body,
                )
            )

    story.append(Spacer(1, 8))
    story.append(_p("5. Pontos de atenção gerencial", h2))
    attention = context.attention
    for item in attention.get("projects_most_open") or []:
        story.append(
            _p(
                f"{item.get('label')}: {item.get('pending')} pendente(s), {item.get('tracking')} em acompanhamento.",
                body,
            )
        )
    oldest = attention.get("oldest_open")
    if oldest:
        story.append(
            _p(
                f"Impedimento mais antigo: #{oldest.get('work_item_id')} "
                f"({oldest.get('days')} dias) — {oldest.get('title') or ''}",
                body,
            )
        )
    without = attention.get("without_devolutiva") or []
    if without:
        story.append(_p(f"{len(without)} impedimento(s) abertos sem devolutiva registrada.", body))

    story.append(Spacer(1, 8))
    story.append(_p("6. Cobertura e limitações", h2))
    story.append(_p(f"Coleções: {', '.join(context.collections) or '—'}", body))
    story.append(_p(f"Status da sincronização: {context.sync_status or '—'}", body))
    for note in context.limitations:
        story.append(_p(note, body))

    if context.request.include_ai_analysis:
        story.append(Spacer(1, 12))
        ai_block = _build_ai_section(context, h2=h2, body=body, muted=muted)
        story.extend(ai_block)

    doc.build(story)
    buffer.seek(0)
    return buffer