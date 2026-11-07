import pytest

from app.services.job_source import classify_job_source


@pytest.mark.parametrize(
    ("platform", "url", "expected"),
    [
        (
            "boss",
            "https://www.zhipin.com/job_detail/abc123.html",
            "BOSS直聘",
        ),
        (
            "universal",
            "https://jobs.51job.com/beijing-dxq/173749205.html",
            "前程无忧",
        ),
        (
            "universal",
            "https://careers.example.com/jobs/123",
            "其他网站",
        ),
        ("manual-text", None, "手动录入"),
        (None, None, "未知网站"),
    ],
)
def test_classify_job_source(platform, url, expected):
    assert classify_job_source(platform, url) == expected
