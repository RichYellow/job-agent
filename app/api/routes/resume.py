from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Response,
    UploadFile,
    status,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.repositories.resume import (
    create_resume,
    delete_resume,
    get_resume_by_id,
    list_resumes,
    update_resume,
)
from app.schemas.resume import (
    ResumeCreate,
    ResumeResponse,
    ResumeUpdate,
)
from app.core.config import get_settings
from app.repositories.model_config import (
    get_default_model_config,
)
from app.services.llm_client import (
    LLMClientError,
    OpenAICompatibleClient,
)
from app.services.resume_file_parser import (
    MAX_RESUME_FILE_SIZE,
    ResumeFileParsingError,
    extract_resume_text,
)
from app.services.resume_parser import (
    ResumeParsingError,
    parse_resume_text,
)


router = APIRouter(
    prefix="/api/resumes",
    tags=["resumes"],
)

@router.post(
    "/import-file",
    response_model=ResumeCreate,
)
async def import_resume_file_endpoint(
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_db),
) -> ResumeCreate:
    """Extract and structure an uploaded resume file."""

    try:
        file_content = await file.read(
            MAX_RESUME_FILE_SIZE + 1
        )
    finally:
        await file.close()

    try:
        raw_text = extract_resume_text(
            filename=file.filename,
            file_content=file_content,
        )
    except ResumeFileParsingError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    model_config = await get_default_model_config(session)

    if model_config is None:
        raise HTTPException(
            status_code=404,
            detail="默认模型配置不存在",
        )

    settings = get_settings()

    client = OpenAICompatibleClient(
        settings,
        base_url=model_config.base_url,
        model=model_config.model_name,
    )

    try:
        resume_data, _ = await parse_resume_text(
            raw_text=raw_text,
            client=client,
            filename=file.filename,
        )
    except LLMClientError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        ) from exc
    except ResumeParsingError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    return resume_data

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

@router.patch(
    "/{resume_id}",
    response_model=ResumeResponse,
)
async def update_resume_endpoint(
    resume_id: int,
    request: ResumeUpdate,
    session: AsyncSession = Depends(get_db),
) -> ResumeResponse:
    """Update selected fields of a resume."""

    resume = await update_resume(
        session=session,
        resume_id=resume_id,
        data=request,
    )

    if resume is None:
        raise HTTPException(
            status_code=404,
            detail="简历不存在",
        )

    return ResumeResponse.model_validate(resume)

@router.delete(
    "/{resume_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_resume_endpoint(
    resume_id: int,
    session: AsyncSession = Depends(get_db),
) -> Response:
    """Delete one resume."""

    deleted = await delete_resume(
        session=session,
        resume_id=resume_id,
    )

    if not deleted:
        raise HTTPException(
            status_code=404,
            detail="简历不存在",
        )

    return Response(
        status_code=status.HTTP_204_NO_CONTENT
    )