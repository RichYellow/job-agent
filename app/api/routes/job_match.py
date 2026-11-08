from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.schemas.job_match import (
    JobMatchRequest,
    JobMatchResponse,
)
from app.services.job_match_workflow import (
    JobMatchResourceNotFoundError,
    analyze_and_save_job_match,
    delete_job_match_record,
    list_job_match_history,
)
from app.services.job_matcher import (
    JobMatchingError,
)
from app.services.llm_client import LLMClientError
from app.services.job_source import classify_job_source


router = APIRouter(
    prefix="/api/job-matches",
    tags=["job-matches"],
)


def _match_response(job_match, job=None) -> JobMatchResponse:
    source_platform = (
        job_match.job_source_platform_snapshot
        or (job.source_platform if job is not None else None)
    )
    source_url = (
        job_match.job_source_url_snapshot
        or (job.source_url if job is not None else None)
    )
    return JobMatchResponse.model_validate(job_match).model_copy(
        update={
            "job_source_site": classify_job_source(
                source_platform,
                source_url,
            ),
            "job_source_url": source_url,
        }
    )


@router.post(
    "/analyze",
    response_model=JobMatchResponse,
)
async def analyze_job_match_endpoint(
    request: JobMatchRequest,
    session: AsyncSession = Depends(get_db),
) -> JobMatchResponse:
    """Analyze and save one resume-job match."""

    try:
        record = await analyze_and_save_job_match(
            session,
            resume_id=request.resume_id,
            job_id=request.job_id,
        )

    except JobMatchResourceNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    except LLMClientError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        ) from exc

    except JobMatchingError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    return _match_response(record.match, record.job)


@router.get(
    "",
    response_model=list[JobMatchResponse],
)
async def list_job_matches_endpoint(
    resume_id: int | None = Query(
        default=None,
        gt=0,
    ),
    session: AsyncSession = Depends(get_db),
) -> list[JobMatchResponse]:
    """Return saved matching results."""

    records = await list_job_match_history(
        session=session,
        resume_id=resume_id,
    )
    return [
        _match_response(
            record.match,
            record.job,
        )
        for record in records
    ]


@router.delete(
    "/{job_match_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_job_match_endpoint(
    job_match_id: int,
    session: AsyncSession = Depends(get_db),
) -> Response:
    """Delete one saved match record."""

    deleted = await delete_job_match_record(
        session,
        job_match_id=job_match_id,
    )

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="匹配记录不存在",
        )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
