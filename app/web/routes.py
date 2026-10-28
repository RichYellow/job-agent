from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates


router = APIRouter(tags=["Web UI"])

templates = Jinja2Templates(directory="app/templates")


def render_page(
    request: Request,
    template_name: str,
    page_title: str,
    active_page: str,
):
    """Render a JobPilot web page."""

    return templates.TemplateResponse(
        request=request,
        name=template_name,
        context={
            "page_title": page_title,
            "active_page": active_page,
        },
    )


@router.get("/ui", response_class=HTMLResponse)
async def dashboard_page(request: Request):
    return render_page(
        request=request,
        template_name="dashboard.html",
        page_title="求职工作台",
        active_page="dashboard",
    )


@router.get("/ui/resumes", response_class=HTMLResponse)
async def resumes_page(request: Request):
    return render_page(
        request=request,
        template_name="resumes.html",
        page_title="我的简历",
        active_page="resumes",
    )


@router.get("/ui/jobs", response_class=HTMLResponse)
async def jobs_page(request: Request):
    return render_page(
        request=request,
        template_name="jobs.html",
        page_title="岗位管理",
        active_page="jobs",
    )


@router.get("/ui/matches", response_class=HTMLResponse)
async def matches_page(request: Request):
    return render_page(
        request=request,
        template_name="matches.html",
        page_title="智能匹配",
        active_page="matches",
    )


@router.get("/ui/applications", response_class=HTMLResponse)
async def applications_page(request: Request):
    return render_page(
        request=request,
        template_name="applications.html",
        page_title="投递记录",
        active_page="applications",
    )


@router.get("/ui/automation", response_class=HTMLResponse)
async def automation_page(request: Request):
    return render_page(
        request=request,
        template_name="automation.html",
        page_title="自动投递",
        active_page="automation",
    )


@router.get("/ui/settings", response_class=HTMLResponse)
async def settings_page(request: Request):
    return render_page(
        request=request,
        template_name="settings.html",
        page_title="模型设置",
        active_page="settings",
    )


@router.get("/ui/answer-profile", response_class=RedirectResponse)
async def answer_profile_page():
    return RedirectResponse(
        url="/ui/automation#common-answers",
        status_code=307,
    )


@router.get("/ui/mock-application", response_class=HTMLResponse)
async def mock_application_page(request: Request):
    return render_page(
        request=request,
        template_name="mock_application.html",
        page_title="模拟招聘申请",
        active_page="",
    )
