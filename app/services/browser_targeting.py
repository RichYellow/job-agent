import re
from urllib.parse import urlparse


from app.database.models import (
    ApplicationTask,
)
from app.repositories.job import (
    normalize_source_url,
)
from app.schemas.automation_task import (
    AutomationConstraints,
)
from app.schemas.universal_job import (
    UniversalExtractionResponse,
)


def _normalized_local_target(url: str | None) -> tuple | None:
    if not url:
        return None
    parsed = urlparse(url)
    if parsed.scheme != "http" or parsed.hostname not in {
        "127.0.0.1",
        "localhost",
    }:
        return None
    return (
        "loopback",
        parsed.port or 80,
        parsed.path.rstrip("/") or "/",
        parsed.query,
    )


def boss_page_identity(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    try:
        port = parsed.port
    except ValueError:
        return None
    if (
        parsed.scheme != "https"
        or parsed.hostname != "www.zhipin.com"
        or parsed.username
        or parsed.password
        or port not in {None, 443}
    ):
        return None
    match = re.fullmatch(r"/job_detail/([A-Za-z0-9_-]+)\.html", parsed.path)
    if match is None:
        return None
    return f"boss:{match.group(1)}"


def _task_target_identity(adapter_key: str | None, url: str | None):
    if adapter_key == "boss":
        return boss_page_identity(url)
    if adapter_key == "mock":
        return _normalized_local_target(url)
    return None


def _task_target_matches(
    adapter_key: str | None,
    expected_url: str | None,
    actual_url: str | None,
) -> bool:
    expected = _task_target_identity(adapter_key, expected_url)
    return expected is not None and expected == _task_target_identity(
        adapter_key,
        actual_url,
    )


def _universal_target(url: str | None) -> str | None:
    if not url:
        return None
    parsed = urlparse(url)
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username
        or parsed.password
    ):
        return None
    try:
        return normalize_source_url(url)
    except ValueError:
        return None


def _collector_key(task: ApplicationTask) -> str | None:
    return task.collector_key or task.adapter_key


def _collector_target_matches(
    collector_key: str | None,
    adapter_key: str | None,
    expected_url: str | None,
    actual_url: str | None,
) -> bool:
    if collector_key == "universal":
        expected = _universal_target(expected_url)
        return expected is not None and expected == _universal_target(actual_url)
    return _task_target_matches(adapter_key, expected_url, actual_url)


def _hard_constraint_confirmation_fields(
    constraints: AutomationConstraints,
    response: UniversalExtractionResponse,
) -> set[str]:
    extraction = response.extraction
    checks = {
        "location": bool(constraints.locations),
        "salary_min": constraints.salary_min is not None,
        "salary_max": constraints.salary_max is not None,
        "experience_level": bool(constraints.experience_levels),
        "education_level": bool(constraints.education_levels),
        "employment_type": bool(constraints.employment_types),
    }
    return {
        field_name
        for field_name, enabled in checks.items()
        if enabled
        and (
            getattr(extraction, field_name) is None
            or extraction.field_evidence.get(field_name) is None
            or extraction.field_evidence[field_name].confidence in {
                "missing",
                "inferred",
            }
        )
    }


def _page_identity_matches_url(
    adapter_key: str | None,
    page_identity: object,
    url: str | None,
) -> bool:
    base_identity = _task_target_identity(adapter_key, url)
    if base_identity is None or not isinstance(page_identity, str):
        return False
    if page_identity == base_identity:
        return True
    return (
        adapter_key == "boss"
        and page_identity.startswith(f"{base_identity}|")
    )
