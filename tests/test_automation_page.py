from httpx import ASGITransport, AsyncClient

from app.main import app


async def test_automation_center_exposes_modes_and_controls():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/ui/automation")

    assert response.status_code == 200
    for label in (
        "半自动投递",
        "全自动投递",
        "浏览器连接",
        "岗位约束",
        "单次最大投递数量",
        "常用回答",
        "任务状态",
        "实验性功能",
    ):
        assert label in response.text
    for marker in (
        'id="browser-connection-status"',
        'id="browser-authorized-tab"',
        'id="browser-pairing-code"',
        'id="browser-copy-pairing"',
        'id="browser-create-pairing"',
        'data-task-action="start"',
        'id="automation-constraints"',
        'id="constraint-experience"',
        'id="constraint-education"',
        'id="constraint-match-threshold"',
        'id="constraint-save"',
        'id="automation-task-pagination"',
    ):
        assert marker in response.text
    assert response.text.index('id="automation-constraints"') < response.text.index(
        'id="full-auto-fields"'
    )
    assert "保存岗位约束" in response.text
    assert "真实浏览器控制将在下一阶段接入" not in response.text


async def test_sidebar_has_one_automation_entry_and_no_profile_entry():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/ui")

    assert response.status_code == 200
    assert 'href="/ui/automation"' in response.text
    assert response.text.count("自动投递") == 1
    assert 'href="/ui/answer-profile"' not in response.text
    assert "投递资料" not in response.text


async def test_automation_page_uses_three_tasks_per_page():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get(
            "/static/js/automation.js",
            params={"v": "20261108-task-page3"},
        )

    assert response.status_code == 200
    assert "taskPageSize: 3" in response.text


async def test_legacy_answer_profile_page_redirects_to_common_answers():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        follow_redirects=False,
    ) as client:
        response = await client.get("/ui/answer-profile")

    assert response.status_code in {302, 307, 308}
    assert response.headers["location"] == (
        "/ui/automation#common-answers"
    )
