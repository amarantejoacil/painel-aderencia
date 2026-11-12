from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Collaborator
from app.schemas import (
    CollaboratorAzureSourceOut,
    CollaboratorCreate,
    CollaboratorDismissal,
    CollaboratorOut,
    CollaboratorUpdate,
)
from app.services.collaborator_azure_sources import list_source_views, replace_sources


def _validate_employment_dates(start_date, end_date) -> None:
    if end_date is not None and end_date < start_date:
        raise HTTPException(
            status_code=422,
            detail="A data de saída não pode ser anterior à data de entrada.",
        )


def _collaborator_out(db: Session, collaborator: Collaborator) -> CollaboratorOut:
    sources = list_source_views(db, collaborator.id)
    return CollaboratorOut(
        id=collaborator.id,
        name=collaborator.name,
        azure_name=collaborator.azure_name,
        start_date=collaborator.start_date,
        end_date=collaborator.end_date,
        daily_hours=collaborator.daily_hours,
        active=collaborator.active,
        azure_sources=[
            CollaboratorAzureSourceOut(
                id=item.id,
                connection_id=item.connection_id,
                organization=item.organization,
                team_project=item.team_project,
                azure_unique_name=item.azure_unique_name,
            )
            for item in sources
        ],
    )


router = APIRouter(prefix="/collaborators", tags=["collaborators"])


@router.get("", response_model=list[CollaboratorOut])
def list_collaborators(db: Session = Depends(get_db)) -> list[CollaboratorOut]:
    rows = list(db.scalars(select(Collaborator).order_by(Collaborator.name)).all())
    return [_collaborator_out(db, row) for row in rows]


@router.post("", response_model=CollaboratorOut, status_code=201)
def create_collaborator(payload: CollaboratorCreate, db: Session = Depends(get_db)) -> CollaboratorOut:
    _validate_employment_dates(payload.start_date, payload.end_date)
    data = payload.model_dump(exclude={"azure_sources"})
    collaborator = Collaborator(**data)
    db.add(collaborator)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Já existe um colaborador com este nome do Azure.")
    db.refresh(collaborator)
    if payload.azure_sources:
        replace_sources(
            db,
            collaborator.id,
            [item.model_dump() for item in payload.azure_sources],
        )
    return _collaborator_out(db, collaborator)


@router.get("/{collaborator_id}", response_model=CollaboratorOut)
def get_collaborator(collaborator_id: int, db: Session = Depends(get_db)) -> CollaboratorOut:
    collaborator = db.get(Collaborator, collaborator_id)
    if not collaborator:
        raise HTTPException(status_code=404, detail="Colaborador não encontrado.")
    return _collaborator_out(db, collaborator)


@router.patch("/{collaborator_id}", response_model=CollaboratorOut)
def update_collaborator(
    collaborator_id: int, payload: CollaboratorUpdate, db: Session = Depends(get_db)
) -> CollaboratorOut:
    collaborator = db.get(Collaborator, collaborator_id)
    if not collaborator:
        raise HTTPException(status_code=404, detail="Colaborador não encontrado.")
    updates = payload.model_dump(exclude_unset=True, exclude={"azure_sources"})
    for key, value in updates.items():
        setattr(collaborator, key, value)
    if collaborator.end_date is not None:
        collaborator.active = False
    _validate_employment_dates(collaborator.start_date, collaborator.end_date)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="Já existe um colaborador com este nome do Azure.")
    db.refresh(collaborator)
    if payload.azure_sources is not None:
        replace_sources(
            db,
            collaborator.id,
            [item.model_dump() for item in payload.azure_sources],
        )
    return _collaborator_out(db, collaborator)


@router.post("/{collaborator_id}/dismissal", response_model=CollaboratorOut)
def register_dismissal(
    collaborator_id: int,
    payload: CollaboratorDismissal,
    db: Session = Depends(get_db),
) -> CollaboratorOut:
    collaborator = db.get(Collaborator, collaborator_id)
    if not collaborator:
        raise HTTPException(status_code=404, detail="Colaborador não encontrado.")
    if payload.end_date < collaborator.start_date:
        raise HTTPException(
            status_code=422,
            detail="A data de saída não pode ser anterior à data de entrada.",
        )
    collaborator.end_date = payload.end_date
    collaborator.active = False
    db.commit()
    db.refresh(collaborator)
    return _collaborator_out(db, collaborator)
