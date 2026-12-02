from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends

from app.api.deps import get_fit_service
from app.domain.models import FitReport
from app.services.fit import FitService

router = APIRouter(prefix="/fit", tags=["fit"])


@router.get("", response_model=FitReport)
def fit_report(
    job_id: UUID,
    service: Annotated[FitService, Depends(get_fit_service)],
    resume_id: UUID | None = None,
) -> FitReport:
    """Requirement-by-requirement fit of a resume against one job posting.

    Uses the most recently uploaded resume when `resume_id` is omitted. The first request
    for a pair calls the LLM and can take several seconds; repeats are served from memory.
    """
    return service.report(job_id, resume_id)
