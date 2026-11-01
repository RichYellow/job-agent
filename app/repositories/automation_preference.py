from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models.automation_preference import AutomationPreference
from app.schemas.automation_task import AutomationConstraints


PREFERENCE_ID = 1


async def get_automation_preference(
    session: AsyncSession,
) -> AutomationPreference:
    preference = await session.get(AutomationPreference, PREFERENCE_ID)
    if preference is not None:
        return preference
    return AutomationPreference(
        id=PREFERENCE_ID,
        constraints_json=AutomationConstraints().model_dump(),
        updated_at=None,
    )


async def save_automation_preference(
    session: AsyncSession,
    constraints: AutomationConstraints,
) -> AutomationPreference:
    preference = await session.get(AutomationPreference, PREFERENCE_ID)
    if preference is None:
        preference = AutomationPreference(id=PREFERENCE_ID)
        session.add(preference)
    preference.constraints_json = constraints.model_dump()
    await session.commit()
    await session.refresh(preference)
    return preference
