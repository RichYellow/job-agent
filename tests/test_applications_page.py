from httpx import ASGITransport, AsyncClient

from app.main import app


async def test_applications_page_is_confirmed_only_ledger():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/ui/applications")

    assert response.status_code == 200
    assert "补录已完成的投递" in response.text
    for label in (
        "已投递",
        "沟通中",
        "面试中",
        "已录用",
        "已拒绝",
        "已结束",
    ):
        assert label in response.text
    assert "计划投递" not in response.text
    assert "创建自动化任务" not in response.text
    assert "启动任务" not in response.text


async def test_manual_backfill_form_requires_submission_facts():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/ui/applications")

    assert 'id="application-channel"' in response.text
    assert 'id="application-applied-at"' in response.text
    assert "实际投递时间" in response.text
    assert "投递渠道" in response.text
