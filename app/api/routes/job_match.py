from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database.session import get_db
from app.repositories.job import get_job_by_id, get_jobs_by_ids
from app.repositories.job_match import (
    delete_job_match,
    list_job_matches,
    save_job_match,
)
from app.repositories.model_config import get_default_model_config
from app.repositories.resume import get_resume_by_id
from app.schemas.job_match import (
    JobMatchRequest,
    JobMatchResponse,
)
from app.services.job_matcher import (
    JobMatchingError,
    analyze_job_match,
)
from app.services.llm_client import LLMClientError
from app.services.job_source import classify_job_source
from app.services.model_client import create_openai_client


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

    resume = await get_resume_by_id(
        session,
        request.resume_id,
    )

    if resume is None:
        raise HTTPException(
            status_code=404,
            detail="简历不存在",
        )

    job = await get_job_by_id(
        session,
        request.job_id,
    )

    if job is None:
        raise HTTPException(
            status_code=404,
            detail="岗位不存在",
        )

    model_config = await get_default_model_config(session)

    if model_config is None:
        raise HTTPException(
            status_code=404,
            detail="默认模型配置不存在",
        )

    settings = get_settings()

    client = create_openai_client(settings, model_config)

    try:
        analysis, raw_response = await analyze_job_match(
            resume=resume,
            job=job,
            client=client,
        )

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

    job_match = await save_job_match(
        session=session,
        resume_id=resume.id,
        job_id=job.id,
        analysis=analysis,
        model_name=model_config.model_name,
        raw_response=raw_response,
        resume_name_snapshot=resume.resume_name,
        job_title_snapshot=job.title,
        job_company_snapshot=job.company,
        job_source_platform_snapshot=job.source_platform,
        job_source_url_snapshot=job.source_url,
    )

    return _match_response(job_match, job)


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

    job_matches = await list_job_matches(
        session=session,
        resume_id=resume_id,
    )

    jobs = await get_jobs_by_ids(
        session,
        [job_match.job_id for job_match in job_matches],
    )
    jobs_by_id = {job.id: job for job in jobs}
    return [
        _match_response(
            job_match,
            jobs_by_id.get(job_match.job_id),
        )
        for job_match in job_matches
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

    deleted = await delete_job_match(session, job_match_id)

    if not deleted:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="匹配记录不存在",
        )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
