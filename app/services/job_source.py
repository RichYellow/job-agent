from urllib.parse import urlsplit


_SOURCE_LABELS = {
    "boss": "BOSS直聘",
    "zhipin": "BOSS直聘",
    "51job": "前程无忧",
    "job51": "前程无忧",
    "qiancheng": "前程无忧",
    "liepin": "猎聘",
    "lagou": "拉勾",
    "zhilian": "智联招聘",
    "manual": "手动录入",
    "manual-text": "手动录入",
}


def classify_job_source(
    source_platform: str | None,
    source_url: str | None,
) -> str:
    """Return a stable display label for a job posting source."""

    platform = str(source_platform or "").strip().casefold()
    hostname = ""
    if source_url:
        try:
            hostname = (urlsplit(source_url).hostname or "").casefold()
        except ValueError:
            hostname = ""

    if (
        hostname == "zhipin.com"
        or hostname.endswith(".zhipin.com")
        or "boss" in platform
        or "zhipin" in platform
    ):
        return "BOSS直聘"
    if (
        hostname == "51job.com"
        or hostname.endswith(".51job.com")
        or "51job" in platform
    ):
        return "前程无忧"

    label = _SOURCE_LABELS.get(platform)
    if label:
        return label
    if platform in {"other", "universal"}:
        return "其他网站"
    return "未知网站"
