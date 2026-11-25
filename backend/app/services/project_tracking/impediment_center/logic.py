from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timezone

from app.services.project_tracking.catalog import ProjectScope
from app.services.project_tracking.dates import CUIABA, month_bounds, periods_intersect, sprint_status
from app.services.project_tracking.impediment_evidence import (
    is_pull_request_approval_comment,
    is_resolution_comment,
)
from app.services.project_tracking.sprint_scope import sprint_matches_area

PLACEHOLDER_COMMENT = (
    "Impedimento sinalizado no Azure DevOps, sem comentário explicativo identificado."
)

_ABSENCE = re.compile(
    r"(sem impediment|n[aã]o houve impediment|nenhum impediment|n[aã]o teve impediment|"
    r"n[aã]o h[aá] impediment|aus[eê]ncia de impediment|sem registro de impediment)",
    re.IGNORECASE,
)
_RISK = re.compile(
    r"(\briscos?\b|poss[ií]vel imped|hipot[eé]t|caso haja|se houver|pode ocorrer|eventual imped)",
    re.IGNORECASE,
)
_ACTIVE_BLOCK = re.compile(
    r"(?<!des)bloquead[oa]s?\s+pel[oa]\b|"
    r"bloqueio externo|"
    r"pend[eê]ncia bloqueante|"
    r"(?:^|[.\n;]\s*|:\s*)(?<!des)bloquead[oa]\b|"
    r"impossibilit|"
    r"sem acesso|falta de acesso|fora do ar|"
    r"indisponibilidade d[eoa]s?\b|"
    r"recusando o token|invalid_token",
    re.IGNORECASE | re.MULTILINE,
)
_EXPLICIT_IMPEDIMENT = re.compile(r"\bimpediment", re.IGNORECASE)
_FUTURE_WORK = re.compile(
    r"(quando tocarmos|para corrigir quando|achados no porte|bugs? d[oa]\b)",
    re.IGNORECASE,
)
_ANCHOR_STOP = {"GATES", "EXIT", "AOT", "PAV", "DEV", "TASK", "BUG", "HTTP", "JSON", "JWT", "OK"}
_CONTINUATION = re.compile(
    r"\b(continua|ainda|permanece|segue|atualiza[cç][aã]o|mesmo impedimento|mesmo problema)\b",
    re.IGNORECASE,
)
_RECURRENCE = re.compile(
    r"\b(voltou|novamente|reincid|retornou|ocorreu de novo|outra vez)\b",
    re.IGNORECASE,
)
_WEAK = re.compile(
    r"(depend[eê]ncia|aguardando (retorno|informa|equipe|[aá]rea|demanda))",
    re.IGNORECASE,
)
_BOOLEAN_FIELD = {"sim", "yes", "true", "1"}
_NEGATIVE_FIELD = {"", "não", "nao", "none", "no", "false", "0", "n/a", "na"}


def plain_text(value: str | None) -> str:
    text = re.sub(r"<[^>]+>", " ", value or "")
    text = html.unescape(text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_text(value: str | None) -> str:
    return re.sub(r"\s+", " ", plain_text(value).casefold()).strip()


def content_hash(value: str) -> str:
    return hashlib.sha256(normalize_text(value).encode("utf-8")).hexdigest()


def comment_anchor(comment_id: str | int | None, text: str) -> str:
    if comment_id is not None and str(comment_id).strip():
        return f"c:{str(comment_id).strip()}"
    return f"h:{content_hash(text)[:20]}"


def stable_key(organization: str, team_project: str, work_item_id: int, anchor: str) -> str:
    return f"{organization.strip()}::{team_project.strip()}::{int(work_item_id)}::{anchor}"


def public_error(exc: BaseException) -> str:
    text = " ".join(str(exc).split())
    lowered = text.casefold()
    if any(token in lowered for token in ("pat", "authorization", "api key", "api_key", "bearer ")):
        return "Falha de autenticação na consulta ao Azure DevOps."
    if len(text) > 240:
        return text[:237] + "..."
    return text or "Falha ao consultar o projeto."


def cuiaba_today(now: datetime | None = None) -> date:
    moment = now or datetime.now(timezone.utc)
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(CUIABA).date()


def cuiaba_date(moment: datetime | None) -> date | None:
    if moment is None:
        return None
    aware = moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)
    return aware.astimezone(CUIABA).date()


