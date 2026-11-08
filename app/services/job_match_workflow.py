"""Application workflow for resume-to-job matching."""

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database.models import Job, JobMatch
from app.repositories.job import get_job_by_id, get_jobs_by_ids
from app.repositories.job_match import (
    delete_job_match,
    list_job_matches,
    save_job_match,
)
from app.repositories.model_config import get_default_model_config
from app.repositories.resume import get_resume_by_id
from app.services.job_matcher import analyze_job_match
from app.services.model_client import create_openai_client


class JobMatchResourceNotFoundError(LookupError):
    """Raised when a resource required by a matching workflow is missing."""


@dataclass(frozen=True)
class JobMatchAnalysisRecord:
    """A saved match together with the job used to describe it."""

    match: JobMatch
    job: Job


@dataclass(frozen=True)
class JobMatchHistoryRecord:
    """A saved match and its optional current job."""

    match: JobMatch
    job: Job | None


async def analyze_and_save_job_match(
    session: AsyncSession,
    *,
    resume_id: int,
    job_id: int,
) -> JobMatchAnalysisRecord:
    """Run the complete resume-job analysis workflow and persist its result."""

    resume = await get_resume_by_id(session, resume_id)
    if resume is None:
        raise JobMatchResourceNotFoundError("简历不存在")

    job = await get_job_by_id(session, job_id)
    if job is None:
        raise JobMatchResourceNotFoundError("岗位不存在")

    model_config = await get_default_model_config(session)
    if model_config is None:
        raise JobMatchResourceNotFoundError("默认模型配置不存在")

    client = create_openai_client(get_settings(), model_config)
    analysis, raw_response = await analyze_job_match(
        resume=resume,
        job=job,
        client=client,
    )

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
    return JobMatchAnalysisRecord(match=job_match, job=job)


async def list_job_match_history(
    session: AsyncSession,
    *,
    resume_id: int | None = None,
) -> list[JobMatchHistoryRecord]:
    """Load saved matches and their current jobs for presentation."""

    matches = await list_job_matches(
        session=session,
        resume_id=resume_id,
    )
    jobs = await get_jobs_by_ids(
        session,
        [match.job_id for match in matches],
    )
    jobs_by_id = {job.id: job for job in jobs}
    return [
        JobMatchHistoryRecord(
            match=match,
            job=jobs_by_id.get(match.job_id),
        )
        for match in matches
    ]


async def delete_job_match_record(
    session: AsyncSession,
    *,
    job_match_id: int,
) -> bool:
    """Delete one saved match without deleting its resume or job."""

    return await delete_job_match(session, job_match_id)
