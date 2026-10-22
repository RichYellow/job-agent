from app.database.base import Base
from app.database.session import engine

# 必须导入模型，SQLAlchemy才能发现对应的数据表。
from app.database.models import Job, ModelConfig, Resume  # noqa: F401
async def init_database() -> None:
    """创建当前尚不存在的数据表。"""

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)


async def close_database() -> None:
    """关闭数据库连接池。"""

    await engine.dispose()