def days_between(start: date | None, end: date | None) -> int | None:
    if start is None or end is None:
        return None
    return max((end - start).days, 0)


@dataclass(frozen=True)
class IterationWindow:
    path: str
    name: str
    start: date
    finish: date


def eligible_iterations(
    iterations: list[IterationWindow],
    *,
    year: int,
    month: int,
    today: date,
) -> list[IterationWindow]:
    month_start, month_end = month_bounds(year, month)
    current_month = (today.year, today.month) == (year, month)
    chosen: list[IterationWindow] = []
    for item in iterations:
        if not periods_intersect(item.start, item.finish, month_start, month_end):
            continue
        if current_month and sprint_status(item.start, item.finish, today=today) != "active":
            continue
        chosen.append(item)
    return chosen


def iteration_in_scope(iteration_path: str, team_project: str, area_path: str | None) -> bool:
    if not area_path:
        return True
    return sprint_matches_area(
        sprint_path=iteration_path,
        team_project=team_project,
        area_path=area_path,
    )


def initiative_scopes(scopes: list[ProjectScope]) -> list[ProjectScope]:
    parents = {item.team_project for item in scopes if item.area_path}
    selected: list[ProjectScope] = []
    for item in scopes:
        if item.area_path:
            selected.append(item)
        elif item.team_project not in parents:
            selected.append(item)
    return selected


def field_signal(raw: object) -> str | None:
    if isinstance(raw, bool):
        return "Sim" if raw else None
    if isinstance(raw, (int, float)) and not isinstance(raw, bool):
        return f"Horas de impedimento: {raw}" if raw > 0 else None
    if raw is None:
        return None
    text = str(raw).strip()
    lowered = text.casefold()
    if lowered in _NEGATIVE_FIELD:
        return None
    if lowered in _BOOLEAN_FIELD:
        return "Sim"
    if "imped" in lowered or "bloque" in lowered:
        return text
    return None


def first_field_signal(fields: dict, references: list[str]) -> str | None:
    for reference in references:
        signal = field_signal(fields.get(reference))
        if signal:
            return signal
    return None


def has_explicit_impediment(text: str) -> bool:
    return bool(_EXPLICIT_IMPEDIMENT.search(plain_text(text)))


def has_active_block(text: str) -> bool:
    return bool(_ACTIVE_BLOCK.search(plain_text(text)))


def classify_comment(text: str) -> str:
    sample = plain_text(text)
    if not sample or is_pull_request_approval_comment(sample):
        return "unrelated"
    if _ABSENCE.search(sample):
        return "resolution"
    if is_resolution_comment(sample) and not has_active_block(sample):
        return "resolution"
    if _RISK.search(sample) and not has_active_block(sample):
        return "risk"
    if _FUTURE_WORK.search(sample) and not has_explicit_impediment(sample) and not has_active_block(sample):
        return "unrelated"
    if _CONTINUATION.search(sample) and (has_explicit_impediment(sample) or has_active_block(sample) or len(sample) < 280):
        return "continuation"
    if has_explicit_impediment(sample) or has_active_block(sample):
        return "impediment"
    if _WEAK.search(sample):
        return "ambiguous"
    return "unrelated"


def _topic_anchors(text: str) -> set[str]:
    return {token for token in re.findall(r"\b[A-Z]{3,}\b", text) if token not in _ANCHOR_STOP}


def _tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]{4,}", normalize_text(text)))


def texts_similar(left: str, right: str) -> bool:
    a = _tokens(left)
    b = _tokens(right)
    if not a or not b:
        return False
    return len(a & b) / min(len(a), len(b)) >= 0.6


@dataclass
class Incident:
    anchor: str
    work_item_id: int
    work_item_type: str | None
    work_item_title: str | None
    azure_url: str | None
    parent_work_item_id: int | None
    parent_title: str | None
    comment_text: str
    comment_author: str | None
    comment_created_at: str | None
    source_kind: str
    azure_status: str
    related: list[dict] = field(default_factory=list)
    evidence_ids: list[str] = field(default_factory=list)
    recurrence_hint: bool = False

    def as_dict(self) -> dict:
        return {
            "anchor": self.anchor,
            "work_item_id": self.work_item_id,
            "work_item_type": self.work_item_type,
            "work_item_title": self.work_item_title,
            "azure_url": self.azure_url,
            "parent_work_item_id": self.parent_work_item_id,
            "parent_title": self.parent_title,
            "comment_text": self.comment_text,
            "comment_author": self.comment_author,
            "comment_created_at": self.comment_created_at,
            "source_kind": self.source_kind,
            "azure_status": self.azure_status,
            "related": self.related,
            "evidence_ids": self.evidence_ids,
            "recurrence_hint": self.recurrence_hint,
        }


