from datetime import date

from app.services.project_tracking.catalog import ProjectScope
from app.services.project_tracking.impediment_center.logic import (
    PLACEHOLDER_COMMENT,
    IterationWindow,
    apply_to_store,
    build_incidents,
    classify_comment,
    eligible_iterations,
    initiative_scopes,
    matches_period,
    matches_prior,
    plan_upsert,
    public_error,
    run_scope_loop,
    stable_key,
    summarize,
)


STORY_5660 = (
    "Atividade com impedimento devido à indisponibilidade da consulta de expedientes "
    "e processos no CIA, impossibilitando a realização dos testes dos desenvolvimentos implementados."
)


def _comment(**overrides):
    base = {
        "work_item_id": 5660,
        "work_item_type": "User Story",
        "work_item_title": "Padronizar ações e status da pré-conferência",
        "azure_url": "https://azure-devops.tjmt.jus.br/NucleoIA/example/5660",
        "parent_work_item_id": None,
        "parent_title": None,
        "comment_id": 9001,
        "author": "Tayllisy Kristiny Cruz Silva de Oliveira",
        "created_at": "2026-11-23T14:24:00Z",
        "text": STORY_5660,
    }
    base.update(overrides)
    return base


def test_story_5660_keeps_original_comment_author_and_is_not_invented() -> None:
    incidents = build_incidents([_comment()], field_label="Sim", story={"work_item_id": 5660, "work_item_title": "US"})
    assert len(incidents) == 1
    incident = incidents[0]
    assert incident.comment_text == STORY_5660
    assert incident.comment_author == "Tayllisy Kristiny Cruz Silva de Oliveira"
    assert incident.comment_created_at == "2026-11-23T14:24:00Z"
    assert incident.work_item_id == 5660
    assert incident.source_kind == "comment"
    assert "wi:5660" in incident.evidence_ids


def test_absence_pr_and_resolution_are_not_new_impediments() -> None:
    assert classify_comment("Rafael Olegário aprovou pull request 7713") == "unrelated"
    assert classify_comment("Não houve impedimento nesta atividade.") == "resolution"
    assert classify_comment("Impedimento resolvido e testes retomados.") == "resolution"
    assert classify_comment("Existe risco de impedimento caso a integração atrase.") == "risk"
    incidents = build_incidents(
        [
            _comment(comment_id=1, text="Rafael Olegário aprovou pull request 7713", author="Rafael"),
            _comment(comment_id=2, text="Não houve impedimento nesta atividade.", author="Ana"),
            _comment(comment_id=3, text="Impedimento resolvido e testes retomados.", author="Ana"),
        ],
        field_label=None,
        story=None,
    )
    assert incidents == []


def test_distinct_comments_on_same_story_stay_separate() -> None:
    incidents = build_incidents(
        [
            _comment(comment_id=1, text="Impedimento: consulta do CIA indisponível."),
            _comment(
                comment_id=2,
                created_at="2026-11-24T10:00:00Z",
                text="Impedimento diferente: falta de acesso ao ambiente de homologação da arrecadação.",
            ),
        ],
        field_label=None,
        story=None,
    )
    assert len(incidents) == 2
    assert incidents[0].work_item_id == incidents[1].work_item_id


def test_complementary_comment_links_to_existing_incident() -> None:
    incidents = build_incidents(
        [
            _comment(comment_id=1, text="Impedimento: consulta do CIA indisponível para os testes."),
            _comment(
                comment_id=2,
                created_at="2026-11-24T10:00:00Z",
                text="Ainda permanece o mesmo impedimento da consulta do CIA indisponível.",
            ),
        ],
        field_label=None,
        story=None,
    )
    assert len(incidents) == 1
    assert incidents[0].related[0]["anchor"] == "c:2"


def test_field_without_comment_uses_placeholder_and_no_author() -> None:
    incidents = build_incidents(
        [],
        field_label="Teve impedimento na homologação",
        story={"work_item_id": 100, "work_item_title": "História", "azure_url": "https://example/100"},
    )
    assert len(incidents) == 1
    assert incidents[0].comment_text == PLACEHOLDER_COMMENT
    assert incidents[0].comment_author is None
    assert incidents[0].source_kind == "field"


def test_boolean_field_with_absence_comment_does_not_open_impediment() -> None:
    incidents = build_incidents(
        [_comment(text="Não houve impedimento nesta atividade.", author="Ana")],
        field_label="Sim",
        story={"work_item_id": 5660, "work_item_title": "US"},
    )
    assert incidents == []


def test_stable_key_includes_collection_and_project() -> None:
    left = stable_key("NucleoIA", "Inteligência Artificial", 5660, "c:1")
    right = stable_key("DAPI", "Inteligência Artificial", 5660, "c:1")
    assert left != right


