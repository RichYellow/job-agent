import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database.session import get_db
from app.main import app


@pytest.fixture
async def preference_client(tmp_path):
    database_path = tmp_path / "automation_preference.db"
    engine = create_async_engine(
        f"sqlite+aiosqlite:///{database_path.resolve().as_posix()}"
    )
    session_factory = async_sessionmaker(bind=engine, expire_on_commit=False)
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


async def test_missing_preference_returns_complete_defaults(preference_client):
    response = await preference_client.get("/api/automation-preference")

    assert response.status_code == 200
    assert response.json() == {
        "constraints": {
            "include_keywords": [],
            "exclude_keywords": [],
            "locations": [],
            "remote_preference": None,
            "salary_min": None,
            "salary_max": None,
            "experience_levels": [],
            "education_levels": [],
            "employment_types": [],
            "company_blacklist": [],
            "posted_within_days": None,
            "match_threshold": 70,
        },
        "updated_at": None,
    }


async def test_put_preference_persists_job_constraints(preference_client):
    constraints = {
        "include_keywords": ["Python", "AI Agent"],
        "exclude_keywords": ["销售"],
        "locations": ["杭州", "重庆"],
        "remote_preference": "hybrid",
        "salary_min": 15,
        "salary_max": 30,
        "experience_levels": ["1-3年", "3-5年"],
        "education_levels": ["本科", "硕士"],
        "employment_types": ["全职"],
        "company_blacklist": ["示例外包"],
        "posted_within_days": 14,
        "match_threshold": 75,
    }

    saved = await preference_client.put(
        "/api/automation-preference",
        json={"constraints": constraints},
    )
    loaded = await preference_client.get("/api/automation-preference")

    assert saved.status_code == 200
    assert saved.json()["constraints"] == constraints
    assert saved.json()["updated_at"] is not None
    assert loaded.json() == saved.json()


@pytest.mark.parametrize(
    "payload",
    [
        {"constraints": {"unknown": "value"}},
        {"constraints": {"match_threshold": -1}},
        {"constraints": {"match_threshold": 101}},
        {"constraints": {}, "allow_override": True},
    ],
)
async def test_put_preference_rejects_unknown_or_unsafe_fields(
    preference_client,
    payload,
):
    response = await preference_client.put(
        "/api/automation-preference",
        json=payload,
    )

    assert response.status_code == 422
