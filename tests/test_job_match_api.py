import pytest
from httpx import ASGITransport, AsyncClient, Response
from sqlalchemy.ext.asyncio import (
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings
from app.database.base import Base
from app.database.models import Job, ModelConfig, Resume
from app.database.session import get_db
from app.main import app


@pytest.fixture
async def job_match_client(tmp_path, monkeypatch):
    database_path = tmp_path / "test_job_match.db"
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
                resume_name="测试简历",
                full_name="隐私测试用户",
                phone="13812345678",
                email="private@example.com",
                target_position="AI Agent 开发工程师",
                summary="具备 Python 开发经验。",
                skills=["Python", "FastAPI", "LLM"],
                education=[],
                work_experience=[],
                project_experience=[],
                is_default=True,
            )
        )

        session.add(
            Job(
                title="AI Agent 开发工程师",
                company="测试公司",
                description="负责智能体应用开发。",
                requirements=["Python", "LLM"],
                source_platform="boss",
                source_url=(
                    "https://www.zhipin.com/job_detail/"
                    "test-match-job.html"
                ),
                status="collected",
            )
        )

        await session.commit()

    monkeypatch.setenv(
        "LLM_API_KEY",
        "fake-job-match-key",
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


async def test_analyze_and_save_job_match(
    job_match_client,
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
                              "score": 82,
                              "recommendation": "match",
                              "summary": "技能与岗位较为匹配。",
                              "strengths": ["掌握 Python"],
                              "gaps": ["项目经验较少"],
                              "suggestions": ["补充项目成果"]
                            }
                            """
                        }
                    }
                ]
            },
        )
    )

    response = await job_match_client.post(
        "/api/job-matches/analyze",
        json={
            "resume_id": 1,
            "job_id": 1,
        },
    )

    assert response.status_code == 200
    assert response.json()["score"] == 82
    assert response.json()["recommendation"] == "match"
    assert response.json()["model_name"] == "test-model"
    assert response.json()["resume_name_snapshot"] == "测试简历"
    assert response.json()["job_title_snapshot"] == "AI Agent 开发工程师"
    assert response.json()["job_company_snapshot"] == "测试公司"
    assert response.json()["job_source_site"] == "BOSS直聘"
    assert response.json()["job_source_url"] == (
        "https://www.zhipin.com/job_detail/test-match-job.html"
    )
    assert mocked_request.called

    sent_content = (
        mocked_request.calls[0]
        .request.content.decode("utf-8")
    )

    assert "Python" in sent_content
    assert "13812345678" not in sent_content
    assert "private@example.com" not in sent_content

    list_response = await job_match_client.get(
        "/api/job-matches",
        params={"resume_id": 1},
    )

    assert list_response.status_code == 200
    assert len(list_response.json()) == 1
    assert list_response.json()[0]["score"] == 82
    assert list_response.json()[0]["job_source_site"] == "BOSS直聘"
    assert list_response.json()[0]["job_source_url"] == (
        "https://www.zhipin.com/job_detail/test-match-job.html"
    )


async def test_delete_job_match_without_deleting_resume_or_job(
    job_match_client,
    respx_mock,
):
    respx_mock.post(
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
                              "score": 82,
                              "recommendation": "match",
                              "summary": "技能与岗位较为匹配。",
                              "strengths": ["掌握 Python"],
                              "gaps": ["项目经验较少"],
                              "suggestions": ["补充项目成果"]
                            }
                            """
                        }
                    }
                ]
            },
        )
    )

    created = await job_match_client.post(
        "/api/job-matches/analyze",
        json={"resume_id": 1, "job_id": 1},
    )
    assert created.status_code == 200
    match_id = created.json()["id"]

    deleted = await job_match_client.delete(
        f"/api/job-matches/{match_id}"
    )
    assert deleted.status_code == 204

    matches = await job_match_client.get("/api/job-matches")
    assert matches.status_code == 200
    assert matches.json() == []

    resumes = await job_match_client.get("/api/resumes")
    jobs = await job_match_client.get("/api/jobs")
    assert resumes.status_code == 200
    assert jobs.status_code == 200
    assert len(resumes.json()) == 1
    assert len(jobs.json()) == 1

    missing = await job_match_client.delete(
        f"/api/job-matches/{match_id}"
    )
    assert missing.status_code == 404
