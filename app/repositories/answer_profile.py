from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import ApplicationAnswerProfile


ANSWER_FIELD_POLICIES = {
    "phone": ("standard", True),
    "email": ("standard", True),
    "location": ("standard", True),
    "portfolio": ("standard", True),
    "github": ("standard", True),
    "expected_salary": ("personal", True),
    "available_date": ("personal", True),
    "relocation": ("personal", True),
    "travel": ("personal", True),
    "work_authorization": ("sensitive", False),
    "sponsorship": ("sensitive", False),
    "background_check": ("restricted", False),
    "non_compete": ("restricted", False),
    "declarations": ("restricted", False),
    "motivation": ("personal", False),
    "strengths": ("personal", False),
}


class AnswerProfileValidationError(Exception):
    """Raised when an answer violates the local safety policy."""


async def list_answer_profiles(
    session: AsyncSession,
) -> list[ApplicationAnswerProfile]:
    result = await session.execute(
        select(ApplicationAnswerProfile).order_by(
            ApplicationAnswerProfile.field_key.asc()
        )
    )
    return list(result.scalars().all())


async def get_answer_profile(
    session: AsyncSession,
    field_key: str,
) -> ApplicationAnswerProfile | None:
    result = await session.execute(
        select(ApplicationAnswerProfile).where(
            ApplicationAnswerProfile.field_key == field_key
        )
    )
    return result.scalar_one_or_none()


async def save_answer_profile(
    session: AsyncSession,
    field_key: str,
    value: object,
    auto_fill_allowed: bool,
) -> ApplicationAnswerProfile:
    policy = ANSWER_FIELD_POLICIES.get(field_key)
    if policy is None:
        raise AnswerProfileValidationError("不支持的答案字段")

    sensitivity, can_enable_auto_fill = policy
    if auto_fill_allowed and not can_enable_auto_fill:
        raise AnswerProfileValidationError(
            "该敏感字段不能启用自动填写"
        )

    answer = await get_answer_profile(session, field_key)
    now = datetime.now(timezone.utc)
    if answer is None:
        answer = ApplicationAnswerProfile(
            field_key=field_key,
            value_json=value,
            sensitivity=sensitivity,
            auto_fill_allowed=auto_fill_allowed,
            verified_at=now,
        )
        session.add(answer)
    else:
        answer.value_json = value
        answer.sensitivity = sensitivity
        answer.auto_fill_allowed = auto_fill_allowed
        answer.source = "user_confirmed"
        answer.verified_at = now

    await session.commit()
    await session.refresh(answer)
    return answer


async def delete_answer_profile(
    session: AsyncSession,
    field_key: str,
) -> bool:
    answer = await get_answer_profile(session, field_key)
    if answer is None:
        return False
    await session.delete(answer)
    await session.commit()
    return True
