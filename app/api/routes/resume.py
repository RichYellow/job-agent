from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.repositories.resume import (
    create_resume,
    get_resume_by_id,
    list_resumes,
)
from app.schemas.resume import ResumeCreate, ResumeResponse


router = APIRouter(
    prefix="/api/resumes",
    tags=["resumes"],
)


@router.post(
    "",
    response_model=ResumeResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_resume_endpoint(
    request: ResumeCreate,
    session: AsyncSession = Depends(get_db),
) -> ResumeResponse:
    """Create a new resume."""

    resume = await create_resume(session, request)

    return ResumeResponse.model_validate(resume)


@router.get(
    "",
    response_model=list[ResumeResponse],
)
async def list_resumes_endpoint(
    session: AsyncSession = Depends(get_db),
) -> list[ResumeResponse]:
    """Return all resumes."""

    resumes = await list_resumes(session)

    return [
        ResumeResponse.model_validate(resume)
        for resume in resumes
    ]


@router.get(
    "/{resume_id}",
    response_model=ResumeResponse,
)
async def get_resume_endpoint(
    resume_id: int,
    session: AsyncSession = Depends(get_db),
) -> ResumeResponse:
    """Return one resume."""

    resume = await get_resume_by_id(session, resume_id)

    if resume is None:
        raise HTTPException(
            status_code=404,
            detail="简历不存在",
        )

    return ResumeResponse.model_validate(resume)