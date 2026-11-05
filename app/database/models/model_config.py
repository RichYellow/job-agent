from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


def utc_now() -> datetime:
    """返回带时区的UTC时间。"""

    return datetime.now(timezone.utc)


class ModelConfig(Base):
    """大模型服务配置。"""

    __tablename__ = "model_configs"

    id: Mapped[int] = mapped_column(
        primary_key=True,
        autoincrement=True,
    )# id	每条配置的唯一编号

    name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="默认模型",
    )# name	用户为配置起的名称

    provider: Mapped[str] = mapped_column(
        String(50),
        nullable=False,
        default="openai-compatible",
    )# provider	模型接口类型

    base_url: Mapped[str] = mapped_column(
        String(500),
        nullable=False,
    )# base_url	API基础地址

    model_name: Mapped[str] = mapped_column(
        String(200),
        nullable=False,
    )# model_name	模型名称

    api_key_env_name: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="LLM_API_KEY",
    )# api_key_env_name	API Key所在的环境变量名

    timeout_seconds: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=60.0,
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
    )# is_active	当前是否启用

    screenshot_consent_origin: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    screenshot_consent_version: Mapped[int | None] = mapped_column(
        Integer,
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )# created_at	创建时间

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        onupdate=utc_now,
    )# updated_at	最后修改时间
