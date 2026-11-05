from app.core.config import Settings
from app.database.models import ModelConfig
from app.repositories.model_config import get_model_api_key
from app.services.llm_client import OpenAICompatibleClient


def create_openai_client(
    settings: Settings,
    model_config: ModelConfig,
) -> OpenAICompatibleClient:
    """Create a client using the selected configuration and its key."""

    return OpenAICompatibleClient(
        settings,
        base_url=model_config.base_url,
        model=model_config.model_name,
        api_key=get_model_api_key(model_config),
        timeout_seconds=model_config.timeout_seconds,
    )
