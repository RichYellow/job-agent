import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import (
    async_sessionmaker,
    create_async_engine,
)

from app.database.base import Base
from app.database.session import get_db
from app.main import app


@pytest.fixture
async def resume_api_client(tmp_path):
    """Create an isolated database for resume API tests."""

    database_path = tmp_path / "test_resume_api.db"
    database_url = (
        f"sqlite+aiosqlite:///{database_path.resolve().as_posix()}"
    )

    engine = create_async_engine(database_url)
    session_factory = async_sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)

    async def override_get_db():
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            yield client

    finally:
        app.dependency_overrides.clear()
        await engine.dispose()


async def test_create_list_and_get_resumes(resume_api_client):
    first_response = await resume_api_client.post(
        "/api/resumes",
        json={
            "resume_name": "第一份简历",
            "full_name": "测试用户",
            "target_position": "Python 开发工程师",
            "skills": ["Python", "FastAPI"],
            "is_default": False,
        },
    )

    assert first_response.status_code == 201
    assert first_response.json()["id"] == 1
    assert first_response.json()["is_default"] is True

    second_response = await resume_api_client.post(
        "/api/resumes",
        json={
            "resume_name": "第二份简历",
            "full_name": "测试用户",
            "target_position": "AI Agent 开发工程师",
            "skills": ["Python", "LLM"],
            "is_default": True,
        },
    )

    assert second_response.status_code == 201
    assert second_response.json()["id"] == 2
    assert second_response.json()["is_default"] is True

    list_response = await resume_api_client.get(
        "/api/resumes"
    )

    assert list_response.status_code == 200

    resumes = list_response.json()

    assert len(resumes) == 2
    assert resumes[0]["id"] == 2
    assert resumes[0]["is_default"] is True
    assert resumes[1]["id"] == 1
    assert resumes[1]["is_default"] is False

    detail_response = await resume_api_client.get(
        "/api/resumes/2"
    )

    assert detail_response.status_code == 200
    assert detail_response.json()["resume_name"] == "第二份简历"


async def test_get_resume_returns_404_when_missing(
    resume_api_client,
):
    response = await resume_api_client.get(
        "/api/resumes/999"
    )

    assert response.status_code == 404
    assert response.json() == {
        "detail": "简历不存在"
    }

async def test_update_and_delete_resume(resume_api_client):
    first_response = await resume_api_client.post(
        "/api/resumes",
        json={
            "resume_name": "保留的简历",
            "full_name": "测试用户",
            "target_position": "Python 开发工程师",
        },
    )

    second_response = await resume_api_client.post(
        "/api/resumes",
        json={
            "resume_name": "准备删除的默认简历",
            "full_name": "测试用户",
            "target_position": "后端开发工程师",
            "is_default": True,
        },
    )

    first_id = first_response.json()["id"]
    second_id = second_response.json()["id"]

    update_response = await resume_api_client.patch(
        f"/api/resumes/{first_id}",
        json={
            "target_position": "AI Agent 开发工程师",
            "skills": ["Python", "FastAPI", "LLM"],
        },
    )

    assert update_response.status_code == 200
    assert update_response.json()["target_position"] == (
        "AI Agent 开发工程师"
    )
    assert update_response.json()["skills"] == [
        "Python",
        "FastAPI",
        "LLM",
    ]

    delete_response = await resume_api_client.delete(
        f"/api/resumes/{second_id}"
    )

    assert delete_response.status_code == 204
    assert delete_response.content == b""

    list_response = await resume_api_client.get(
        "/api/resumes"
    )

    resumes = list_response.json()

    assert len(resumes) == 1
    assert resumes[0]["id"] == first_id
    assert resumes[0]["is_default"] is True

    missing_response = await resume_api_client.delete(
        "/api/resumes/999"
    )

    assert missing_response.status_code == 404
    assert missing_response.json() == {
        "detail": "简历不存在"
    }


async def test_preview_resume_supports_three_templates(
    resume_api_client,
):
    create_response = await resume_api_client.post(
        "/api/resumes",
        json={
            "resume_name": "模板预览测试简历",
            "full_name": "张三",
            "phone": "13800138000",
            "email": "zhangsan@example.com",
            "location": "上海",
            "target_position": "后端开发工程师",
            "summary": "专注 Python 后端与高并发服务研发。",
            "skills": [
                "后端开发：Python、FastAPI、SQLAlchemy",
                "数据存储：PostgreSQL、Redis",
            ],
            "education": [
                {
                    "school": "示例大学",
                    "major": "计算机科学与技术",
                    "degree": "本科",
                    "start_date": "2020.09",
                    "end_date": "2024.06",
                }
            ],
            "project_experience": [
                {
                    "name": "智能投递平台",
                    "role": "核心开发",
                    "start_date": "2024.01",
                    "end_date": "2024.05",
                    "technologies": ["Python", "FastAPI"],
                    "description": "负责核心接口与任务编排模块。",
                    "achievements": ["接口延迟降低 40%"],
                }
            ],
        },
    )

    assert create_response.status_code == 201
    resume_id = create_response.json()["id"]

    for template_name in ("professional", "modern", "minimal"):
        response = await resume_api_client.get(
            f"/api/resumes/{resume_id}/preview",
            params={"template": template_name},
        )
        assert response.status_code == 200
        assert "text/html" in response.headers["content-type"]
        assert f'class="template-{template_name}"' in response.text
        assert "张三" in response.text
        assert "后端开发：" in response.text

    invalid_response = await resume_api_client.get(
        f"/api/resumes/{resume_id}/preview",
        params={"template": "unknown"},
    )
    assert invalid_response.status_code == 422


