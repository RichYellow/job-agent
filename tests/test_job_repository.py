from datetime import datetime, timezone

import pytest
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.repositories.job import normalize_source_url, upsert_job_from_snapshot
from app.schemas.current_job_analysis import BrowserJobSnapshot


def snapshot(**overrides) -> BrowserJobSnapshot:
    data = {
        "adapter_key": "boss",
        "adapter_version": "1.0.0",
        "source_url": "https://www.zhipin.com/job_detail/abc123.html",
        "external_id": "abc123",
        "captured_at": datetime(2026, 11, 1, 8, 30, tzinfo=timezone.utc),
        "title": "AI Agent 开发工程师",
        "company": "示例科技",
        "location": "杭州",
        "salary_text": "20-30K",
        "salary_min": 20,
        "salary_max": 30,
        "experience_level": "3-5年",
        "education_level": "本科",
        "employment_type": "全职",
        "description": "负责智能体产品研发。",
        "requirements": ["Python", "LLM 应用经验"],
        "field_confidence": {
            "title": "explicit",
            "salary": "explicit",
        },
    }
    data.update(overrides)
    return BrowserJobSnapshot.model_validate(data)


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": " \u0000 "},
        {"company": "\n\t"},
        {"company": "\u200b"},
        {"adapter_key": "BOSS!"},
        {"title": "岗" * 201},
        {"source_url": "javascript:alert(1)"},
        {"source_url": "https://user:secret@example.com/job"},
        {"cookie": "sensitive"},
    ],
)
def test_snapshot_rejects_invalid_or_sensitive_fields(overrides):
    with pytest.raises(ValidationError):
        snapshot(**overrides)


def test_browser_job_snapshot_cleans_control_characters():
    result = snapshot(
        title="AI\u0000 Agent\n工程师",
        requirements=["Python\u0007", "  LLM  "],
    )

    assert result.title == "AI Agent 工程师"
    assert result.requirements == ["Python", "LLM"]


def test_source_url_normalization_ignores_query_parameter_order():
    first = normalize_source_url(
        "https://www.zhipin.com/job_detail/abc123.html"
        "?securityId=first&ka=personal_added_job&_security_check=1"
    )
    second = normalize_source_url(
        "https://www.zhipin.com/job_detail/abc123.html"
        "?ka=personal_added_job&securityId=second&_security_check=2"
    )

    assert first == second
    assert first.endswith("?ka=personal_added_job")
    assert "securityId" not in first
    assert "_security_check" not in first


def test_51job_source_url_normalization_ignores_dynamic_tracking():
    first = normalize_source_url(
        "https://jobs.51job.com/beijing-dxq/173749205.html"
        "?s=pchome_jobgroup_joblist&t=0_0&req=first"
    )
    second = normalize_source_url(
        "https://jobs.51job.com/beijing-dxq/173749205.html"
        "?req=second&t=1_2&s=another-entry"
    )

    assert first == second
    assert first == "https://jobs.51job.com/beijing-dxq/173749205.html"


@pytest.fixture
async def job_session(tmp_path):
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{(tmp_path / 'jobs.db').resolve().as_posix()}"
    )
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)
    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
    try:
        async with session_factory() as session:
            yield session
    finally:
        await engine.dispose()


async def test_upsert_uses_adapter_and_external_id(job_session):
    created = await upsert_job_from_snapshot(job_session, snapshot())
    updated = await upsert_job_from_snapshot(
        job_session,
        snapshot(title="高级 AI Agent 工程师", source_url="https://example.invalid/new"),
    )

    assert updated.id == created.id
    assert updated.title == "高级 AI Agent 工程师"
    assert updated.source_platform == "boss"
    assert updated.status == "collected"


async def test_upsert_normalizes_url_without_external_id(job_session):
    first = await upsert_job_from_snapshot(
        job_session,
        snapshot(
            external_id=None,
            source_url=(
                "https://www.zhipin.com/job_detail/abc123.html"
                "?utm_source=notice&ka=search_list_1#company"
            ),
        ),
    )
    second = await upsert_job_from_snapshot(
        job_session,
        snapshot(
            external_id=None,
            source_url=(
                "https://www.zhipin.com/job_detail/abc123.html?ka=search_list_1"
                "&utm_medium=email#top"
            ),
            location="重庆",
        ),
    )

    assert second.id == first.id
    assert second.location == "重庆"
    assert second.source_url == (
        "https://www.zhipin.com/job_detail/abc123.html?ka=search_list_1"
    )


async def test_upsert_keeps_only_allowlisted_raw_metadata(job_session):
    job = await upsert_job_from_snapshot(job_session, snapshot())

    assert set(job.raw_data) == {
        "adapter_version",
        "salary_text",
        "field_confidence",
        "captured_at",
    }
    serialized = str(job.raw_data).casefold()
    assert "cookie" not in serialized
    assert "token" not in serialized
    assert "html" not in serialized


async def test_universal_upsert_keeps_bounded_provenance_and_source_domain(job_session):
    job = await upsert_job_from_snapshot(
        job_session,
        snapshot(
            adapter_key="universal",
            external_id=None,
            source_url="https://Careers.Example.com/jobs/123?utm_source=ad",
            field_confidence={"title": "explicit"},
            field_evidence={
                "title": {
                    "confidence": "explicit",
                    "evidence_type": "vision",
                    "excerpt": "AI Agent 开发工程师",
                }
            },
        ),
        extraction_mode="vision",
    )

    assert job.source_platform == "universal"
    assert job.source_url == "https://careers.example.com/jobs/123"
    assert job.raw_data["source_domain"] == "careers.example.com"
    assert job.raw_data["extraction_mode"] == "vision"
    assert job.raw_data["field_evidence"]["title"] == {
        "confidence": "explicit",
        "evidence_type": "vision",
        "excerpt": "AI Agent 开发工程师",
    }
