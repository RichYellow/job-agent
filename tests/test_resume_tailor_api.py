import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy.ext.asyncio import (
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings
from app.database.base import Base
from app.database.models import (
    Job,
    JobMatch,
    ModelConfig,
    Resume,
)
from app.database.session import get_db
from app.main import app


@pytest.fixture
async def resume_tailor_client(tmp_path, monkeypatch):
    database_path = tmp_path / "test_resume_tailor.db"

    database_url = (
        f"sqlite+aiosqlite:///"
        f"{database_path.resolve().as_posix()}"
    )

    engine = create_async_engine(database_url)

    session_factory = async_sessionmaker(
        bind=engine,
        expire_on_commit=False,
    )

    async with engine.begin() as connection:
        await connection.run_sync(
            Base.metadata.create_all
        )

    async with session_factory() as session:
        session.add(
            ModelConfig(
                name="默认模型",
                provider="openai-compatible",
                base_url="https://model.example.com/v1",
                model_name="test-model",
                api_key_env_name="LLM_API_KEY",
                is_active=True,
            )
        )

        session.add(
            Resume(
                id=1,
                resume_name="测试简历",
                full_name="隐私测试用户",
                phone="13812345678",
                email="private@example.com",
                location="重庆",
                target_position="Python 开发工程师",
                summary="具备 Python 开发经验。",
                skills=["Python", "FastAPI"],
                education=[],
                work_experience=[],
                project_experience=[],
                raw_text="原始简历文本",
                is_default=True,
            )
        )

        session.add(
            Job(
                id=1,
                title="AI Agent 开发工程师",
                company="测试公司",
                description="负责智能体应用开发。",
                requirements=[
                    "Python",
                    "FastAPI",
                    "LLM",
                ],
                status="collected",
            )
        )

        session.add(
            JobMatch(
                id=1,
                resume_id=1,
                job_id=1,
                score=75,
                recommendation="match",
                summary="具备基础开发能力。",
                strengths=["掌握 Python"],
                gaps=["缺少 Agent 项目经验"],
                suggestions=["突出 API 开发经历"],
                model_name="test-model",
                raw_response="{}",
            )
        )

        await session.commit()

    monkeypatch.setenv(
        "LLM_API_KEY",
        "fake-resume-tailor-key",
    )

    get_settings.cache_clear()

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
        get_settings.cache_clear()
        await engine.dispose()


async def test_generate_safe_tailored_resume_preview(
    resume_tailor_client,
    respx_mock,
):
    mocked_request = respx_mock.post(
        "https://model.example.com/v1/chat/completions"
    ).mock(
        return_value=Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": """
                            {
                              "tailored_resume": {
                                "resume_name": "模型生成名称",
                                "full_name": "模型伪造姓名",
                                "phone": "00000000000",
                                "email": "wrong@example.com",
                                "location": "模型伪造地点",
                                "target_position": "错误岗位",
                                "summary": "面向智能体岗位优化的职业概述。",
                                "skills": ["Python", "FastAPI"],
                                "education": [],
                                "work_experience": [],
                                "project_experience": [],
                                "raw_text": "模型伪造文本",
                                "is_default": true
                              },
                              "optimization_notes": [
                                "调整职业概述和技能顺序"
                              ],
                              "fact_warnings": [
                                "缺少 Agent 项目事实依据"
                              ],
                              "cover_letter": "尊敬的招聘负责人：\\n\\n您好，我希望申请该岗位。\\n\\n此致\\n敬礼！\\n\\n候选人"
                            }
                            """
                        }
                    }
                ]
            },
        )
    )

    response = await resume_tailor_client.post(
        "/api/resumes/tailor",
        json={
            "resume_id": 1,
            "job_id": 1,
            "job_match_id": 1,
        },
    )

    assert response.status_code == 200

    data = response.json()
    tailored_resume = data["tailored_resume"]

    assert data["original_resume_id"] == 1
    assert data["job_id"] == 1
    assert data["job_match_id"] == 1

    assert (
        tailored_resume["resume_name"]
        == "测试简历 - AI Agent 开发工程师"
    )
    assert tailored_resume["full_name"] == "隐私测试用户"
    assert tailored_resume["phone"] == "13812345678"
    assert (
        tailored_resume["email"]
        == "private@example.com"
    )
    assert tailored_resume["location"] == "重庆"
    assert (
        tailored_resume["target_position"]
        == "AI Agent 开发工程师"
    )
    assert tailored_resume["raw_text"] == "原始简历文本"
    assert tailored_resume["is_default"] is False

    assert "候选人" not in data["cover_letter"]
    assert "隐私测试用户" in data["cover_letter"]
    assert "电话：13812345678" in data["cover_letter"]
    assert (
        "邮箱：private@example.com"
        in data["cover_letter"]
    )

    assert mocked_request.called

    sent_content = (
        mocked_request.calls[0]
        .request.content.decode("utf-8")
    )

    assert "13812345678" not in sent_content
    assert "private@example.com" not in sent_content
    assert "隐私测试用户" not in sent_content

    list_response = await resume_tailor_client.get(
        "/api/resumes"
    )

    assert list_response.status_code == 200
    assert len(list_response.json()) == 1