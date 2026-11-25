from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ProjectImpedimentAiCache
from app.services.ai.errors import AiConfigError, AiError
from app.services.ai.service import AiService
from app.services.gemini_config import is_enabled_for_use
from app.services.project_tracking.impediment_center.logic import content_hash

_SYSTEM = (
    "Classifique um único comentário de work item do Azure DevOps. "
    "Não invente fatos, autores ou datas. "
    "impediment = bloqueio real que impede a continuidade da atividade. "
    "risk = risco hipotético, sem bloqueio confirmado. "
    "resolution = informa resolução, liberação ou ausência de impedimento. "
    "update = complemento de um impedimento já descrito, sem problema novo. "
    "unrelated = aprovação de pull request, andamento comum ou outro assunto. "
    "Não classifique risco hipotético, relato de entrega, validação concluída, "
    "bug deixado para depois ou comportamento previsto do sistema como impedimento. "
    "Impedimento exige um bloqueio atual da atividade."
)


class ImpedimentCommentVerdict(BaseModel):
    classification: Literal["impediment", "resolution", "risk", "update", "unrelated"]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def classify_ambiguous(db: Session, text: str) -> str | None:
    digest = content_hash(text)
    cached = db.scalar(
        select(ProjectImpedimentAiCache).where(ProjectImpedimentAiCache.content_hash == digest)
    )
    if cached is not None:
        return cached.classification
    if not is_enabled_for_use(db):
        return None
    try:
        result = AiService(db).generate_structured(
            module="project_impediments",
            user_content=text[:2000],
            schema_model=ImpedimentCommentVerdict,
            system_instruction=_SYSTEM,
            temperature=0,
            max_output_tokens=200,
        )
    except (AiConfigError, AiError):
        return None
    parsed = result.parsed
    if not isinstance(parsed, ImpedimentCommentVerdict):
        return None
    db.add(
        ProjectImpedimentAiCache(
            content_hash=digest,
            classification=parsed.classification,
            created_at=_utcnow(),
        )
    )
    db.commit()
    return parsed.classification
