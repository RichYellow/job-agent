import json
import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config

from app.database import session as session_module


BASE_REVISION = "b8d3f5a1c204"


def upgrade_database(database_path: Path, revision: str) -> None:
    database_url = (
        "sqlite+aiosqlite:///"
        f"{database_path.resolve().as_posix()}"
    )
    original_url = session_module.DATABASE_URL
    session_module.DATABASE_URL = database_url
    try:
        command.upgrade(Config("alembic.ini"), revision)
    finally:
        session_module.DATABASE_URL = original_url


def seed_resume(connection: sqlite3.Connection) -> None:
    connection.execute(
        """
        INSERT INTO resumes (
            id, resume_name, full_name, skills, education,
            work_experience, project_experience, is_default,
            created_at, updated_at
        ) VALUES (1, ?, ?, '[]', '[]', '[]', '[]', 1, ?, ?)
        """,
        (
            "迁移测试简历",
            "测试用户",
            "2026-10-01 08:00:00",
            "2026-10-01 08:00:00",
        ),
    )


def seed_job(
    connection: sqlite3.Connection,
    job_id: int,
) -> None:
    connection.execute(
        """
        INSERT INTO jobs (
            id, title, company, currency, requirements, benefits,
            status, created_at, updated_at
        ) VALUES (?, ?, ?, 'CNY', '[]', '[]', 'collected', ?, ?)
        """,
        (
            job_id,
            f"测试岗位 {job_id}",
            "测试公司",
            "2026-10-01 08:00:00",
            "2026-10-01 08:00:00",
        ),
    )


def test_upgrade_moves_planned_application_to_task(tmp_path):
    database_path = tmp_path / "planned-migration.db"
    upgrade_database(database_path, BASE_REVISION)

    with sqlite3.connect(database_path) as connection:
        seed_resume(connection)
        seed_job(connection, 1)
        connection.execute(
            """
            INSERT INTO job_applications (
                id, resume_id, job_id, status, channel,
                application_url, cover_letter, notes,
                created_at, updated_at
            ) VALUES (1, 1, 1, 'planned', 'ai-assisted', ?, ?, ?, ?, ?)
            """,
            (
                "https://example.com/apply",
                "旧求职信",
                "旧投递计划",
                "2026-10-02 09:00:00",
                "2026-10-02 09:00:00",
            ),
        )
        connection.commit()

    upgrade_database(database_path, "head")

    with sqlite3.connect(database_path) as connection:
        application_count = connection.execute(
            "SELECT COUNT(*) FROM job_applications"
        ).fetchone()[0]
        task = connection.execute(
            """
            SELECT mode, resume_id, job_id, status, target_url,
                   constraints_json, draft_payload_json
            FROM application_tasks
            """
        ).fetchone()
        task_columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(application_tasks)"
            ).fetchall()
        }

    assert application_count == 0
    assert task[:5] == (
        "semi_auto",
        1,
        1,
        "draft",
        "https://example.com/apply",
    )
    assert json.loads(task[5]) == {}
    legacy_plan = json.loads(task[6])
    assert legacy_plan == {
        "channel": "ai-assisted",
        "cover_letter": "旧求职信",
        "notes": "旧投递计划",
    }
    assert "application_id" not in task_columns


def test_upgrade_maps_existing_follow_up_statuses(tmp_path):
    database_path = tmp_path / "status-migration.db"
    upgrade_database(database_path, BASE_REVISION)

    with sqlite3.connect(database_path) as connection:
        seed_resume(connection)
        seed_job(connection, 1)
        seed_job(connection, 2)
        connection.executemany(
            """
            INSERT INTO job_applications (
                id, resume_id, job_id, status, channel,
                applied_at, created_at, updated_at
            ) VALUES (?, 1, ?, ?, NULL, NULL, ?, ?)
            """,
            [
                (
                    1,
                    1,
                    "viewed",
                    "2026-10-03 10:00:00",
                    "2026-10-03 10:00:00",
                ),
                (
                    2,
                    2,
                    "withdrawn",
                    "2026-10-04 11:00:00",
                    "2026-10-04 11:00:00",
                ),
            ],
        )
        connection.commit()

    upgrade_database(database_path, "head")

    with sqlite3.connect(database_path) as connection:
        applications = connection.execute(
            """
            SELECT status, source, channel, applied_at, created_at
            FROM job_applications
            ORDER BY id
            """
        ).fetchall()

    assert applications == [
        (
            "contacting",
            "manual",
            "未记录",
            "2026-10-03 10:00:00",
            "2026-10-03 10:00:00",
        ),
        (
            "closed",
            "manual",
            "未记录",
            "2026-10-04 11:00:00",
            "2026-10-04 11:00:00",
        ),
    ]
