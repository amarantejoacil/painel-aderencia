from app.services.project_tracking.impediment_evidence import (
    NO_IMPEDIMENT_DETAIL,
    build_story_impediment_record,
    is_pull_request_approval_comment,
)


def test_pr_comment_is_not_impediment() -> None:
    assert is_pull_request_approval_comment("Rafael Olegário aprovou pull request 7713")
    assert not is_pull_request_approval_comment("Atividade com impedimento devido à indisponibilidade do CIA")


def test_story_5660_style_comment() -> None:
    story = {
        "work_item_id": 5660,
        "title": "Padronizar ações e status da pré-conferência",
        "azure_url": "https://example.test/5660",
        "impediment_field": "Sim",
        "tags": [],
        "comments": [
            {
                "author": "Tayllisy Kristiny Cruz Silva de Oliveira",
                "created_at": "2026-09-15T14:30:00Z",
                "text": (
                    "Atividade com impedimento devido à indisponibilidade da consulta de expedientes "
                    "e processos no CIA, impossibilitando a realização dos testes dos desenvolvimentos implementados."
                ),
            }
        ],
        "tasks": [],
    }
    record = build_story_impediment_record(story)
    assert record is not None
    assert len(record["evidences"]) == 1
    assert record["evidences"][0]["author"] == "Tayllisy Kristiny Cruz Silva de Oliveira"
    assert "CIA" in record["evidences"][0]["text"]
    assert record["detail_missing"] is False


def test_field_without_discussion_detail_note() -> None:
    story = {
        "work_item_id": 100,
        "title": "História",
        "azure_url": "https://example.test/100",
        "impediment_field": "Teve impedimento na homologação",
        "tags": [],
        "comments": [],
        "tasks": [],
    }
    record = build_story_impediment_record(story)
    assert record is not None
    assert record["detail_missing"] is True
    assert record["detail_note"] == NO_IMPEDIMENT_DETAIL
    assert record["evidences"] == []


def test_task_comment_is_attributed_to_task() -> None:
    story = {
        "work_item_id": 50,
        "title": "US",
        "azure_url": "https://example.test/50",
        "impediment_field": None,
        "tags": [],
        "comments": [],
        "tasks": [
            {
                "work_item_id": 501,
                "title": "Task testes",
                "azure_url": "https://example.test/501",
                "comments": [
                    {
                        "author": "Dev Um",
                        "created_at": "2026-08-01T10:00:00Z",
                        "text": "Impedimento: ambiente fora do ar.",
                    }
                ],
            }
        ],
    }
    record = build_story_impediment_record(story)
    assert record is not None
    assert record["evidences"][0]["work_item_kind"] == "task"
    assert record["evidences"][0]["work_item_id"] == 501