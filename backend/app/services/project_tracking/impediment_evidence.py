from __future__ import annotations

import re
from datetime import datetime
from typing import Any, Iterator

from app.services.project_tracking.revisions import parse_azure_datetime
from app.services.project_tracking.story_consolidation import explicit_impediment_label

NO_IMPEDIMENT_DETAIL = (
    "Impedimento registrado no Azure DevOps, sem detalhamento identificado nas discussões."
)

_PULL_REQUEST_PATTERNS = (
    re.compile(r"\bpull\s*request\b", re.IGNORECASE),
    re.compile(r"\bPR\s*#?\d+", re.IGNORECASE),
    re.compile(r"\bmerged\b", re.IGNORECASE),
    re.compile(r"\bapproved\b", re.IGNORECASE),
    re.compile(r"\baprovou\b", re.IGNORECASE),
    re.compile(r"TF\d+", re.IGNORECASE),
    re.compile(r"completed\s+.*\s+into\s+", re.IGNORECASE),
)

_RESOLUTION_PATTERNS = (
    re.compile(r"impedimento\s+resolv", re.IGNORECASE),
    re.compile(r"impedimento\s+liber", re.IGNORECASE),
    re.compile(r"desbloque", re.IGNORECASE),
    re.compile(r"\bresolvido\b", re.IGNORECASE),
    re.compile(r"\bliberado\b", re.IGNORECASE),
    re.compile(r"sem\s+imped", re.IGNORECASE),
    re.compile(r"normalizad", re.IGNORECASE),
)


def is_pull_request_approval_comment(text: str) -> bool:
    sample = (text or "").strip()
    if not sample:
        return True
    hits = sum(1 for pattern in _PULL_REQUEST_PATTERNS if pattern.search(sample))
    return hits >= 1 and "imped" not in sample.casefold()


def is_impediment_comment(text: str) -> bool:
    sample = (text or "").strip()
    if not sample or is_pull_request_approval_comment(sample):
        return False
    return "imped" in sample.casefold()


def is_resolution_comment(text: str) -> bool:
    sample = (text or "").strip()
    if not sample:
        return False
    return any(pattern.search(sample) for pattern in _RESOLUTION_PATTERNS)


def _comment_sort_key(comment: dict) -> datetime:
    parsed = parse_azure_datetime(comment.get("created_at"))
    if parsed is None:
        return datetime.min.replace(tzinfo=None)
    if parsed.tzinfo is not None:
        return parsed.replace(tzinfo=None)
    return parsed


def _iter_sources(story: dict) -> Iterator[tuple[str, int, str | None, str | None, list[dict]]]:
    yield (
        "story",
        int(story["work_item_id"]),
        story.get("title"),
        story.get("azure_url"),
        list(story.get("comments") or []),
    )
    for task in story.get("tasks") or []:
        if task.get("work_item_id") is None:
            continue
        yield (
            "task",
            int(task["work_item_id"]),
            task.get("title"),
            task.get("azure_url"),
            list(task.get("comments") or []),
        )


def _field_signals_impediment(story: dict) -> str | None:
    return explicit_impediment_label(story.get("impediment_field"))


def _tag_signals_impediment(story: dict) -> str | None:
    for raw in story.get("tags") or []:
        tag = str(raw).strip()
        if tag and "imped" in tag.casefold():
            return tag
    return None


def _collect_comment_rows(story: dict) -> tuple[list[dict], list[dict]]:
    impediments: list[dict] = []
    resolutions: list[dict] = []
    for kind, work_item_id, title, azure_url, comments in _iter_sources(story):
        ordered = sorted(comments, key=_comment_sort_key)
        for comment in ordered:
            text = str(comment.get("text") or "").strip()
            if not text:
                continue
            author = str(comment.get("author") or "").strip() or None
            created_at = comment.get("created_at")
            row = {
                "work_item_id": work_item_id,
                "work_item_kind": kind,
                "work_item_title": title,
                "azure_url": azure_url,
                "author": author,
                "created_at": created_at,
                "text": text,
            }
            if is_pull_request_approval_comment(text):
                continue
            if is_resolution_comment(text):
                resolutions.append(row)
                continue
            if is_impediment_comment(text):
                impediments.append(row)
    return impediments, resolutions