def test_current_month_keeps_only_active_overlapping_sprint() -> None:
    today = date(2026, 11, 25)
    iterations = [
        IterationWindow("IA\\Sprint 1", "Sprint 1", date(2026, 11, 2), date(2026, 11, 16)),
        IterationWindow("IA\\Sprint 2", "Sprint 2", date(2026, 11, 17), date(2026, 12, 1)),
    ]
    selected = eligible_iterations(iterations, year=2026, month=11, today=today)
    assert [item.name for item in selected] == ["Sprint 2"]


def test_previous_month_includes_closed_overlapping_sprint() -> None:
    today = date(2026, 11, 25)
    iterations = [
        IterationWindow("IA\\Sprint 1", "Sprint 1", date(2026, 11, 2), date(2026, 11, 16)),
    ]
    selected = eligible_iterations(iterations, year=2026, month=11, today=date(2026, 12, 2))
    assert [item.name for item in selected] == ["Sprint 1"]
    assert eligible_iterations(iterations, year=2026, month=10, today=today) == []


def test_resync_does_not_reopen_or_duplicate() -> None:
    incoming = {
        "stable_key": "NucleoIA::Inteligência Artificial::5660::c:1",
        "azure_status": "active",
        "comment_text": STORY_5660,
        "comment_author": "Tayllisy Kristiny Cruz Silva de Oliveira",
        "comment_created_at": "2026-11-23T14:24:00Z",
        "related": [],
        "recurrence_hint": False,
    }
    store: dict[str, dict] = {}
    assert apply_to_store(store, incoming) == "create"
    store[incoming["stable_key"]]["management_status"] = "resolved"
    store[incoming["stable_key"]]["resolved_by"] = "Gestor"
    store[incoming["stable_key"]]["latest_observation"] = "Testes retomados."
    assert apply_to_store(store, incoming) == "update"
    kept = store[incoming["stable_key"]]
    assert kept["management_status"] == "resolved"
    assert kept["resolved_by"] == "Gestor"
    assert kept["latest_observation"] == "Testes retomados."
    assert len(store) == 1


def test_new_evidence_after_resolution_flags_recurrence_without_reopening() -> None:
    existing = {
        "management_status": "resolved",
        "azure_status": "resolved_in_source",
        "recurrence_suspected": False,
        "related": [],
        "comment_text": STORY_5660,
        "comment_author": "Tayllisy",
        "comment_created_at": "2026-11-23T14:24:00Z",
    }
    incoming = {
        "azure_status": "active",
        "comment_text": STORY_5660,
        "comment_author": "Tayllisy",
        "comment_created_at": "2026-11-23T14:24:00Z",
        "related": [{"anchor": "c:2", "text": "O impedimento voltou novamente.", "kind": "update"}],
        "recurrence_hint": True,
    }
    plan = plan_upsert(existing, incoming)
    assert plan["action"] == "update"
    assert plan["management_status"] == "resolved"
    assert plan["recurrence_suspected"] is True
    assert "recurrence_suspected" in plan["events"]


def test_open_item_from_previous_month_stays_in_prior_filter() -> None:
    row = {
        "management_status": "pending",
        "sprint_start": date(2026, 10, 5),
        "sprint_finish": date(2026, 10, 16),
        "current_sprint_start": date(2026, 10, 5),
        "current_sprint_finish": date(2026, 10, 16),
        "comment_on": date(2026, 10, 8),
        "identified_on": date(2026, 10, 8),
    }
    assert matches_period(row, 2026, 11) is False
    assert matches_prior(row, 2026, 11) is True
    assert matches_period(row, 2026, 10) is True


def test_indicators_follow_persisted_rows() -> None:
    rows = [
        {
            "management_status": "pending",
            "initiative_label": "Protocolo-PAV",
            "scope_key": "a",
            "organization": "NucleoIA",
            "team_project": "IA",
            "work_item_id": 1,
            "comment_on": date(2026, 11, 16),
            "identified_on": date(2026, 11, 16),
            "resolved_on": None,
        },
        {
            "management_status": "resolved",
            "initiative_label": "Protocolo-PAV",
            "scope_key": "a",
            "organization": "NucleoIA",
            "team_project": "IA",
            "work_item_id": 2,
            "comment_on": date(2026, 11, 1),
            "identified_on": date(2026, 11, 1),
            "resolved_on": date(2026, 11, 6),
        },
    ]
    summary = summarize(rows, today=date(2026, 11, 25))
    assert summary["total"] == 2
    assert summary["pending"] == 1
    assert summary["resolved"] == 1
    assert summary["impacted_projects"] == 1
    assert summary["avg_resolution_days"] == 5
    assert summary["oldest_open_days"] == 9
    assert summary["by_project"][0]["label"] == "Protocolo-PAV"


