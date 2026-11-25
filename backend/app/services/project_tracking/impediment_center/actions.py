from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ProjectImpediment, ProjectImpedimentEvent, TimeEntrySettings


def utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def panel_actor(db: Session) -> str:
    row = db.get(TimeEntrySettings, 1)
    name = (row.azure_display_name or "").strip() if row and row.azure_display_name else ""
    return name or "Gestor do painel"


def _event(db: Session, impediment_id: int, kind: str, message: str, actor: str) -> None:
    db.add(
        ProjectImpedimentEvent(
            impediment_id=impediment_id,
            created_at=utcnow(),
            kind=kind,
            actor=actor,
            message=message,
            payload=None,
        )
    )


def _get(db: Session, impediment_id: int) -> ProjectImpediment:
    row = db.get(ProjectImpediment, impediment_id)
    if row is None:
        raise LookupError("Impedimento não encontrado.")
    return row


def mark_resolved(db: Session, impediment_id: int, note: str | None, actor: str | None = None) -> ProjectImpediment:
    row = _get(db, impediment_id)
    person = (actor or "").strip() or panel_actor(db)
    moment = utcnow()
    row.management_status = "resolved"
    row.resolved_at = moment
    row.resolved_by = person
    row.updated_at = moment
    message = "Impedimento marcado como resolvido."
    cleaned = (note or "").strip()
    if cleaned:
        message = f"{message} Observação: {cleaned}"
        row.latest_observation = cleaned
        row.latest_observation_by = person
        row.latest_observation_at = moment
    _event(db, row.id, "status_resolved", message, person)
    db.commit()
    db.refresh(row)
    return row


def mark_tracking(db: Session, impediment_id: int, actor: str | None = None) -> ProjectImpediment:
    row = _get(db, impediment_id)
    person = (actor or "").strip() or panel_actor(db)
    row.management_status = "tracking"
    row.resolved_at = None
    row.resolved_by = None
    row.updated_at = utcnow()
    _event(db, row.id, "status_tracking", "Situação alterada para em acompanhamento.", person)
    db.commit()
    db.refresh(row)
    return row


def reopen(db: Session, impediment_id: int, actor: str | None = None) -> ProjectImpediment:
    row = _get(db, impediment_id)
    person = (actor or "").strip() or panel_actor(db)
    was_discarded = row.management_status == "discarded"
    row.management_status = "pending"
    row.resolved_at = None
    row.resolved_by = None
    row.updated_at = utcnow()
    message = (
        "Registro restaurado à lista de impedimentos."
        if was_discarded
        else "Impedimento reaberto."
    )
    _event(db, row.id, "status_reopened", message, person)
    db.commit()
    db.refresh(row)
    return row


def mark_discarded(
    db: Session, impediment_id: int, note: str | None = None, actor: str | None = None
) -> ProjectImpediment:
    row = _get(db, impediment_id)
    person = (actor or "").strip() or panel_actor(db)
    moment = utcnow()
    row.management_status = "discarded"
    row.recurrence_suspected = False
    row.resolved_at = None
    row.resolved_by = None
    row.updated_at = moment
    message = (
        "Registro descartado pelo gestor: não é um impedimento. "
        "Não será reimportado nas próximas sincronizações."
    )
    cleaned = (note or "").strip()
    if cleaned:
        message = f"{message} Observação: {cleaned}"
        row.latest_observation = cleaned
        row.latest_observation_by = person
        row.latest_observation_at = moment
    _event(db, row.id, "status_discarded", message, person)
    db.commit()
    db.refresh(row)
    return row


def add_observation(db: Session, impediment_id: int, text: str, actor: str | None = None) -> ProjectImpediment:
    cleaned = text.strip()
    if not cleaned:
        raise ValueError("Informe a observação.")
    row = _get(db, impediment_id)
    person = (actor or "").strip() or panel_actor(db)
    moment = utcnow()
    row.latest_observation = cleaned
    row.latest_observation_by = person
    row.latest_observation_at = moment
    row.updated_at = moment
    _event(db, row.id, "observation", cleaned, person)
    db.commit()
    db.refresh(row)
    return row


def history(db: Session, impediment_id: int) -> list[ProjectImpedimentEvent]:
    _get(db, impediment_id)
    return list(
        db.scalars(
            select(ProjectImpedimentEvent)
            .where(ProjectImpedimentEvent.impediment_id == impediment_id)
            .order_by(ProjectImpedimentEvent.created_at.asc(), ProjectImpedimentEvent.id.asc())
        ).all()
    )
