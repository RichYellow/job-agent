from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import JobMatch
from app.schemas.job_match import JobMatchAnalysis


async def get_job_match(
    session: AsyncSession,
    resume_id: int,
    job_id: int,
) -> JobMatch | None:
    """Return the saved analysis for one resume-job pair."""

    statement = select(JobMatch).where(
        JobMatch.resume_id == resume_id,
        JobMatch.job_id == job_id,
    )

    result = await session.execute(statement)

    return result.scalar_one_or_none()

async def get_job_match_by_id(
    session: AsyncSession,
    job_match_id: int,
) -> JobMatch | None:
    """Return one saved job match by its ID."""

    statement = select(JobMatch).where(
        JobMatch.id == job_match_id
    )

    result = await session.execute(statement)

    return result.scalar_one_or_none()

async def save_job_match(
    session: AsyncSession,
    resume_id: int,
    job_id: int,
    analysis: JobMatchAnalysis,
    model_name: str,
    raw_response: str,
    *,
    resume_name_snapshot: str | None = None,
    job_title_snapshot: str | None = None,
    job_company_snapshot: str | None = None,
    job_source_platform_snapshot: str | None = None,
    job_source_url_snapshot: str | None = None,
) -> JobMatch:
    """Create or update the analysis for one resume-job pair."""

    job_match = await get_job_match(
        session=session,
        resume_id=resume_id,
        job_id=job_id,
    )

    if job_match is None:
        job_match = JobMatch(
            resume_id=resume_id,
            job_id=job_id,
            resume_name_snapshot=resume_name_snapshot,
            job_title_snapshot=job_title_snapshot,
            job_company_snapshot=job_company_snapshot,
            job_source_platform_snapshot=job_source_platform_snapshot,
            job_source_url_snapshot=job_source_url_snapshot,
            score=analysis.score,
            recommendation=analysis.recommendation,
            summary=analysis.summary,
            strengths=analysis.strengths,
            gaps=analysis.gaps,
            suggestions=analysis.suggestions,
            model_name=model_name,
            raw_response=raw_response,
        )
        session.add(job_match)

    else:
        job_match.resume_name_snapshot = resume_name_snapshot
        job_match.job_title_snapshot = job_title_snapshot
        job_match.job_company_snapshot = job_company_snapshot
        job_match.job_source_platform_snapshot = job_source_platform_snapshot
        job_match.job_source_url_snapshot = job_source_url_snapshot
        job_match.score = analysis.score
        job_match.recommendation = analysis.recommendation
        job_match.summary = analysis.summary
        job_match.strengths = analysis.strengths
        job_match.gaps = analysis.gaps
        job_match.suggestions = analysis.suggestions
        job_match.model_name = model_name
        job_match.raw_response = raw_response

    await session.commit()
    await session.refresh(job_match)

    return job_match


async def list_job_matches(
    session: AsyncSession,
    resume_id: int | None = None,
) -> list[JobMatch]:
    """Return saved analyses, optionally filtered by resume."""

    statement = select(JobMatch)

    if resume_id is not None:
        statement = statement.where(
            JobMatch.resume_id == resume_id
        )

    statement = statement.order_by(
        JobMatch.score.desc(),
        JobMatch.updated_at.desc(),
    )

    result = await session.execute(statement)

    return list(result.scalars().all())


async def delete_job_match(
    session: AsyncSession,
    job_match_id: int,
) -> bool:
    """Delete one saved match without touching its resume or job."""

    job_match = await get_job_match_by_id(session, job_match_id)

    if job_match is None:
        return False

    await session.delete(job_match)
    await session.commit()
    return True