def test_scope_failure_preserves_other_projects() -> None:
    def process(label: str) -> dict:
        if label == "NiaHub":
            raise RuntimeError("pat=secret timeout")
        return {"created": 1, "sprints": 1, "work_items": 3, "comments": 4}

    summary = run_scope_loop(["Protocolo-PAV", "NiaHub", "Arrecadação"], process)
    assert summary["projects_consulted"] == ["Protocolo-PAV", "Arrecadação"]
    assert summary["failures"][0]["label"] == "NiaHub"
    assert "pat" not in summary["failures"][0]["message"].casefold()
    assert summary["new_impediments"] == 2
    assert summary["complete"] is False


def test_public_error_hides_credentials() -> None:
    assert "segredo" not in public_error(RuntimeError("Authorization Bearer segredo")).casefold()


def test_initiative_scopes_do_not_collapse_areas_into_team_project() -> None:
    scopes = [
        ProjectScope("org::IA::*", "Inteligência Artificial", "Inteligência Artificial", None, "NucleoIA"),
        ProjectScope("org::IA::Protocolo-PAV", "Protocolo-PAV", "Inteligência Artificial", "IA\\Protocolo-PAV", "NucleoIA"),
        ProjectScope("org::Hannah::*", "Hannah", "Hannah", None, "NucleoIA"),
    ]
    selected = initiative_scopes(scopes)
    assert [item.label for item in selected] == ["Protocolo-PAV", "Hannah"]


def test_delivery_and_unblocked_notes_are_not_impediments() -> None:
    samples = [
        "Gate do motor desbloqueado e a suíte ficou verde.",
        "US implementada e homologada. Cenario INDISPONIVEL_SEM_DATA.",
        "Critérios satisfeitos. O controle impede a reintrodução de PII.",
        "Bugs do tour para corrigir quando tocarmos nesta US.",
    ]
    for sample in samples:
        assert build_incidents(
            [_comment(comment_id=1, text=sample)],
            field_label=None,
            story=None,
        ) == []
    assert classify_comment("Homologação E2E bloqueada pelo SRP.") == "impediment"
    assert classify_comment("Stack Docker: BLOQUEADA.") == "impediment"


def test_plan_upsert_create_starts_pending() -> None:
    plan = plan_upsert(None, {"azure_status": "active", "comment_text": "Impedimento no CIA.", "related": []})
    assert plan["management_status"] == "pending"
    assert plan["events"] == ["identified"]


def test_resync_keeps_discarded_status() -> None:
    incoming = {
        "stable_key": "NucleoIA::Inteligência Artificial::6201::c:1",
        "azure_status": "active",
        "comment_text": "BLOQUEIO EXTERNO no SRP.",
        "comment_author": "Dev",
        "comment_created_at": "2026-11-17T12:00:00Z",
        "related": [],
        "recurrence_hint": False,
    }
    store: dict[str, dict] = {}
    assert apply_to_store(store, incoming) == "create"
    store[incoming["stable_key"]]["management_status"] = "discarded"
    assert apply_to_store(store, incoming) == "update"
    assert store[incoming["stable_key"]]["management_status"] == "discarded"
    assert len(store) == 1


def test_comment_numeric_id_parses_anchor() -> None:
    from app.services.project_tracking.impediment_center.azure_reply import comment_numeric_id

    assert comment_numeric_id("c:5964") == 5964
    assert comment_numeric_id("field") is None


def test_build_reply_payload_mentions_author() -> None:
    from app.services.project_tracking.impediment_center.azure_reply import build_reply_payload

    class Stub:
        org_base = "https://azure.example/NucleoIA"

    payload = build_reply_payload(
        Stub(),
        author_identity={
            "id": "abc-123",
            "display_name": "Tayllisy Kristiny",
            "descriptor": "vssgp.SAMPLE",
            "url": "https://azure.example/NucleoIA/_apis/Identities/vssgp.SAMPLE",
        },
        message="CIA disponível novamente para testes.",
    )
    assert 'data-vss-mention="version:2.0,abc-123"' in payload["text"]
    assert "Tayllisy Kristiny" in payload["text"]
    assert "CIA disponível" in payload["text"]


def test_discarded_hidden_from_default_lists() -> None:
    from app.services.project_tracking.impediment_center.logic import situation_matches

    assert situation_matches("discarded", "all") is False
    assert situation_matches("discarded", "open") is False
    assert situation_matches("discarded", "discarded") is True
    assert situation_matches("pending", "all") is True