def _resolution_status(
    field_label: str | None,
    impediments: list[dict],
    resolutions: list[dict],
) -> tuple[str, str | None]:
    if not impediments and field_label:
        lowered = field_label.casefold()
        if lowered in {"não", "nao", "none"} or "sem imped" in lowered:
            return "resolved", None
        return "active", None

    if not impediments:
        return "unknown", None

    last_impediment = max(impediments, key=lambda row: _comment_sort_key(row))
    last_impediment_at = _comment_sort_key(last_impediment)
    later_resolution: dict | None = None
    for item in resolutions:
        if _comment_sort_key(item) >= last_impediment_at:
            later_resolution = item
    if later_resolution is not None:
        return "resolved", later_resolution.get("text")
    if field_label:
        lowered = field_label.casefold()
        if lowered in {"não", "nao"}:
            return "resolved", None
    return "active", None


def _legacy_summary(
    field_label: str | None,
    tag_label: str | None,
    evidences: list[dict],
) -> str:
    if evidences:
        first = evidences[0]
        author = first.get("author") or "autor não identificado"
        text = str(first.get("text") or "")
        if len(text) > 240:
            text = text[:239] + "…"
        return f"Comentário de {author}: {text}"
    if field_label:
        return field_label
    if tag_label:
        return f"Tag: {tag_label}"
    return "Impedimento registrado"


def build_story_impediment_record(story: dict) -> dict | None:
    field_label = _field_signals_impediment(story)
    tag_label = _tag_signals_impediment(story)
    evidences, resolutions = _collect_comment_rows(story)
    if not field_label and not tag_label and not evidences:
        return None

    resolution_status, resolution_summary = _resolution_status(field_label, evidences, resolutions)
    detail_missing = bool((field_label or tag_label) and not evidences)

    return {
        "work_item_id": int(story["work_item_id"]),
        "title": story.get("title"),
        "azure_url": story.get("azure_url"),
        "impediment_field": field_label,
        "tag": tag_label,
        "resolution_status": resolution_status,
        "resolution_summary": resolution_summary,
        "detail_missing": detail_missing,
        "detail_note": NO_IMPEDIMENT_DETAIL if detail_missing else None,
        "evidences": evidences,
        "description": _legacy_summary(field_label, tag_label, evidences),
    }


def merge_explicit_impediment(existing: dict, incoming: dict, *, sprint_name: str | None, assignee: str | None) -> dict:
    merged = dict(existing)
    if sprint_name:
        names = list(merged.get("sprint_names") or [])
        if sprint_name not in names:
            names.append(sprint_name)
        merged["sprint_names"] = names
    if assignee and not merged.get("story_assignee"):
        merged["story_assignee"] = assignee

    seen: set[tuple[Any, ...]] = set()
    combined: list[dict] = []
    for source in (merged.get("evidences") or []) + (incoming.get("evidences") or []):
        key = (
            source.get("work_item_id"),
            source.get("created_at"),
            source.get("text"),
        )
        if key in seen:
            continue
        seen.add(key)
        combined.append(source)
    combined.sort(key=_comment_sort_key)
    merged["evidences"] = combined
    merged["detail_missing"] = bool(
        (merged.get("impediment_field") or merged.get("tag")) and not combined
    )
    merged["detail_note"] = NO_IMPEDIMENT_DETAIL if merged["detail_missing"] else None
    merged["description"] = _legacy_summary(
        merged.get("impediment_field"),
        merged.get("tag"),
        combined,
    )

    statuses = {merged.get("resolution_status"), incoming.get("resolution_status")}
    if "active" in statuses:
        merged["resolution_status"] = "active"
        merged["resolution_summary"] = None
    elif "unknown" in statuses and "resolved" in statuses:
        merged["resolution_status"] = "unknown"
    elif "resolved" in statuses:
        merged["resolution_status"] = "resolved"
        merged["resolution_summary"] = incoming.get("resolution_summary") or merged.get("resolution_summary")
    return merged