from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.repositories.automation_preference import (
    get_automation_preference,
    save_automation_preference,
)
from app.schemas.automation_preference import (
    AutomationPreferenceResponse,
    AutomationPreferenceUpdate,
)
from app.schemas.automation_task import AutomationConstraints


router = APIRouter(
    prefix="/api/automation-preference",
    tags=["automation-preference"],
)


def _response(preference) -> AutomationPreferenceResponse:
    return AutomationPreferenceResponse(
        constraints=AutomationConstraints.model_validate(
            preference.constraints_json
        ),
        updated_at=preference.updated_at,
    )


@router.get("", response_model=AutomationPreferenceResponse)
async def read_automation_preference(
    session: AsyncSession = Depends(get_db),
) -> AutomationPreferenceResponse:
    return _response(await get_automation_preference(session))


@router.put("", response_model=AutomationPreferenceResponse)
async def update_automation_preference(
    request: AutomationPreferenceUpdate,
    session: AsyncSession = Depends(get_db),
) -> AutomationPreferenceResponse:
    preference = await save_automation_preference(
        session,
        request.constraints,
    )
    return _response(preference)
