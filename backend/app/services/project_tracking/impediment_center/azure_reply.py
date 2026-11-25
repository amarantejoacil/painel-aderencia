from __future__ import annotations

import html
from typing import Any
from urllib.parse import urlencode

from sqlalchemy.orm import Session

from app.models import ProjectImpediment
from app.services.azure_assignee_identity import pick_unique_identity_match
from app.services.azure_devops import AzureDevOpsService
from app.services.azure_devops_connections import build_service_for_organization
from app.services.azure_devops_errors import AzureDevOpsError
from app.services.project_tracking.impediment_center.actions import _event, panel_actor, utcnow
from app.services.project_tracking.impediment_center.logic import plain_text, public_error


def comment_numeric_id(anchor: str) -> int | None:
    text = str(anchor or "").strip()
    if not text.startswith("c:"):
        return None
    try:
        return int(text[2:])
    except ValueError:
        return None


def _identity_from_ref(value: Any) -> dict[str, str | None]:
    if not isinstance(value, dict):
        return {
            "id": None,
            "display_name": str(value or "").strip() or None,
            "unique_name": None,
            "descriptor": None,
            "url": None,
        }
    return {
        "id": str(value.get("id") or "").strip() or None,
        "display_name": str(value.get("displayName") or value.get("uniqueName") or "").strip() or None,
        "unique_name": str(value.get("uniqueName") or "").strip() or None,
        "descriptor": str(value.get("descriptor") or "").strip() or None,
        "url": str(value.get("url") or "").strip() or None,
    }


def _fetch_raw_comments(
    service: AzureDevOpsService, team_project: str, work_item_id: int
) -> list[dict[str, Any]]:
    collected: list[dict[str, Any]] = []
    continuation: str | None = None
    for _page in range(20):
        params: dict[str, str | int] = {"$top": 200, "order": "asc", "api-version": "7.1-preview.4"}
        if continuation:
            params["continuationToken"] = continuation
        url = (
            f"{service.project_base(team_project)}/_apis/wit/workItems/{int(work_item_id)}/comments"
            f"?{urlencode(params)}"
        )
        payload = service._request("GET", url)
        collected.extend(payload.get("comments") or [])
        continuation = str(payload.get("continuationToken") or "").strip() or None
        if not continuation:
            break
    return collected


def _find_source_comment(
    service: AzureDevOpsService,
    team_project: str,
    work_item_id: int,
    anchor: str,
    *,
    author_name: str | None,
    comment_text: str,
) -> dict[str, Any] | None:
    target_id = comment_numeric_id(anchor)
    rows = _fetch_raw_comments(service, team_project, work_item_id)
    if target_id is not None:
        for item in rows:
            if int(item.get("id") or 0) == target_id:
                return item
    sample = plain_text(comment_text)[:400]
    author_key = (author_name or "").casefold()
    for item in reversed(rows):
        text = plain_text(item.get("text"))
        if not text:
            continue
        creator = _identity_from_ref(item.get("createdBy"))
        name_ok = not author_key or (creator.get("display_name") or "").casefold() == author_key
        if name_ok and (not sample or sample[:120] in text or text[:120] in sample):
            return item
    return None


def _resolve_mention_identity(
    service: AzureDevOpsService,
    *,
    author_name: str | None,
    hint: dict[str, str | None] | None,
) -> dict[str, str | None]:
    if hint and hint.get("id") and hint.get("descriptor"):
        return hint
    if hint and hint.get("id") and hint.get("display_name"):
        enriched = dict(hint)
        if not enriched.get("descriptor"):
            people = service.search_identities(enriched["display_name"] or author_name or "")
            if people:
                try:
                    pick = pick_unique_identity_match(
                        people,
                        panel_name=enriched["display_name"] or author_name or "",
                        existing_unique_name=enriched.get("unique_name"),
                    )
                    if pick.get("id"):
                        enriched["id"] = pick["id"]
                except Exception:
                    pass
        return enriched
    name = (author_name or "").strip()
    if not name:
        raise ValueError("Autor do comentário não identificado para menção no Azure DevOps.")
    people = service.search_identities(name)
    picked = pick_unique_identity_match(people, panel_name=name)
    return {
        "id": picked.get("id"),
        "display_name": picked.get("display_name") or name,
        "unique_name": picked.get("unique_name"),
        "descriptor": None,
        "url": None,
    }


def _message_to_html(message: str) -> str:
    chunks = [html.escape(line) for line in message.replace("\r\n", "\n").split("\n")]
    return "<br/>".join(chunks)


def build_reply_payload(
    service: AzureDevOpsService,
    *,
    author_identity: dict[str, str | None],
    message: str,
) -> dict[str, Any]:
    cleaned = message.strip()
    if not cleaned:
        raise ValueError("Informe o texto da devolutiva.")
    display = html.escape(author_identity.get("display_name") or "colega", quote=False)
    user_id = (author_identity.get("id") or "").strip()
    body_html = _message_to_html(cleaned)
    if user_id:
        # Azure DevOps Server (e TJMT on-prem) reconhece menções com data-vss-mention + GUID.
        # O formato vso:mention do serviço cloud é ignorado e vira texto simples.
        mention = (
            f'<a href="#" data-vss-mention="version:2.0,{html.escape(user_id, quote=True)}">'
            f"@{display}</a>"
        )
        text = f"<div>{mention}<br/><br/><span>{body_html}</span></div>"
    else:
        text = f"<div>@{display},<br/><br/><span>{body_html}</span></div>"
    return {"text": text}


def post_work_item_reply(
    service: AzureDevOpsService,
    team_project: str,
    work_item_id: int,
    payload: dict[str, Any],
) -> dict[str, Any]:
    query = urlencode({"api-version": "7.1-preview.4"})
    url = f"{service.project_base(team_project)}/_apis/wit/workItems/{int(work_item_id)}/comments?{query}"
    return service._request("POST", url, json=payload)


def reply_on_azure(
    db: Session,
    impediment_id: int,
    message: str,
    actor: str | None = None,
) -> dict[str, Any]:
    row = db.get(ProjectImpediment, impediment_id)
    if row is None:
        raise LookupError("Impedimento não encontrado.")
    if row.source_kind != "comment" or row.comment_anchor == "field":
        raise ValueError(
            "Este registro não possui comentário de discussão no Azure DevOps. "
            "Abra o work item diretamente para registrar a devolutiva."
        )
    person = (actor or "").strip() or panel_actor(db)
    service = build_service_for_organization(db, row.organization)
    try:
        source = _find_source_comment(
            service,
            row.team_project,
            row.work_item_id,
            row.comment_anchor,
            author_name=row.comment_author,
            comment_text=row.comment_text,
        )
        author_hint = _identity_from_ref(source.get("createdBy") if source else None)
        if not author_hint.get("display_name"):
            author_hint["display_name"] = row.comment_author
        identity = _resolve_mention_identity(service, author_name=row.comment_author, hint=author_hint)
        payload = build_reply_payload(service, author_identity=identity, message=message)
        created = post_work_item_reply(service, row.team_project, row.work_item_id, payload)
    except AzureDevOpsError as exc:
        raise ValueError(public_error(exc)) from exc
    comment_id = created.get("id") or created.get("commentId")
    preview = message.strip()[:240]
    _event(
        db,
        row.id,
        "azure_reply",
        f"Devolutiva publicada no Azure DevOps (comentário #{comment_id or '—'}). {preview}",
        person,
    )
    row.updated_at = utcnow()
    db.commit()
    return {"comment_id": comment_id, "work_item_id": row.work_item_id}