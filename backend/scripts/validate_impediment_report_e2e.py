"""Validação ponta a ponta do relatório de impedimentos (API + conteúdo)."""
from __future__ import annotations

import sys
from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.database import SessionLocal
from app.main import app
from app.services.project_tracking.impediment_center.report_builder import (
    ReportRequest,
    build_report_context,
    count_report_impediments,
    default_sprint_selection,
)
from app.services.project_tracking.impediment_center.report_excel import build_impediment_report_excel
from app.services.project_tracking.impediment_center.report_markdown import build_impediment_report_markdown
from app.services.project_tracking.impediment_center.report_pdf import build_impediment_report_pdf
from app.services.project_tracking.impediment_center.report_sprints import list_report_sprints


def fail(message: str) -> None:
    print(f"FALHA: {message}")
    sys.exit(1)


def ok(message: str) -> None:
    print(f"OK: {message}")


def main() -> None:
    year, month = 2026, 11
    db = SessionLocal()
    try:
        sprints = list_report_sprints(db, year=year, month=month)
        if not sprints:
            fail("Nenhuma sprint retornada para nov/2026.")
        ok(f"{len(sprints)} sprints listadas")

        ranked = sorted(sprints, key=lambda item: -(item.get("impediment_count") or 0))
        with_data = [item for item in ranked if (item.get("impediment_count") or 0) > 0]
        keys_active = default_sprint_selection(sprints, year, month)
        keys_multi = keys_active[:2] if len(keys_active) >= 2 else keys_active[:1]
        if with_data:
            keys_multi = list(
                dict.fromkeys([with_data[0]["sprint_key"], *(keys_multi or [])])
            )[:3]
        if len(sprints) >= 3:
            closed = [item for item in sprints if item.get("status") == "closed"]
            if closed:
                keys_multi = list(dict.fromkeys([*keys_multi, closed[0]["sprint_key"]]))[:3]

        if not keys_multi:
            keys_multi = [sprints[0]["sprint_key"]]

        request = ReportRequest(year=year, month=month, sprint_keys=keys_multi, situation="all")
        preview_count = count_report_impediments(db, request, sprint_meta=sprints)
        context = build_report_context(db, request, sprint_meta=sprints)
        main_count = len(context.main_rows)

        if preview_count != main_count and not request.include_prior_pending:
            fail(f"Preview ({preview_count}) diverge do contexto ({main_count}).")
        ok(f"Contagem coerente: {main_count} impedimento(s) em {len(keys_multi)} sprint(s)")

        open_request = ReportRequest(
            year=year,
            month=month,
            sprint_keys=keys_multi,
            situation="open",
        )
        open_context = build_report_context(db, open_request, sprint_meta=sprints)
        for row in open_context.main_rows:
            if row.get("management_status") not in {"pending", "tracking"}:
                fail("Filtro 'open' incluiu status inválido.")
        ok(f"Filtro abertos: {len(open_context.main_rows)} registro(s)")

        ids = [row.get("work_item_id") for row in context.main_rows]
        if len(ids) != len(set(ids)):
            fail("Duplicidade de work item no mesmo relatório.")
        ok("Sem duplicidade de impedimentos no recorte")

        xlsx = build_impediment_report_excel(context)
        wb = load_workbook(BytesIO(xlsx.getvalue()))
        for sheet in ("Resumo executivo", "Impedimentos", "Parâmetros"):
            if sheet not in wb.sheetnames:
                fail(f"Aba Excel ausente: {sheet}")
        ok("Excel com 3 abas")

        pdf = build_impediment_report_pdf(context)
        if not pdf.getvalue().startswith(b"%PDF"):
            fail("PDF inválido.")
        ok(f"PDF gerado ({len(pdf.getvalue())} bytes)")

        md = build_impediment_report_markdown(context)
        text = md.getvalue().decode("utf-8")
        for heading in (
            "# Relatório de Impedimentos dos Projetos",
            "## 1. Resumo executivo",
            "## 2. Impedimentos por projeto",
            "## 3. Detalhamento dos impedimentos",
            "## 5. Pontos de atenção gerencial",
            "## 6. Cobertura e limitações",
        ):
            if heading not in text:
                fail(f"Markdown sem seção: {heading}")
        ok(f"Markdown gerado ({len(text)} caracteres)")

        metrics = context.metrics
        if metrics.get("total") != len([r for r in context.main_rows if r.get("management_status") != "discarded"]):
            fail("Total do resumo não confere com linhas do relatório.")
        ok("Indicadores do resumo alinhados aos registros")

        if context.limitations and "DAPI" in " ".join(context.collections).upper():
            joined = " ".join(context.limitations).casefold()
            if "temouteveimpedimento" not in joined and "tf51535" not in joined and "parcial" not in joined:
                print("AVISO: DAPI no escopo mas nenhum aviso explícito de limitação conhecida.")
        ok("Checagem de limitações concluída")
    finally:
        db.close()

    client = TestClient(app)
    response = client.get(f"/api/projects/impediments/report/sprints?year={year}&month={month}")
    if response.status_code != 200:
        fail(f"GET sprints HTTP {response.status_code}")
    payload = response.json()
    if not payload.get("sprints"):
        fail("API sprints vazia.")
    ok("GET /report/sprints")

    body = {
        "year": year,
        "month": month,
        "sprint_keys": keys_multi,
        "situation": "all",
        "include_azure_comments": True,
        "include_management_notes": True,
        "include_prior_pending": False,
    }
    preview = client.post("/api/projects/impediments/report/preview", json=body)
    if preview.status_code != 200:
        fail(f"POST preview HTTP {preview.status_code}")
    if preview.json().get("impediment_count") != main_count:
        fail("API preview diverge do builder.")
    ok("POST /report/preview")

    for fmt, mime_fragment in (("md", "markdown"), ("xlsx", "spreadsheet"), ("pdf", "pdf")):
        export = client.post("/api/projects/impediments/report/export", json={**body, "format": fmt})
        if export.status_code != 200:
            fail(f"POST export {fmt} HTTP {export.status_code}")
        ctype = export.headers.get("content-type", "").casefold()
        if fmt == "md" and "markdown" not in ctype and "text" not in ctype:
            fail(f"Content-Type inesperado para md: {ctype}")
        if fmt != "md" and mime_fragment not in ctype:
            fail(f"Content-Type inesperado para {fmt}")
        if len(export.content) < 50:
            fail(f"Export {fmt} vazio.")
        ok(f"POST /report/export format={fmt} ({len(export.content)} bytes)")

    empty = client.post("/api/projects/impediments/report/export", json={**body, "sprint_keys": [], "format": "md"})
    if empty.status_code != 422:
        fail("Export sem sprint deveria retornar 422.")
    ok("Validação: export bloqueado sem sprint")

    print("\n=== Validação completa: SUCESSO ===")


if __name__ == "__main__":
    main()