def _sort_key(comment: dict) -> str:
    return str(comment.get("created_at") or "")


def _related_row(comment: dict, kind: str) -> dict:
    text = plain_text(comment.get("text"))
    anchor = comment_anchor(comment.get("comment_id"), text)
    return {
        "anchor": anchor,
        "author": (str(comment.get("author") or "").strip() or None),
        "created_at": comment.get("created_at"),
        "text": text,
        "kind": kind,
        "work_item_id": comment.get("work_item_id"),
    }


def _new_incident(comment: dict, *, azure_status: str = "active") -> Incident:
    text = plain_text(comment.get("text"))
    anchor = comment_anchor(comment.get("comment_id"), text)
    work_item_id = int(comment["work_item_id"])
    return Incident(
        anchor=anchor,
        work_item_id=work_item_id,
        work_item_type=comment.get("work_item_type"),
        work_item_title=comment.get("work_item_title"),
        azure_url=comment.get("azure_url"),
        parent_work_item_id=comment.get("parent_work_item_id"),
        parent_title=comment.get("parent_title"),
        comment_text=text,
        comment_author=(str(comment.get("author") or "").strip() or None),
        comment_created_at=comment.get("created_at"),
        source_kind="comment",
        azure_status=azure_status,
        evidence_ids=[anchor, f"wi:{work_item_id}"],
        recurrence_hint=bool(_RECURRENCE.search(text)),
    )


def _incidents_for_item(comments: list[dict], resolve_ambiguous) -> list[Incident]:
    incidents: list[Incident] = []
    ordered = sorted(comments, key=_sort_key)
    for comment in ordered:
        text = plain_text(comment.get("text"))
        if not text:
            continue
        kind = classify_comment(text)
        if kind == "ambiguous":
            resolved = resolve_ambiguous(text) if resolve_ambiguous else None
            kind = resolved or "unrelated"
            if kind == "update":
                kind = "continuation"
        if kind in {"unrelated", "risk"}:
            continue
        if kind == "resolution":
            if incidents:
                incidents[-1].azure_status = "resolved_in_source"
                incidents[-1].related.append(_related_row(comment, "resolution"))
            continue
        if kind == "continuation" and incidents:
            incidents[-1].related.append(_related_row(comment, "update"))
            if _RECURRENCE.search(text):
                incidents[-1].recurrence_hint = True
            continue
        if kind == "continuation":
            if not has_explicit_impediment(text) and not has_active_block(text):
                continue
        elif kind != "impediment":
            continue
        anchors = _topic_anchors(text)
        similar = next(
            (
                item
                for item in incidents
                if texts_similar(item.comment_text, text)
                or (anchors and anchors & _topic_anchors(item.comment_text))
            ),
            None,
        )
        if similar is not None:
            similar.related.append(_related_row(comment, "update"))
            continue
        incident = _new_incident(comment)
        if any(item.azure_status == "resolved_in_source" for item in incidents) and (
            incident.recurrence_hint or any(texts_similar(item.comment_text, text) for item in incidents)
        ):
            incident.recurrence_hint = True
        incidents.append(incident)
    return incidents


def build_incidents(
    comments: list[dict],
    *,
    field_label: str | None,
    story: dict | None,
    resolve_ambiguous=None,
) -> list[Incident]:
    grouped: dict[int, list[dict]] = {}
    for comment in comments:
        if comment.get("work_item_id") is None:
            continue
        grouped.setdefault(int(comment["work_item_id"]), []).append(comment)
    incidents: list[Incident] = []
    for rows in grouped.values():
        incidents.extend(_incidents_for_item(rows, resolve_ambiguous))
    if not field_label or story is None:
        return incidents
    story_id = int(story["work_item_id"])
    if any(item.work_item_id == story_id and item.source_kind == "comment" for item in incidents):
        return incidents
    kinds = [classify_comment(plain_text(item.get("text"))) for item in comments if item.get("text")]
    boolean_field = field_label.casefold() in _BOOLEAN_FIELD
    if boolean_field and any(kind == "resolution" for kind in kinds) and not any(
        kind == "impediment" for kind in kinds
    ):
        return incidents
    azure_status = "resolved_in_source" if any(kind == "resolution" for kind in kinds) else "signaled"
    anchor = "field"
    incident = Incident(
        anchor=anchor,
        work_item_id=story_id,
        work_item_type=story.get("work_item_type") or "User Story",
        work_item_title=story.get("work_item_title"),
        azure_url=story.get("azure_url"),
        parent_work_item_id=None,
        parent_title=None,
        comment_text=PLACEHOLDER_COMMENT,
        comment_author=None,
        comment_created_at=None,
        source_kind="field",
        azure_status=azure_status,
        evidence_ids=[f"field:{story_id}", f"wi:{story_id}"],
    )
    for comment in comments:
        if classify_comment(plain_text(comment.get("text"))) == "resolution":
            incident.related.append(_related_row(comment, "resolution"))
    incidents.append(incident)
    return incidents


