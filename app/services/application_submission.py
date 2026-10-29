from datetime import datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import JobApplication
from app.schemas.job_application import ApplicationSource


async def get_application_by_idempotency_key(
    session: AsyncSession,
    idempotency_key: str,
) -> JobApplication | None:
    result = await session.execute(
        select(JobApplication).where(
            JobApplication.idempotency_key == idempotency_key
        )
    )
    return result.scalar_one_or_none()


async def create_confirmed_application(
    session: AsyncSession,
    *,
    resume_id: int,
    job_id: int,
    source: ApplicationSource,
    channel: str,
    applied_at: datetime,
    idempotency_key: str | None = None,
    application_url: str | None = None,
    cover_letter: str | None = None,
    notes: str | None = None,
) -> tuple[JobApplication, bool]:
    if idempotency_key:
        existing = await get_application_by_idempotency_key(
            session,
            idempotency_key,
        )
        if existing is not None:
            return existing, False

    application = JobApplication(
        resume_id=resume_id,
        job_id=job_id,
        status="submitted",
        source=source,
        channel=channel,
        idempotency_key=idempotency_key,
        application_url=application_url,
        cover_letter=cover_letter,
        notes=notes,
        applied_at=applied_at,
    )
    session.add(application)

    try:
        await session.commit()
    except IntegrityError:
        await session.rollback()
        if idempotency_key:
            existing = await get_application_by_idempotency_key(
                session,
                idempotency_key,
            )
            if existing is not None:
                return existing, False
        raise

    await session.refresh(application)
    return application, True
