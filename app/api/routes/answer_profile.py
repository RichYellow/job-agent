from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.repositories.answer_profile import (
    AnswerProfileValidationError,
    delete_answer_profile,
    list_answer_profiles,
    save_answer_profile,
)
from app.schemas.answer_profile import (
    AnswerProfileResponse,
    AnswerProfileUpdate,
)


router = APIRouter(
    prefix="/api/answer-profile",
    tags=["answer-profile"],
)


@router.get("", response_model=list[AnswerProfileResponse])
async def list_answer_profiles_endpoint(
    session: AsyncSession = Depends(get_db),
) -> list[AnswerProfileResponse]:
    answers = await list_answer_profiles(session)
    return [
        AnswerProfileResponse.model_validate(answer)
        for answer in answers
    ]


@router.put(
    "/{field_key}",
    response_model=AnswerProfileResponse,
)
async def save_answer_profile_endpoint(
    field_key: str,
    request: AnswerProfileUpdate,
    session: AsyncSession = Depends(get_db),
) -> AnswerProfileResponse:
    try:
        answer = await save_answer_profile(
            session=session,
            field_key=field_key,
            value=request.value,
            auto_fill_allowed=request.auto_fill_allowed,
        )
    except AnswerProfileValidationError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc
    return AnswerProfileResponse.model_validate(answer)


@router.delete(
    "/{field_key}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_answer_profile_endpoint(
    field_key: str,
    session: AsyncSession = Depends(get_db),
) -> Response:
    deleted = await delete_answer_profile(session, field_key)
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="答案字段不存在",
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)
