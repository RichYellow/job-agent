from io import BytesIO

from httpx import ASGITransport, AsyncClient

from app.main import app


async def test_mock_application_page_and_submit():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        page = await client.get("/ui/mock-application")
        assert page.status_code == 200
        assert "人工验证占位" in page.text
        assert 'data-submission-status="confirmed"' in page.text
        assert 'data-submission-summary' in page.text

        response = await client.post(
            "/api/mock-application/submit",
            data={
                "full_name": "测试用户",
                "email": "user@example.com",
                "phone": "13800000000",
                "location": "重庆",
                "work_authorization": "authorized",
                "sponsorship": "no",
                "motivation": "我具备相关开发经验和岗位所需能力。",
                "human_confirmation": "true",
            },
            files={
                "resume": (
                    "resume.pdf",
                    BytesIO(b"mock-pdf"),
                    "application/pdf",
                )
            },
        )
        assert response.status_code == 200
        assert response.json()["submitted"] is True


async def test_mock_application_requires_human_confirmation():
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        response = await client.post(
            "/api/mock-application/submit",
            data={
                "full_name": "测试用户",
                "email": "user@example.com",
                "phone": "13800000000",
                "location": "重庆",
                "work_authorization": "authorized",
                "sponsorship": "no",
                "motivation": "我具备相关开发经验和岗位所需能力。",
                "human_confirmation": "false",
            },
            files={"resume": ("resume.pdf", b"mock-pdf")},
        )
        assert response.status_code == 400
