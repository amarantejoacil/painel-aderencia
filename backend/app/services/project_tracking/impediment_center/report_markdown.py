from __future__ import annotations

from io import BytesIO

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

STATUS_PT = {
    "pending": "Pendente",
    "tracking": "Em acompanhamento",
    "resolved": "Resolvido",
    "discarded": "Descartado",
}


def _md_escape(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", "  \n")


def build_impediment_report_markdown(context: ReportContext) -> BytesIO:
    lines: list[str] = []
    period = f"{MONTHS.get(context.request.month, str(context.request.month))}/{context.request.year}"
    lines.append("Tribunal de Justiça de Mato Grosso  ")
    lines.append("Núcleo de Inteligência Artificial  ")
    lines.append("")
    lines.append("# Relatório de Impedimentos dos Projetos")
    lines.append("")
    lines.append(f"**Período:** {period}  ")
    lines.append(f"**Gerado em:** {context.generated_at.strftime('%d/%m/%Y %H:%M')} (UTC)  ")
    if context.last_sync_at:
        lines.append(f"**Última sincronização:** {context.last_sync_at.strftime('%d/%m/%Y %H:%M')}  ")
    lines.append("")

    metrics = context.metrics
    lines.append("## 1. Resumo executivo")
    lines.append("")
    lines.append("| Indicador | Valor |")
    lines.append("| --- | --- |")
    rows = [
        ("Total de impedimentos", metrics.get("total")),
        ("Pendentes", metrics.get("pending")),
        ("Em acompanhamento", metrics.get("tracking")),
        ("Resolvidos", metrics.get("resolved")),
        ("Projetos impactados", metrics.get("impacted_projects")),
        ("Sprints selecionadas", metrics.get("sprints_selected")),
        ("Tempo médio de resolução (dias)", metrics.get("avg_resolution_days") or "—"),
        ("Impedimento aberto mais antigo (dias)", metrics.get("oldest_open_days") or "—"),
    ]
    for label, value in rows:
        lines.append(f"| {_md_escape(str(label))} | {value if value is not None else '—'} |")
    lines.append("")

    lines.append("## 2. Impedimentos por projeto")
    lines.append("")
    by_project = metrics.get("by_project") or []
    if by_project:
        lines.append("| Projeto | Pendentes | Em acompanhamento | Resolvidos | Total |")
        lines.append("| --- | ---: | ---: | ---: | ---: |")
        for item in by_project:
            lines.append(
                f"| {_md_escape(str(item.get('label') or ''))} | {item.get('pending') or 0} | "
                f"{item.get('tracking') or 0} | {item.get('resolved') or 0} | {item.get('total') or 0} |"
            )
    else:
        lines.append("_Nenhum impedimento no recorte selecionado._")
    lines.append("")

    lines.append("## 3. Detalhamento dos impedimentos")
    lines.append("")
    grouped: dict[str, list[dict]] = {}
    for row in context.main_rows:
        label = str(row.get("initiative_label") or "Projeto")
        sprint = str(row.get("sprint_label") or "Sprint")
        grouped.setdefault(f"{label} · {sprint}", []).append(row)

    for group_label, items in grouped.items():
        lines.append(f"### {_md_escape(group_label)}")
        lines.append("")
        for row in items:
            status = STATUS_PT.get(str(row.get("management_status") or ""), row.get("management_status"))
            lines.append(f"#### #{row.get('work_item_id')} — {_md_escape(str(row.get('work_item_title') or 'Sem título'))}")
            lines.append("")
            lines.append(f"- **Situação gerencial:** {status}")
            lines.append(f"- **Tipo:** {row.get('work_item_type') or '—'}")
            if row.get("parent_work_item_id"):
                lines.append(
                    f"- **História vinculada:** #{row['parent_work_item_id']} "
                    f"{_md_escape(str(row.get('parent_title') or ''))}"
                )
            lines.append(f"- **Autor:** {row.get('comment_author') or '—'}")
            lines.append(
                f"- **Tempo em aberto:** "
                f"{row.get('days_open') if row.get('days_open') is not None else '—'} dia(s)"
            )
            if context.request.include_azure_comments and row.get("comment_text"):
                lines.append("")
                lines.append("> **Comentário original (Azure)**  ")
                lines.append(f"> {_md_escape(str(row['comment_text']))}")
            if context.request.include_management_notes and row.get("devolutiva"):
                lines.append(f"- **Devolutiva:** {_md_escape(str(row['devolutiva']))}")
            if context.request.include_management_notes and row.get("latest_observation"):
                lines.append(f"- **Observação gerencial:** {_md_escape(str(row['latest_observation']))}")
            if row.get("resolved_at"):
                lines.append(f"- **Resolução:** {row.get('resolved_by') or '—'}")
            if row.get("azure_url"):
                lines.append(f"- **Azure:** <{row['azure_url']}>")
            lines.append("")

    if context.request.include_prior_pending and context.prior_rows:
        lines.append("## 4. Pendências de períodos anteriores")
        lines.append("")
        for row in context.prior_rows:
            lines.append(
                f"- #{row.get('work_item_id')} — {_md_escape(str(row.get('work_item_title') or ''))} "
                f"(sprint origem: {_md_escape(str(row.get('sprint_label') or '—'))})"
            )
        lines.append("")

    lines.append("## 5. Pontos de atenção gerencial")
    lines.append("")
    attention = context.attention
    for item in attention.get("projects_most_open") or []:
        lines.append(
            f"- **{item.get('label')}:** {item.get('pending')} pendente(s), "
            f"{item.get('tracking')} em acompanhamento."
        )
    oldest = attention.get("oldest_open")
    if oldest:
        lines.append(
            f"- Impedimento mais antigo: #{oldest.get('work_item_id')} "
            f"({oldest.get('days')} dias) — {_md_escape(str(oldest.get('title') or ''))}"
        )
    without = attention.get("without_devolutiva") or []
    if without:
        lines.append(f"- {len(without)} impedimento(s) abertos sem devolutiva registrada.")
    lines.append("")

    lines.append("## 6. Cobertura e limitações")
    lines.append("")
    lines.append(f"- **Coleções consultadas:** {', '.join(context.collections) or '—'}")
    lines.append(f"- **Status da sincronização:** {context.sync_status or '—'}")
    sprint_names = metrics.get("sprint_names") or []
    if sprint_names:
        lines.append(f"- **Sprints selecionadas:** {', '.join(_md_escape(str(n)) for n in sprint_names)}")
    for note in context.limitations:
        lines.append(f"- {_md_escape(note)}")
    lines.append("")

    if context.request.include_ai_analysis:
        lines.append("## Análise Inteligente dos Impedimentos por Sistema")
        lines.append("")
        ai = context.ai_analysis
        if ai is None and context.ai_error:
            lines.append(
                "Não foi possível gerar a análise inteligente neste momento. "
                f"O relatório foi concluído com as seções técnicas. Detalhe: {_md_escape(context.ai_error)}"
            )
            lines.append("")
        elif ai is not None and getattr(ai, "systems", None):
            for system in ai.systems:
                label = str(system.get("label") or "Projeto")
                lines.append(f"### {_md_escape(label)}")
                lines.append("")
                lines.append(
                    f"**Total:** {system.get('total', 0)} impedimentos | "
                    f"**Pendentes:** {system.get('pending', 0)} | "
                    f"**Em acompanhamento:** {system.get('tracking', 0)} | "
                    f"**Resolvidos:** {system.get('resolved', 0)}."
                )
                lines.append("")
                lines.append("**Principais pontos:**")
                bullets = system.get("summary_bullets") or []
                if bullets:
                    for item in bullets:
                        lines.append(f"- {_md_escape(str(item))}")
                else:
                    lines.append("_Sem informações suficientes para resumir este sistema._")
                lines.append("")
                actions = system.get("suggested_actions") or []
                if actions:
                    lines.append("**Ações sugeridas (IA):**")
                    for item in actions:
                        lines.append(f"- {_md_escape(str(item))}")
                    lines.append("")
                refs = system.get("evidence_work_item_ids") or []
                if refs:
                    refs_text = ", ".join(f"#{wid}" for wid in refs[:30])
                    lines.append(f"**Referências:** {refs_text}")
                    lines.append("")

            if ai.executive_conclusion:
                lines.append("## Conclusão gerencial")
                lines.append("")
                for item in ai.executive_conclusion:
                    lines.append(f"- {_md_escape(str(item))}")
                lines.append("")

            lines.append(
                "_Conteúdo gerado com apoio de IA a partir dos registros exportados; "
                "sugestões não substituem decisão gerencial._"
            )
            lines.append("")

    text = "\n".join(lines).strip() + "\n"
    buffer = BytesIO(text.encode("utf-8"))
    buffer.seek(0)
    return buffer