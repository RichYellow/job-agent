from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request, status
from app.api.routes.resume import router as resume_router
from app.api.routes.config import router as config_router
from app.api.routes.llm import router as llm_router
from app.api.routes.model_config import router as model_config_router
from app.api.routes.job import router as job_router
from app.api.routes.job_match import router as job_match_router
from app.api.routes.job_application import (
    router as job_application_router,
)
from app.api.routes.automation_task import (
    router as automation_task_router,
)
from app.api.routes.automation_preference import (
    router as automation_preference_router,
)
from app.api.routes.answer_profile import (
    router as answer_profile_router,
)
from app.api.routes.mock_application import (
    router as mock_application_router,
)
from app.api.routes.browser_extension import (
    router as browser_extension_router,
)
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.logging_context import bind_log_context, configure_logging
from app.database.session import get_db
from app.web.routes import router as web_router

configure_logging()

app = FastAPI(
    title="JobPilot",
    description="本地智能求职 Agent",
    version="0.1.0",
)


@app.middleware("http")
async def request_log_context(request: Request, call_next):
    request_id = request.headers.get("x-request-id") or uuid4().hex
    with bind_log_context(request_id=request_id):
        response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    if request.url.path.startswith("/static/"):
        response.headers.setdefault("Cache-Control", "no-cache")
    return response

app.include_router(config_router)
app.include_router(llm_router)
app.include_router(model_config_router)
app.include_router(resume_router)
app.include_router(job_router)
app.include_router(job_match_router)
app.include_router(job_application_router)
app.include_router(automation_task_router)
app.include_router(automation_preference_router)
app.include_router(answer_profile_router)
app.include_router(mock_application_router)
app.include_router(browser_extension_router)

app.mount(
    "/static",
    StaticFiles(directory="app/static"),
    name="static",
)

app.include_router(web_router)

@app.get("/")
async def root() -> dict[str, str]:
    return {
        "name": "JobPilot",
        "status": "running",
    }


@app.get("/api/health")
async def health_check(
    session: AsyncSession = Depends(get_db),
) -> dict[str, str]:
    try:
        await session.execute(text("SELECT 1"))
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="数据库不可用",
        ) from exc
    return {
        "status": "healthy",
    }
