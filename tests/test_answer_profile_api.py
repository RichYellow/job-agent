import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.database.base import Base
from app.database.session import get_db
from app.main import app


@pytest.fixture
async def answer_profile_client(tmp_path):
    database_url = (
        "sqlite+aiosqlite:///"
        f"{(tmp_path / 'answers.db').resolve().as_posix()}"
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


async def test_save_update_list_and_delete_answer(
    answer_profile_client,
):
    created = await answer_profile_client.put(
        "/api/answer-profile/email",
        json={
            "value": "user@example.com",
            "auto_fill_allowed": True,
        },
    )
    assert created.status_code == 200
    answer_id = created.json()["id"]
    assert created.json()["sensitivity"] == "standard"

    updated = await answer_profile_client.put(
        "/api/answer-profile/email",
        json={
            "value": "new@example.com",
            "auto_fill_allowed": True,
        },
    )
    assert updated.status_code == 200
    assert updated.json()["id"] == answer_id

    listed = await answer_profile_client.get(
        "/api/answer-profile"
    )
    assert listed.status_code == 200
    assert listed.json()[0]["value_json"] == "new@example.com"

    deleted = await answer_profile_client.delete(
        "/api/answer-profile/email"
    )
    assert deleted.status_code == 204


async def test_answer_profile_enforces_safety_policy(
    answer_profile_client,
):
    sensitive = await answer_profile_client.put(
        "/api/answer-profile/work_authorization",
        json={"value": True, "auto_fill_allowed": True},
    )
    assert sensitive.status_code == 400

    unsupported = await answer_profile_client.put(
        "/api/answer-profile/unknown_field",
        json={"value": "test"},
    )
    assert unsupported.status_code == 400


async def test_automation_center_shows_answer_profile(
    answer_profile_client,
):
    response = await answer_profile_client.get("/ui/automation")
    assert response.status_code == 200
    assert "常用回答" in response.text
    assert 'id="answer-profile-list"' in response.text
    assert "js/settings.js" in response.text
