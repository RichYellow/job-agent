from collections.abc import AsyncGenerator
from pathlib import Path

from sqlalchemy.ext.asyncio import (
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.core.config import get_settings


settings = get_settings()
DATABASE_DIRECTORY: Path = settings.data_directory
DATABASE_DIRECTORY.mkdir(
    parents=True,
    exist_ok=True,
)

DATABASE_URL = settings.resolved_database_url

engine = create_async_engine(
    DATABASE_URL,
    echo=False,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """为一次请求提供独立的数据库会话。"""

    async with AsyncSessionLocal() as session:
        yield session