def plan_upsert(existing: dict | None, incoming: dict) -> dict:
    if existing is None:
        events = ["identified"]
        if incoming.get("recurrence_hint"):
            events.append("recurrence_suspected")
        return {
            "action": "create",
            "management_status": "pending",
            "azure_status": incoming.get("azure_status") or "active",
            "recurrence_suspected": bool(incoming.get("recurrence_hint")),
            "related": list(incoming.get("related") or []),
            "comment_text": incoming.get("comment_text") or "",
            "comment_author": incoming.get("comment_author"),
            "comment_created_at": incoming.get("comment_created_at"),
            "events": events,
        }
    known = {str(item.get("anchor")) for item in existing.get("related") or []}
    added = []
    for item in incoming.get("related") or []:
        if str(item.get("anchor")) not in known:
            added.append(item)
            known.add(str(item.get("anchor")))
    events: list[str] = []
    if added or (incoming.get("comment_text") and incoming.get("comment_text") != existing.get("comment_text")):
        events.append("evidence_updated")
    if existing.get("azure_status") != incoming.get("azure_status"):
        events.append("azure_status_changed")
    recurrence = bool(existing.get("recurrence_suspected"))
    if existing.get("management_status") == "resolved" and incoming.get("recurrence_hint") and added:
        recurrence = True
        events.append("recurrence_suspected")
    return {
        "action": "update",
        "management_status": existing.get("management_status") or "pending",
        "azure_status": incoming.get("azure_status") or existing.get("azure_status") or "active",
        "recurrence_suspected": recurrence,
        "related": list(existing.get("related") or []) + added,
        "comment_text": incoming.get("comment_text") or existing.get("comment_text") or "",
        "comment_author": incoming.get("comment_author") or existing.get("comment_author"),
        "comment_created_at": incoming.get("comment_created_at") or existing.get("comment_created_at"),
        "events": events,
    }


def apply_to_store(store: dict[str, dict], incoming: dict) -> str:
    key = incoming["stable_key"]
    plan = plan_upsert(store.get(key), incoming)
    if plan["action"] == "create":
        store[key] = {
            "stable_key": key,
            "management_status": "pending",
            "azure_status": plan["azure_status"],
            "recurrence_suspected": plan["recurrence_suspected"],
            "related": plan["related"],
            "comment_text": plan["comment_text"],
            "comment_author": plan["comment_author"],
            "comment_created_at": plan["comment_created_at"],
            "resolved_at": None,
            "resolved_by": None,
            "latest_observation": None,
        }
        return "create"
    current = store[key]
    current["azure_status"] = plan["azure_status"]
    current["recurrence_suspected"] = plan["recurrence_suspected"]
    current["related"] = plan["related"]
    current["comment_text"] = plan["comment_text"]
    current["comment_author"] = plan["comment_author"]
    current["comment_created_at"] = plan["comment_created_at"]
    return "update"


def mark_cross_sync_recurrence(incident: Incident, previous: list[dict]) -> None:
    if any(item.get("anchor") == incident.anchor for item in previous):
        return
    resolved = [
        item
        for item in previous
        if item.get("management_status") == "resolved" or item.get("azure_status") == "resolved_in_source"
    ]
    if not resolved:
        return
    if incident.recurrence_hint or any(texts_similar(incident.comment_text, item.get("comment_text") or "") for item in resolved):
        incident.recurrence_hint = True


def situation_matches(status: str, situation: str) -> bool:
    if situation == "all":
        return status != "discarded"
    if situation == "open":
        return status in {"pending", "tracking"}
    return status == situation


