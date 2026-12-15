from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.repositories.job import get_job_by_id
from app.repositories.job_application import (
    delete_job_application,
    get_application_by_pair,
    get_job_application_by_id,
    list_job_applications,
    update_job_application,
)
from app.repositories.resume import get_resume_by_id
from app.schemas.job_application import (
    ApplicationStatus,
    JobApplicationResponse,
    JobApplicationUpdate,
    ManualJobApplicationCreate,
)
from app.services.application_submission import (
    create_confirmed_application,
)


router = APIRouter(
    prefix="/api/job-applications",
    tags=["job-applications"],
)


@router.post(
    "",
    response_model=JobApplicationResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_job_application_endpoint(
    request: ManualJobApplicationCreate,
    session: AsyncSession = Depends(get_db),
) -> JobApplicationResponse:
    resume = await get_resume_by_id(
        session,
        request.resume_id,
    )

    if resume is None:
        raise HTTPException(
            status_code=404,
            detail="简历不存在",
        )

    job = await get_job_by_id(
        session,
        request.job_id,
    )

    if job is None:
        raise HTTPException(
            status_code=404,
            detail="岗位不存在",
        )

    existing_application = await get_application_by_pair(
        session=session,
        resume_id=request.resume_id,
        job_id=request.job_id,
    )

    if existing_application is not None:
        raise HTTPException(
            status_code=409,
            detail="该简历已经存在此岗位的投递记录",
        )

    resolved_url = request.application_url or job.source_url
    if request.application_url and job.source_url != request.application_url:
        job.source_url = request.application_url

    application, _ = await create_confirmed_application(
        session=session,
        resume_id=request.resume_id,
        job_id=request.job_id,
        source="manual",
        channel=request.channel,
        applied_at=request.applied_at,
        application_url=resolved_url,
        cover_letter=request.cover_letter,
        notes=request.notes,
    )

    return JobApplicationResponse.model_validate(application)


@router.get(
    "",
    response_model=list[JobApplicationResponse],
)
async def list_job_applications_endpoint(
    resume_id: int | None = Query(default=None, gt=0),
    application_status: ApplicationStatus | None = Query(
        default=None,
        alias="status",
    ),
    session: AsyncSession = Depends(get_db),
) -> list[JobApplicationResponse]:
    applications = await list_job_applications(
        session=session,
        resume_id=resume_id,
        status=application_status,
    )

    return [
        JobApplicationResponse.model_validate(application)
        for application in applications
    ]


@router.get(
    "/{application_id}",
    response_model=JobApplicationResponse,
)
async def get_job_application_endpoint(
    application_id: int,
    session: AsyncSession = Depends(get_db),
) -> JobApplicationResponse:
    application = await get_job_application_by_id(
        session,
        application_id,
    )

    if application is None:
        raise HTTPException(
            status_code=404,
            detail="投递记录不存在",
        )

    return JobApplicationResponse.model_validate(application)


@router.patch(
    "/{application_id}",
    response_model=JobApplicationResponse,
)
async def update_job_application_endpoint(
    application_id: int,
    request: JobApplicationUpdate,
    session: AsyncSession = Depends(get_db),
) -> JobApplicationResponse:
    application = await update_job_application(
        session=session,
        application_id=application_id,
        data=request,
    )

    if application is None:
        raise HTTPException(
            status_code=404,
            detail="投递记录不存在",
        )

    return JobApplicationResponse.model_validate(application)


@router.delete(
    "/{application_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_job_application_endpoint(
    application_id: int,
    session: AsyncSession = Depends(get_db),
) -> Response:
    deleted = await delete_job_application(
        session,
        application_id,
    )

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="投递记录不存在",
        )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )
