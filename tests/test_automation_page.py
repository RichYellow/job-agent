from httpx import ASGITransport, AsyncClient

from app.main import app


async def test_matches_page_unifies_library_matching_and_browser_assistant():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/ui/matches")

    assert response.status_code == 200
    html = response.text
    for label in (
        "岗位约束",
        "库内匹配与定制",
        "浏览器插件助手",
        "浏览器连接",
        "浏览器分析记录",
        "历史分析",
    ):
        assert label in html
    for marker in (
        'id="automation-constraints"',
        'id="automation-constraints-disclosure"',
        'id="constraint-summary-badge"',
        'id="constraint-experience"',
        'id="constraint-education"',
        'id="constraint-match-threshold"',
        'id="constraint-save"',
        'id="match-tab-library"',
        'id="match-tab-assistant"',
        'id="browser-connection-status"',
        'id="browser-authorized-tab"',
        'id="browser-pairing-code"',
        'id="browser-copy-pairing"',
        'id="browser-create-pairing"',
        'id="automation-task-pagination"',
    ):
        assert marker in html
    assert "保存岗位约束" in html
    assert "全自动投递" not in html
    assert 'id="full-auto-fields"' not in html
    assert 'id="automation-form"' not in html
    assert 'id="common-answers"' not in html
    assert 'id="constraint-remote"' not in html
    assert 'id="constraint-days"' not in html


async def test_sidebar_merges_automation_into_matches_and_removes_legacy_entries():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get("/ui")

    assert response.status_code == 200
    assert 'href="/ui/matches"' in response.text
    assert 'href="/ui/automation"' not in response.text
    assert "自动投递" not in response.text
    assert 'href="/ui/answer-profile"' not in response.text
    assert "投递资料" not in response.text


async def test_browser_assistant_script_uses_three_tasks_per_page():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.get(
            "/static/js/automation.js",
            params={"v": "20261215-unified-matching"},
        )

    assert response.status_code == 200
    assert "taskPageSize: 3" in response.text
    assert "automationNodes.constraints.hidden =" not in response.text
    assert "openConstraintsIfTargeted" in response.text


async def test_legacy_automation_and_answer_profile_routes_redirect_to_matches():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        follow_redirects=False,
    ) as client:
        automation_response = await client.get("/ui/automation")
        profile_response = await client.get("/ui/answer-profile")

    assert automation_response.status_code in {302, 307, 308}
    assert automation_response.headers["location"] == "/ui/matches?tab=assistant"
    assert profile_response.status_code in {302, 307, 308}
    assert profile_response.headers["location"] == "/ui/matches#common-answers"


async def test_job_constraints_panel_exposes_standalone_guidance():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        page_response = await client.get("/ui/matches")

    assert page_response.status_code == 200
    html = page_response.text
    assert html.index('id="automation-constraints"') < html.index(
        'id="match-tab-library"'
    )
    for hint in (
        "留空表示不限制",
        "跳过大模型匹配打分",
        "缺失或为模型推断",
        "库内手动选岗匹配直接打分不受此约束拦截",
    ):
        assert hint in html
    assert "当前仅保存配置，暂未参与硬性过滤" not in html


async def test_match_history_exposes_latest_and_score_sort_controls():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        page_response = await client.get("/ui/matches")
        js_response = await client.get("/static/js/matches.js")

    assert page_response.status_code == 200
    assert js_response.status_code == 200
    assert 'data-match-sort="latest"' in page_response.text
    assert 'data-match-sort="score"' in page_response.text
    assert "按最新时间" in page_response.text
    assert "按匹配分" in page_response.text
    assert 'sort: "latest"' in js_response.text
    assert "refreshMatchHistoryWithCatalog" in js_response.text

