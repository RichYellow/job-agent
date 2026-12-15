from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database.models import ApplicationTask, Job, JobApplication
from app.database.models.automation_task import ACTIVE_TASK_STATUSES
from app.schemas.current_job_analysis import BrowserJobSnapshot
from app.schemas.job import JobCreate, JobUpdate


ACTIVE_APPLICATION_STATUSES = (
    "submitted",
    "contacting",
    "interviewing",
    "offered",
)


class JobDeleteBlockedError(ValueError):
    """Raised when a job cannot be deleted due to active downstream records."""


TRACKING_QUERY_KEYS = {
    "from",
    "source",
    "spm",
    "track",
    "tracking",
    "securityid",
    "_security_check",
}


def normalize_source_url(source_url: str) -> str:
    parsed = urlsplit(source_url)
    hostname = (parsed.hostname or "").casefold()
    site_tracking = (
        {"s", "t", "req"}
        if hostname == "jobs.51job.com"
        else set()
    )
    filtered_query = [
        (key, value)
        for key, value in parse_qsl(parsed.query, keep_blank_values=True)
        if not key.casefold().startswith("utm_")
        and key.casefold() not in TRACKING_QUERY_KEYS
        and key.casefold() not in site_tracking
    ]
    filtered_query.sort(key=lambda item: item[0].casefold())
    scheme = parsed.scheme.casefold()
    port = parsed.port
    if port and not (
        (scheme == "https" and port == 443)
        or (scheme == "http" and port == 80)
    ):
        hostname = f"{hostname}:{port}"
    path = parsed.path or "/"
    return urlunsplit(
        (scheme, hostname, path, urlencode(filtered_query), "")
    )


async def upsert_job_from_snapshot(
    session: AsyncSession,
    snapshot: BrowserJobSnapshot,
    *,
    extraction_mode: str | None = None,
) -> Job:
    normalized_url = normalize_source_url(snapshot.source_url)
    if snapshot.external_id:
        statement = select(Job).where(
            Job.source_platform == snapshot.adapter_key,
            Job.external_id == snapshot.external_id,
        )
    else:
        statement = select(Job).where(
            Job.source_platform == snapshot.adapter_key,
            Job.source_url == normalized_url,
        )
    job = (await session.execute(statement)).scalar_one_or_none()
    if job is None:
        job = Job()
        session.add(job)

    job.title = snapshot.title
    job.company = snapshot.company
    job.location = snapshot.location
    job.salary_min = snapshot.salary_min
    job.salary_max = snapshot.salary_max
    job.description = snapshot.description
    job.requirements = snapshot.requirements
    job.source_platform = snapshot.adapter_key
    job.source_url = normalized_url
    job.external_id = snapshot.external_id
    job.employment_type = snapshot.employment_type
    job.experience_level = snapshot.experience_level
    job.education_level = snapshot.education_level
    job.status = "collected"
    raw_data = {
        "adapter_version": snapshot.adapter_version,
        "salary_text": snapshot.salary_text,
        "field_confidence": snapshot.field_confidence,
        "captured_at": snapshot.captured_at.isoformat(),
    }
    if snapshot.adapter_key == "universal":
        raw_data.update(
            {
                "source_domain": (urlsplit(normalized_url).hostname or "").casefold(),
                "extraction_mode": extraction_mode or "unknown",
                "field_evidence": {
                    name: {
                        "confidence": evidence.confidence,
                        "evidence_type": evidence.evidence_type,
                        "excerpt": (
                            evidence.excerpt[:200]
                            if evidence.excerpt is not None
                            else None
                        ),
                    }
                    for name, evidence in snapshot.field_evidence.items()
                },
            }
        )
    job.raw_data = raw_data
    await session.commit()
    await session.refresh(job)
    return job


async def create_job(
    session: AsyncSession,
    data: JobCreate,
) -> Job:
    job = Job(**data.model_dump())

    session.add(job)
    await session.commit()
    await session.refresh(job)

    return job


async def list_jobs(
    session: AsyncSession,
    status: str | None = None,
) -> list[Job]:
    statement = select(Job)

    if status is not None:
        statement = statement.where(Job.status == status)

    statement = statement.order_by(Job.created_at.desc())

    result = await session.execute(statement)

    return list(result.scalars().all())


async def get_job_by_id(
    session: AsyncSession,
    job_id: int,
) -> Job | None:
    result = await session.execute(
        select(Job).where(Job.id == job_id)
    )

    return result.scalar_one_or_none()


async def get_jobs_by_ids(
    session: AsyncSession,
    job_ids: list[int],
) -> list[Job]:
    if not job_ids:
        return []
    result = await session.execute(
        select(Job).where(Job.id.in_(set(job_ids)))
    )
    return list(result.scalars().all())


async def update_job(
    session: AsyncSession,
    job_id: int,
    data: JobUpdate,
) -> Job | None:
    job = await get_job_by_id(session, job_id)

    if job is None:
        return None

    changes = data.model_dump(exclude_unset=True)

    for field_name, value in changes.items():
        setattr(job, field_name, value)

    await session.commit()
    await session.refresh(job)

    return job


async def delete_job(
    session: AsyncSession,
    job_id: int,
) -> bool:
    job = await get_job_by_id(session, job_id)

    if job is None:
        return False

    active_task_count = await session.scalar(
        select(func.count(ApplicationTask.id)).where(
            ApplicationTask.job_id == job_id,
            ApplicationTask.status.in_(ACTIVE_TASK_STATUSES),
        )
    )
    if active_task_count:
        raise JobDeleteBlockedError(
            "该岗位存在进行中的自动化投递任务，请先取消或完成后再删除"
        )

    active_application_count = await session.scalar(
        select(func.count(JobApplication.id)).where(
            JobApplication.job_id == job_id,
            JobApplication.status.in_(ACTIVE_APPLICATION_STATUSES),
        )
    )
    if active_application_count:
        raise JobDeleteBlockedError(
            "该岗位存在进行中的投递记录，请先处理投递记录或将其设为忽略"
        )

    await session.delete(job)
    await session.commit()

    return True
