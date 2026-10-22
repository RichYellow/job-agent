from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import JobApplication
from app.schemas.job_application import (
    JobApplicationCreate,
    JobApplicationUpdate,
)


async def get_application_by_pair(
    session: AsyncSession,
    resume_id: int,
    job_id: int,
) -> JobApplication | None:
    result = await session.execute(
        select(JobApplication).where(
            JobApplication.resume_id == resume_id,
            JobApplication.job_id == job_id,
        )
    )

    return result.scalar_one_or_none()


async def create_job_application(
    session: AsyncSession,
    data: JobApplicationCreate,
) -> JobApplication:
    values = data.model_dump()

    if (
        values["status"] == "submitted"
        and values["applied_at"] is None
    ):
        values["applied_at"] = datetime.now(timezone.utc)

    application = JobApplication(**values)

    session.add(application)
    await session.commit()
    await session.refresh(application)

    return application


async def list_job_applications(
    session: AsyncSession,
    resume_id: int | None = None,
    status: str | None = None,
) -> list[JobApplication]:
    statement = select(JobApplication)

    if resume_id is not None:
        statement = statement.where(
            JobApplication.resume_id == resume_id
        )

    if status is not None:
        statement = statement.where(
            JobApplication.status == status
        )

    statement = statement.order_by(
        JobApplication.updated_at.desc()
    )

    result = await session.execute(statement)

    return list(result.scalars().all())


async def get_job_application_by_id(
    session: AsyncSession,
    application_id: int,
) -> JobApplication | None:
    result = await session.execute(
        select(JobApplication).where(
            JobApplication.id == application_id
        )
    )

    return result.scalar_one_or_none()


async def update_job_application(
    session: AsyncSession,
    application_id: int,
    data: JobApplicationUpdate,
) -> JobApplication | None:
    application = await get_job_application_by_id(
        session,
        application_id,
    )

    if application is None:
        return None

    changes = data.model_dump(exclude_unset=True)

    if (
        changes.get("status") == "submitted"
        and application.applied_at is None
        and "applied_at" not in changes
    ):
        changes["applied_at"] = datetime.now(timezone.utc)

    for field_name, value in changes.items():
        setattr(application, field_name, value)

    await session.commit()
    await session.refresh(application)

    return application


async def delete_job_application(
    session: AsyncSession,
    application_id: int,
) -> bool:
    application = await get_job_application_by_id(
        session,
        application_id,
    )

    if application is None:
        return False

    await session.delete(application)
    await session.commit()

    return True