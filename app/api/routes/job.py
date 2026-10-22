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
from app.repositories.job import (
    create_job,
    delete_job,
    get_job_by_id,
    list_jobs,
    update_job,
)
from app.schemas.job import (
    JobCreate,
    JobResponse,
    JobStatus,
    JobUpdate,
)


router = APIRouter(
    prefix="/api/jobs",
    tags=["jobs"],
)


@router.post(
    "",
    response_model=JobResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_job_endpoint(
    request: JobCreate,
    session: AsyncSession = Depends(get_db),
) -> JobResponse:
    job = await create_job(session, request)

    return JobResponse.model_validate(job)


@router.get(
    "",
    response_model=list[JobResponse],
)
async def list_jobs_endpoint(
    job_status: JobStatus | None = Query(
        default=None,
        alias="status",
    ),
    session: AsyncSession = Depends(get_db),
) -> list[JobResponse]:
    jobs = await list_jobs(
        session=session,
        status=job_status,
    )

    return [
        JobResponse.model_validate(job)
        for job in jobs
    ]


@router.get(
    "/{job_id}",
    response_model=JobResponse,
)
async def get_job_endpoint(
    job_id: int,
    session: AsyncSession = Depends(get_db),
) -> JobResponse:
    job = await get_job_by_id(session, job_id)

    if job is None:
        raise HTTPException(
            status_code=404,
            detail="岗位不存在",
        )

    return JobResponse.model_validate(job)


@router.patch(
    "/{job_id}",
    response_model=JobResponse,
)
async def update_job_endpoint(
    job_id: int,
    request: JobUpdate,
    session: AsyncSession = Depends(get_db),
) -> JobResponse:
    job = await update_job(
        session=session,
        job_id=job_id,
        data=request,
    )

    if job is None:
        raise HTTPException(
            status_code=404,
            detail="岗位不存在",
        )

    return JobResponse.model_validate(job)


@router.delete(
    "/{job_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_job_endpoint(
    job_id: int,
    session: AsyncSession = Depends(get_db),
) -> Response:
    deleted = await delete_job(session, job_id)

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="岗位不存在",
        )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )