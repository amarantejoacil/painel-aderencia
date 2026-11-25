from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ProjectImpedimentSyncRun
from app.services.azure_devops_config import is_configured
from app.services.project_tracking.impediment_center.actions import (
    add_observation,
    history,
    mark_discarded,
    mark_resolved,
    mark_tracking,
    reopen,
)
from app.services.project_tracking.impediment_center.azure_reply import reply_on_azure
from app.services.project_tracking.impediment_center.query import _sync_payload, dashboard
from app.services.project_tracking.impediment_center.sync import run_impediment_sync, utcnow

router = APIRouter(prefix="/projects/impediments", tags=["impediments"])


class ImpedimentSyncIn(BaseModel):
    year: int = Field(ge=2000, le=2100)
    month: int = Field(ge=1, le=12)
    organization: str | None = None


class ResolveIn(BaseModel):
    note: str | None = Field(default=None, max_length=2000)


class ObservationIn(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


class ReplyIn(BaseModel):
    text: str = Field(min_length=1, max_length=4000)


def _require_configured(db: Session) -> None:
    if not is_configured(db):
        raise HTTPException(status_code=503, detail="Integração Azure DevOps não configurada.")


@router.get("")
def get_impediments(
    year: int = Query(ge=2000, le=2100),
    month: int = Query(ge=1, le=12),
    organization: str | None = None,
    scope_key: str = "",
    sprint_name: str = "",
    situation: str = Query(default="open"),
    q: str = "",
    prior: bool = False,
    db: Session = Depends(get_db),
) -> dict:
    if situation not in {"all", "open", "pending", "tracking", "resolved", "discarded"}:
        raise HTTPException(status_code=422, detail="Situação inválida.")
    return dashboard(
        db,
        year=year,
        month=month,
        organization=organization,
        scope_key=scope_key,
        sprint_name=sprint_name,
        situation=situation,
        search=q,
        prior=prior,
    )


@router.post("/sync")
def start_sync(
    payload: ImpedimentSyncIn,
    background: BackgroundTasks,
    db: Session = Depends(get_db),
) -> dict:
    _require_configured(db)
    organization = (payload.organization or "").strip() or "*"
    cutoff = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(minutes=45)
    running = db.scalar(
        select(ProjectImpedimentSyncRun)
        .where(
            ProjectImpedimentSyncRun.status.in_(("pending", "running")),
            ProjectImpedimentSyncRun.year == payload.year,
            ProjectImpedimentSyncRun.month == payload.month,
            ProjectImpedimentSyncRun.organization == organization,
            ProjectImpedimentSyncRun.created_at >= cutoff,
        )
        .order_by(ProjectImpedimentSyncRun.created_at.desc())
    )
    if running is not None:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "Já existe uma sincronização em andamento para este período.",
                "id": running.id,
            },
        )
    run = ProjectImpedimentSyncRun(
        created_at=utcnow(),
        status="pending",
        year=payload.year,
        month=payload.month,
        organization=organization,
        progress={"current_label": "Na fila", "completed": 0, "total": 1},
    )
    db.add(run)
    db.commit()
    db.refresh(run)
    background.add_task(run_impediment_sync, run.id)
    return _sync_payload(run)


@router.get("/sync/{run_id}")
def get_sync(run_id: int, db: Session = Depends(get_db)) -> dict:
    row = db.get(ProjectImpedimentSyncRun, run_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Sincronização não encontrada.")
    payload = _sync_payload(row)
    return payload or {}


def _missing(exc: LookupError) -> HTTPException:
    return HTTPException(status_code=404, detail=str(exc))


@router.post("/{impediment_id}/resolve")
def resolve_impediment(
    impediment_id: int,
    payload: ResolveIn,
    db: Session = Depends(get_db),
) -> dict:
    try:
        mark_resolved(db, impediment_id, payload.note)
    except LookupError as exc:
        raise _missing(exc) from exc
    return {"ok": True}


@router.post("/{impediment_id}/tracking")
def track_impediment(impediment_id: int, db: Session = Depends(get_db)) -> dict:
    try:
        mark_tracking(db, impediment_id)
    except LookupError as exc:
        raise _missing(exc) from exc
    return {"ok": True}


@router.post("/{impediment_id}/reopen")
def reopen_impediment(impediment_id: int, db: Session = Depends(get_db)) -> dict:
    try:
        reopen(db, impediment_id)
    except LookupError as exc:
        raise _missing(exc) from exc
    return {"ok": True}


@router.post("/{impediment_id}/reply")
def reply_impediment(
    impediment_id: int,
    payload: ReplyIn,
    db: Session = Depends(get_db),
) -> dict:
    _require_configured(db)
    try:
        result = reply_on_azure(db, impediment_id, payload.text)
    except LookupError as exc:
        raise _missing(exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"ok": True, **result}


@router.post("/{impediment_id}/discard")
def discard_impediment(
    impediment_id: int,
    payload: ResolveIn,
    db: Session = Depends(get_db),
) -> dict:
    try:
        mark_discarded(db, impediment_id, payload.note)
    except LookupError as exc:
        raise _missing(exc) from exc
    return {"ok": True}


@router.post("/{impediment_id}/observations")
def observe_impediment(
    impediment_id: int,
    payload: ObservationIn,
    db: Session = Depends(get_db),
) -> dict:
    try:
        add_observation(db, impediment_id, payload.text)
    except LookupError as exc:
        raise _missing(exc) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {"ok": True}


@router.get("/{impediment_id}/history")
def impediment_history(impediment_id: int, db: Session = Depends(get_db)) -> dict:
    try:
        rows = history(db, impediment_id)
    except LookupError as exc:
        raise _missing(exc) from exc
    return {
        "items": [
            {
                "id": row.id,
                "created_at": row.created_at.isoformat(),
                "kind": row.kind,
                "actor": row.actor,
                "message": row.message,
            }
            for row in rows
        ]
    }