def test_layout_plan_section_order_and_safe_line_height():
    from app.schemas.resume import ResumeCreate, ResumeLayoutPlan
    from app.services.resume_html_pdf import (
        build_layout_override_css,
        build_resume_html,
    )

    resume = ResumeCreate(
        resume_name="动态顺序测试",
        full_name="李四",
        summary="个人简介内容",
        skills=["Python", "SQL"],
        education=[{"school": "测试大学"}],
        project_experience=[
            {
                "name": "核心推荐系统",
                "role": "负责人",
                "description": "项目描述",
            }
        ],
    )

    plan = ResumeLayoutPlan(
        template="minimal",
        density="compact",
        spacing_scale=0.75,
        section_order=[
            "project_experience",
            "skills",
            "education",
            "summary",
            "work_experience",
        ],
        highlighted_project_indexes=[0],
        optimized_resume=resume,
    )

    html = build_resume_html(resume, layout_plan=plan)
    assert 'class="template-minimal"' in html
    assert "project-entry is-highlighted" in html
    assert "break-inside: avoid-page;" in html

    body_html = html.split("<main", 1)[1]
    assert body_html.index("section-projects") < body_html.index(
        "section-skills"
    )
    assert body_html.index("section-skills") < body_html.index(
        "section-education"
    )

    override_css = build_layout_override_css(plan)
    assert "line-height: 1.340" in override_css or (
        "line-height: 1.3" in override_css
    )


async def test_persist_layout_settings_theme_photo_and_order(
    resume_api_client,
):
    from app.services.resume_html_pdf import build_resume_html
    from app.schemas.resume import ResumeCreate

    sample_photo = (
        "data:image/png;base64,"
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
    )

    create_response = await resume_api_client.post(
        "/api/resumes",
        json={
            "resume_name": "自定义排版测试",
            "full_name": "王五",
            "phone": "13900001111",
            "email": "wangwu@example.com",
            "location": "杭州",
            "target_position": "算法工程师",
            "summary": "个人概述文本",
            "skills": ["Python", "PyTorch"],
            "education": [{"school": "浙江示例大学", "degree": "硕士"}],
            "project_experience": [
                {"name": "推荐排序优化", "description": "提升 CTR"}
            ],
        },
    )
    assert create_response.status_code == 201
    resume_id = create_response.json()["id"]

    patch_response = await resume_api_client.patch(
        f"/api/resumes/{resume_id}",
        json={
            "layout_settings": {
                "template": "modern",
                "accent_color": "#1F513F",
                "section_order": [
                    "skills",
                    "education",
                    "project_experience",
                    "summary",
                    "work_experience",
                ],
                "show_photo": True,
                "photo_shape": "rect",
                "photo_data_url": sample_photo,
            }
        },
    )
    assert patch_response.status_code == 200
    saved = patch_response.json()["layout_settings"]
    assert saved["template"] == "modern"
    assert saved["accent_color"] == "#1f513f"
    assert saved["show_photo"] is True
    assert saved["photo_shape"] == "rect"

    preview_response = await resume_api_client.get(
        f"/api/resumes/{resume_id}/preview"
    )
    assert preview_response.status_code == 200
    html = preview_response.text
    assert 'class="template-modern"' in html
    assert "--accent: #1f513f;" in html
    assert "resume-header has-photo" in html
    assert "photo-rect" in html
    assert sample_photo in html

    body_html = html.split("<main", 1)[1]
    assert body_html.index("section-skills") < body_html.index(
        "section-education"
    )
    assert body_html.index("section-education") < body_html.index(
        "section-projects"
    )

    # 验证非法主题色和非法图片格式会被拦截
    bad_color_response = await resume_api_client.patch(
        f"/api/resumes/{resume_id}",
        json={"layout_settings": {"accent_color": "red;body{}"}},
    )
    assert bad_color_response.status_code == 422

    # 验证 AI 审核脱敏时绝不泄露原始照片数据
    resume_obj = ResumeCreate.model_validate(patch_response.json())
    redacted_html = build_resume_html(
        resume_obj,
        redact_private_data=True,
    )
    assert "photo-redacted" in redacted_html
    assert sample_photo not in redacted_html