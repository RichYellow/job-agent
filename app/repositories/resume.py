from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import Resume
from app.schemas.resume import ResumeCreate, ResumeUpdate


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

async def update_resume(
    session: AsyncSession,
    resume_id: int,
    data: ResumeUpdate,
) -> Resume | None:
    """Update only the supplied fields of a resume."""

    resume = await get_resume_by_id(session, resume_id)

    if resume is None:
        return None

    changes = data.model_dump(
        mode="json",
        exclude_unset=True,
    )

    if changes.get("is_default") is True:
        await session.execute(
            update(Resume)
            .where(Resume.id != resume_id)
            .values(is_default=False)
        )

    if (
        changes.get("is_default") is False
        and resume.is_default
    ):
        changes.pop("is_default")

    for field_name, value in changes.items():
        setattr(resume, field_name, value)

    await session.commit()
    await session.refresh(resume)

    return resume

async def delete_resume(
    session: AsyncSession,
    resume_id: int,
) -> bool:
    """Delete a resume and preserve a default when possible."""

    resume = await get_resume_by_id(session, resume_id)

    if resume is None:
        return False

    was_default = resume.is_default

    await session.delete(resume)
    await session.flush()

    if was_default:
        replacement = await session.scalar(
            select(Resume)
            .order_by(Resume.updated_at.desc())
            .limit(1)
        )

        if replacement is not None:
            replacement.is_default = True

    await session.commit()

    return True