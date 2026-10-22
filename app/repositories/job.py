from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Job
from app.schemas.job import JobCreate, JobUpdate


async def create_job(
    session: AsyncSession,
    data: JobCreate,
) -> Job:
    job = Job(**data.model_dump())

    session.add(job)
    await session.commit()
    await session.refresh(job)

    return job


async def list_jobs(
    session: AsyncSession,
    status: str | None = None,
) -> list[Job]:
    statement = select(Job)

    if status is not None:
        statement = statement.where(Job.status == status)

    statement = statement.order_by(Job.created_at.desc())

    result = await session.execute(statement)

    return list(result.scalars().all())


async def get_job_by_id(
    session: AsyncSession,
    job_id: int,
) -> Job | None:
    result = await session.execute(
        select(Job).where(Job.id == job_id)
    )

    return result.scalar_one_or_none()


async def update_job(
    session: AsyncSession,
    job_id: int,
    data: JobUpdate,
) -> Job | None:
    job = await get_job_by_id(session, job_id)

    if job is None:
        return None

    changes = data.model_dump(exclude_unset=True)

    for field_name, value in changes.items():
        setattr(job, field_name, value)

    await session.commit()
    await session.refresh(job)

    return job


async def delete_job(
    session: AsyncSession,
    job_id: int,
) -> bool:
    job = await get_job_by_id(session, job_id)

    if job is None:
        return False

    await session.delete(job)
    await session.commit()

    return True