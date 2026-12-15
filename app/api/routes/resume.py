from app.services.resume_highlighter import (
    ResumeHighlightingError,
    generate_resume_highlights,
)

from io import BytesIO
from urllib.parse import quote

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from fastapi.responses import HTMLResponse, StreamingResponse

from sqlalchemy.ext.asyncio import AsyncSession

from app.database.session import get_db
from app.repositories.job import get_job_by_id
from app.repositories.job_match import (
    get_job_match,
    get_job_match_by_id,
)
from app.repositories.resume import (
    create_resume,
    delete_resume,
    get_resume_by_id,
    list_resumes,
    update_resume,
)
from app.schemas.resume import (
    ResumeCreate,
    ResumePhotoShape,
    ResumeResponse,
    ResumeTailorRequest,
    ResumeTailorResponse,
    ResumeTemplateName,
    ResumeUpdate,
)
from app.core.config import get_settings
from app.repositories.model_config import (
    get_default_model_config,
)
from app.services.llm_client import LLMClientError
from app.services.model_client import create_openai_client
from app.services.resume_file_parser import (
    MAX_RESUME_FILE_SIZE,
    ResumeFileParsingError,
    extract_resume_text,
)
from app.services.resume_parser import (
    ResumeParsingError,
    parse_resume_text,
)
from app.services.resume_tailor import (
    ResumeTailoringError,
    tailor_resume,
)
from app.services.resume_html_pdf import (
    build_resume_html,
    generate_resume_html_pdf,
)
from app.services.resume_pdf import ResumePDFError

