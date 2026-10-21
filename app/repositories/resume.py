from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Resume
from app.schemas.resume import ResumeCreate


async def create_resume(
    session: AsyncSession,
    data: ResumeCreate,
) -> Resume:
    """Create a resume and return the saved record."""

    existing_resume_id = await session.scalar(
        select(Resume.id).limit(1)
    )

    should_be_default = (
        data.is_default or existing_resume_id is None
    )

    if should_be_default:
        await session.execute(
            update(Resume).values(is_default=False)
        )

    resume_data = data.model_dump(mode="json")
    resume_data["is_default"] = should_be_default

    resume = Resume(**resume_data)

    session.add(resume)
    await session.commit()
    await session.refresh(resume)

    return resume


async def list_resumes(
    session: AsyncSession,
) -> list[Resume]:
    """Return all resumes, with the default resume first."""

    statement = select(Resume).order_by(
        Resume.is_default.desc(),
        Resume.updated_at.desc(),
    )

    result = await session.execute(statement)

    return list(result.scalars().all())


async def get_resume_by_id(
    session: AsyncSession,
    resume_id: int,
) -> Resume | None:
    """Return one resume by its ID."""

    statement = select(Resume).where(
        Resume.id == resume_id
    )

    result = await session.execute(statement)

    return result.scalar_one_or_none()