def _overlaps(start: date | None, finish: date | None, year: int, month: int) -> bool:
    if start is None or finish is None:
        return False
    month_start, month_end = month_bounds(year, month)
    return periods_intersect(start, finish, month_start, month_end)


def matches_period(row: dict, year: int, month: int) -> bool:
    if _overlaps(row.get("sprint_start"), row.get("sprint_finish"), year, month):
        return True
    if _overlaps(row.get("current_sprint_start"), row.get("current_sprint_finish"), year, month):
        return True
    month_start, month_end = month_bounds(year, month)
    for value in (row.get("comment_on"), row.get("identified_on")):
        if isinstance(value, date) and month_start <= value <= month_end:
            return True
    return False


def matches_prior(row: dict, year: int, month: int) -> bool:
    if row.get("management_status") not in {"pending", "tracking"}:
        return False
    if matches_period(row, year, month):
        return False
    anchor = row.get("comment_on") or row.get("identified_on")
    if not isinstance(anchor, date):
        return False
    month_start, _month_end = month_bounds(year, month)
    return anchor < month_start


def summarize(rows: list[dict], *, today: date) -> dict:
    pending = [row for row in rows if row.get("management_status") == "pending"]
    tracking = [row for row in rows if row.get("management_status") == "tracking"]
    resolved = [row for row in rows if row.get("management_status") == "resolved"]
    open_rows = pending + tracking
    impacted = {row.get("initiative_label") for row in open_rows if row.get("initiative_label")}
    grouped: dict[str, dict] = {}
    for row in rows:
        label = str(row.get("initiative_label") or "Projeto")
        scope_key = str(row.get("scope_key") or label)
        bucket = grouped.setdefault(
            scope_key,
            {
                "label": label,
                "scope_key": scope_key,
                "pending": 0,
                "tracking": 0,
                "resolved": 0,
            },
        )
        status = row.get("management_status")
        if status in {"pending", "tracking", "resolved"}:
            bucket[status] += 1
    by_project = []
    for bucket in grouped.values():
        bucket["total"] = bucket["pending"] + bucket["tracking"] + bucket["resolved"]
        by_project.append(bucket)
    by_project.sort(key=lambda item: (-item["total"], item["label"]))

    durations: list[int] = []
    for row in resolved:
        start = row.get("comment_on") or row.get("identified_on")
        amount = days_between(start, row.get("resolved_on"))
        if amount is not None:
            durations.append(amount)
    average = round(sum(durations) / len(durations), 1) if durations else None
    open_days = [
        days
        for days in (days_between(row.get("comment_on") or row.get("identified_on"), today) for row in open_rows)
        if days is not None
    ]
    oldest = max(open_days) if open_days else None
    work_items = {
        (row.get("organization"), row.get("team_project"), row.get("work_item_id"))
        for row in rows
        if row.get("work_item_id") is not None
    }
    return {
        "total": len(rows),
        "pending": len(pending),
        "tracking": len(tracking),
        "resolved": len(resolved),
        "impacted_projects": len(impacted),
        "by_project": by_project,
        "avg_resolution_days": average,
        "oldest_open_days": oldest,
        "work_items_with_impediment": len(work_items),
    }


def run_scope_loop(labels: list[str], process) -> dict:
    consulted: list[str] = []
    failures: list[dict] = []
    created = updated = recurrences = 0
    sprints = work_items = comments = 0
    notes: list[str] = []
    partial = False
    for label in labels:
        try:
            result = process(label) or {}
        except Exception as exc:
            failures.append({"label": label, "message": public_error(exc)})
            continue
        consulted.append(label)
        created += int(result.get("created") or 0)
        updated += int(result.get("updated") or 0)
        recurrences += int(result.get("recurrences") or 0)
        sprints += int(result.get("sprints") or 0)
        work_items += int(result.get("work_items") or 0)
        comments += int(result.get("comments") or 0)
        notes.extend(result.get("notes") or [])
        partial = partial or bool(result.get("partial"))
    return {
        "projects_consulted": consulted,
        "failures": failures,
        "new_impediments": created,
        "updated_impediments": updated,
        "recurrences": recurrences,
        "sprints_analyzed": sprints,
        "work_items_analyzed": work_items,
        "comments_analyzed": comments,
        "notes": notes,
        "complete": not failures and not partial,
    }
