from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """JobPilot 的全局配置。"""

    app_name: str = "JobPilot"

    llm_base_url: str = "https://api.openai.com/v1"
    llm_api_key: SecretStr = SecretStr("")
    llm_model: str = ""
    llm_timeout_seconds: float = 60.0
    llm_retry_attempts: int = Field(default=3, ge=1, le=10)
    llm_retry_base_delay_seconds: float = Field(default=0.5, ge=0)
    llm_retry_max_delay_seconds: float = Field(default=4.0, ge=0)

    data_directory: Path = Path("data")
    database_url: str | None = None
    service_host: str = "127.0.0.1"
    service_port: int = Field(default=8000, ge=1, le=65535)
    service_base_url: str = "http://127.0.0.1:8000"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def resolved_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        database_path = self.data_directory / "jobpilot.db"
        return (
            "sqlite+aiosqlite:///"
            f"{database_path.resolve().as_posix()}"
        )


@lru_cache
def get_settings() -> Settings:
    """读取并缓存项目配置。"""

    return Settings()
