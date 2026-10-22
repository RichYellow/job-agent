from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database.session import get_db
from app.repositories.job import get_job_by_id
from app.repositories.job_match import (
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
from app.services.llm_client import (
    LLMClientError,
    OpenAICompatibleClient,
)


router = APIRouter(
    prefix="/api/job-matches",
    tags=["job-matches"],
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

    client = OpenAICompatibleClient(
        settings,
        base_url=model_config.base_url,
        model=model_config.model_name,
    )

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
    )

    return JobMatchResponse.model_validate(job_match)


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

    return [
        JobMatchResponse.model_validate(job_match)
        for job_match in job_matches
    ]