from app.services.resume_layout_agent import (
    ResumeLayoutAgentError,
    generate_ai_formatted_resume,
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

    client = create_openai_client(settings, model_config)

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
    "/tailor",
    response_model=ResumeTailorResponse,
)
async def tailor_resume_endpoint(
    request: ResumeTailorRequest,
    session: AsyncSession = Depends(get_db),
) -> ResumeTailorResponse:
    """Generate a tailored resume preview for one job."""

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

    if request.job_match_id is not None:
        job_match = await get_job_match_by_id(
            session,
            request.job_match_id,
        )

        if job_match is None:
            raise HTTPException(
                status_code=404,
                detail="岗位匹配记录不存在",
            )

        if (
            job_match.resume_id != request.resume_id
            or job_match.job_id != request.job_id
        ):
            raise HTTPException(
                status_code=400,
                detail="岗位匹配记录与简历或岗位不一致",
            )

    else:
        job_match = await get_job_match(
            session=session,
            resume_id=request.resume_id,
            job_id=request.job_id,
        )

    model_config = await get_default_model_config(session)

    if model_config is None:
        raise HTTPException(
            status_code=404,
            detail="默认模型配置不存在",
        )

    settings = get_settings()

    client = create_openai_client(settings, model_config)

    try:
        analysis, _ = await tailor_resume(
            resume=resume,
            job=job,
            client=client,
            job_match=job_match,
        )

    except LLMClientError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        ) from exc

    except ResumeTailoringError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    return ResumeTailorResponse(
        original_resume_id=resume.id,
        job_id=job.id,
        job_match_id=(
            job_match.id
            if job_match is not None
            else None
        ),
        **analysis.model_dump(),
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

def _parse_section_order_query(
    raw_value: str | None,
) -> list[str] | None:
    """Parse comma-separated section names from a query parameter."""

    if raw_value is None:
        return None

    items = [
        part.strip()
        for part in raw_value.split(",")
        if part.strip()
    ]
    return items or None


@router.get(
    "/{resume_id}/preview",
    response_class=HTMLResponse,
)
async def preview_resume_html_endpoint(
    resume_id: int,
    template: ResumeTemplateName | None = Query(
        default=None
    ),
    accent_color: str | None = Query(default=None),
    section_order: str | None = Query(default=None),
    show_photo: bool | None = Query(default=None),
    photo_shape: ResumePhotoShape | None = Query(
        default=None
    ),
    session: AsyncSession = Depends(get_db),
) -> HTMLResponse:
    """Render an HTML preview of one resume with layout preferences."""

    resume = await get_resume_by_id(
        session,
        resume_id,
    )

    if resume is None:
        raise HTTPException(
            status_code=404,
            detail="简历不存在",
        )

    try:
        html = build_resume_html(
            resume,
            template=template,
            accent_color=accent_color,
            section_order=_parse_section_order_query(
                section_order
            ),
            show_photo=show_photo,
            photo_shape=photo_shape,
        )

    except ResumePDFError as exc:
        raise HTTPException(
            status_code=500,
            detail=str(exc),
        ) from exc

    return HTMLResponse(content=html)


@router.get(
    "/{resume_id}/pdf",
    response_class=StreamingResponse,
)
async def download_resume_pdf_endpoint(
    resume_id: int,
    template: ResumeTemplateName | None = Query(
        default=None
    ),
    session: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Generate and download one resume as a PDF."""

    resume = await get_resume_by_id(
        session,
        resume_id,
    )

    if resume is None:
        raise HTTPException(
            status_code=404,
            detail="简历不存在",
        )

    try:
        pdf_bytes = await generate_resume_html_pdf(
            resume,
            template=template,
        )

    except ResumePDFError as exc:
        raise HTTPException(
            status_code=500,
            detail=str(exc),
        ) from exc

    download_name = (
        f"{resume.resume_name or 'JobPilot简历'}.pdf"
    )

    encoded_name = quote(
        download_name,
        safe="",
    )

    content_disposition = (
        f'attachment; '
        f'filename="jobpilot-resume-{resume.id}.pdf"; '
        f"filename*=UTF-8''{encoded_name}"
    )

    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": content_disposition,
            "Content-Length": str(len(pdf_bytes)),
        },
    )

@router.get(
    "/{resume_id}/ai-pdf",
    response_class=StreamingResponse,
)
async def download_ai_resume_pdf_endpoint(
    resume_id: int,
    template: ResumeTemplateName | None = Query(
        default=None
    ),
    session: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Generate an AI-designed and reviewed resume PDF."""

    resume = await get_resume_by_id(
        session,
        resume_id,
    )

    if resume is None:
        raise HTTPException(
            status_code=404,
            detail="简历不存在",
        )

    model_config = await get_default_model_config(
        session
    )

    if model_config is None:
        raise HTTPException(
            status_code=404,
            detail="默认模型配置不存在",
        )

    settings = get_settings()

    client = create_openai_client(settings, model_config)

    try:
        result = await generate_ai_formatted_resume(
            resume=resume,
            client=client,
            max_iterations=3,
            template=template,
        )

    except ResumeLayoutAgentError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    download_name = (
        f"{resume.resume_name or 'JobPilot简历'}"
        f"-AI智能排版.pdf"
    )

    encoded_name = quote(
        download_name,
        safe="",
    )

    content_disposition = (
        f'attachment; '
        f'filename="jobpilot-ai-resume-{resume.id}.pdf"; '
        f"filename*=UTF-8''{encoded_name}"
    )

    return StreamingResponse(
        BytesIO(result.pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                content_disposition
            ),
            "Content-Length": str(
                len(result.pdf_bytes)
            ),
            "X-Resume-AI-Passed": str(
                result.passed
            ).lower(),
            "X-Resume-AI-Score": str(
                result.review.score
            ),
            "X-Resume-AI-Iterations": str(
                result.iteration_count
            ),
            "X-Resume-Page-Count": str(
                result.metrics.page_count
            ),
        },
    )

@router.get(
    "/{resume_id}/highlighted-pdf",
    response_class=StreamingResponse,
)
async def download_highlighted_resume_pdf_endpoint(
    resume_id: int,
    template: ResumeTemplateName | None = Query(
        default=None
    ),
    session: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Generate a resume PDF with AI-selected highlights."""

    resume = await get_resume_by_id(
        session,
        resume_id,
    )

    if resume is None:
        raise HTTPException(
            status_code=404,
            detail="简历不存在",
        )

    model_config = await get_default_model_config(
        session
    )

    if model_config is None:
        raise HTTPException(
            status_code=404,
            detail="默认模型配置不存在",
        )

    settings = get_settings()

    client = create_openai_client(settings, model_config)

    try:
        highlight_result, _ = (
            await generate_resume_highlights(
                resume=resume,
                client=client,
            )
        )

        pdf_bytes = await generate_resume_html_pdf(
            resume,
            highlight_keywords=(
                highlight_result.keywords
            ),
            template=template,
        )

    except LLMClientError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        ) from exc

    except ResumeHighlightingError as exc:
        raise HTTPException(
            status_code=502,
            detail=str(exc),
        ) from exc

    except ResumePDFError as exc:
        raise HTTPException(
            status_code=500,
            detail=str(exc),
        ) from exc

    download_name = (
        f"{resume.resume_name or 'JobPilot简历'}"
        f"-智能重点版.pdf"
    )

    encoded_name = quote(
        download_name,
        safe="",
    )

    content_disposition = (
        f'attachment; '
        f'filename="jobpilot-highlighted-resume-'
        f'{resume.id}.pdf"; '
        f"filename*=UTF-8''{encoded_name}"
    )

    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                content_disposition
            ),
            "Content-Length": str(
                len(pdf_bytes)
            ),
            "X-Resume-Highlight-Count": str(
                len(highlight_result.keywords)
            ),
        },
    )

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
