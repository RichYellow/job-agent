from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database.models import ModelConfig
from app.database.session import get_db
from app.repositories.model_config import (
    ModelConfigNotFoundError,
    ModelConfigValidationError,
    activate_model_config,
    create_model_config,
    delete_model_config,
    get_default_model_config,
    get_model_config_by_id,
    is_model_api_key_configured,
    is_screenshot_upload_allowed,
    list_model_configs,
    new_model_api_key_env_name,
    update_default_model_config,
    update_model_config as update_model_config_record,
)
from app.schemas.llm import LLMTestRequest, LLMTestResponse
from app.schemas.model_config import (
    ModelConfigCreate,
    ModelConfigResponse,
    ModelConfigUpdate,
)
from app.services.env_config import (
    delete_model_api_key,
    save_model_api_key,
)
from app.services.llm_client import LLMClientError
from app.services.model_client import create_openai_client


router = APIRouter(
    prefix="/api",
    tags=["model-config"],
)


def build_model_config_response(
    model_config: ModelConfig,
) -> ModelConfigResponse:
    """Build a safe response without exposing the API key."""

    api_key_configured = is_model_api_key_configured(model_config)
    model_configured = bool(
        model_config.model_name
        and model_config.model_name != "your-model-name"
    )

    return ModelConfigResponse(
        id=model_config.id,
        name=model_config.name,
        provider=model_config.provider,
        base_url=model_config.base_url,
        model_name=model_config.model_name,
        timeout_seconds=model_config.timeout_seconds,
        is_active=model_config.is_active,
        api_key_configured=api_key_configured,
        model_configured=model_configured,
        configured=api_key_configured and model_configured,
        allow_page_screenshots=is_screenshot_upload_allowed(model_config),
    )


def _resolve_config_name(
    request: ModelConfigUpdate,
    model_config: ModelConfig,
) -> str:
    return (request.name or model_config.name).strip()


def _save_request_api_key(
    model_config: ModelConfig,
    request: ModelConfigUpdate | ModelConfigCreate,
) -> None:
    if request.api_key is None:
        return
    try:
        save_model_api_key(
            model_config.api_key_env_name,
            request.api_key.get_secret_value(),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if model_config.api_key_env_name == "LLM_API_KEY":
        get_settings.cache_clear()


@router.get("/model-config", response_model=ModelConfigResponse)
async def read_model_config(
    session: AsyncSession = Depends(get_db),
) -> ModelConfigResponse:
    """Read the default model configuration."""

    model_config = await get_default_model_config(session)

    if model_config is None:
        raise HTTPException(
            status_code=404,
            detail="默认模型配置不存在，请先初始化模型配置",
        )

    return build_model_config_response(model_config)


@router.get("/model-configs", response_model=list[ModelConfigResponse])
async def list_model_configs_endpoint(
    session: AsyncSession = Depends(get_db),
) -> list[ModelConfigResponse]:
    configs = await list_model_configs(session)
    return [build_model_config_response(config) for config in configs]


@router.post(
    "/model-configs",
    response_model=ModelConfigResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_model_config_endpoint(
    request: ModelConfigCreate,
    session: AsyncSession = Depends(get_db),
) -> ModelConfigResponse:
    try:
        model_config = await create_model_config(
            session,
            name=request.name,
            base_url=request.base_url,
            model_name=request.model_name,
            api_key_env_name=new_model_api_key_env_name(),
            timeout_seconds=request.timeout_seconds,
            allow_page_screenshots=request.allow_page_screenshots,
        )
    except ModelConfigValidationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail="模型接口地址无效或包含不允许的认证信息",
        ) from exc
    _save_request_api_key(model_config, request)
    return build_model_config_response(model_config)


@router.put(
    "/model-configs/{model_config_id}",
    response_model=ModelConfigResponse,
)
async def update_model_config_endpoint(
    model_config_id: int,
    request: ModelConfigUpdate,
    session: AsyncSession = Depends(get_db),
) -> ModelConfigResponse:
    existing = await get_model_config_by_id(session, model_config_id)
    if existing is None:
        raise HTTPException(status_code=404, detail="模型配置不存在")
    try:
        model_config = await update_model_config_record(
            session,
            model_config_id,
            name=_resolve_config_name(request, existing),
            base_url=request.base_url,
            model_name=request.model_name,
            timeout_seconds=request.timeout_seconds,
            allow_page_screenshots=request.allow_page_screenshots,
        )
    except ModelConfigNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ModelConfigValidationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail="模型接口地址无效或包含不允许的认证信息",
        ) from exc
    _save_request_api_key(model_config, request)
    return build_model_config_response(model_config)


@router.post(
    "/model-configs/{model_config_id}/activate",
    response_model=ModelConfigResponse,
)
async def activate_model_config_endpoint(
    model_config_id: int,
    session: AsyncSession = Depends(get_db),
) -> ModelConfigResponse:
    try:
        model_config = await activate_model_config(
            session,
            model_config_id,
        )
    except ModelConfigNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return build_model_config_response(model_config)


@router.delete(
    "/model-configs/{model_config_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
async def delete_model_config_endpoint(
    model_config_id: int,
    session: AsyncSession = Depends(get_db),
) -> Response:
    try:
        env_name = await delete_model_config(session, model_config_id)
    except ModelConfigNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ModelConfigValidationError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if env_name:
        delete_model_api_key(env_name)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/model-configs/{model_config_id}/test",
    response_model=LLMTestResponse,
)
async def test_model_config_endpoint(
    model_config_id: int,
    request: LLMTestRequest,
    session: AsyncSession = Depends(get_db),
) -> LLMTestResponse:
    model_config = await get_model_config_by_id(session, model_config_id)
    if model_config is None:
        raise HTTPException(status_code=404, detail="模型配置不存在")
    client = create_openai_client(get_settings(), model_config)
    try:
        reply = await client.generate(request.message)
    except LLMClientError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        ) from exc
    return LLMTestResponse(
        success=True,
        model=model_config.model_name,
        reply=reply,
    )


@router.put("/model-config", response_model=ModelConfigResponse)
async def update_model_config(
    request: ModelConfigUpdate,
    session: AsyncSession = Depends(get_db),
) -> ModelConfigResponse:
    """Update the default model configuration."""

    try:
        model_config = await update_default_model_config(
            session=session,
            base_url=request.base_url,
            model_name=request.model_name,
            allow_page_screenshots=request.allow_page_screenshots,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=422,
            detail="模型接口地址无效或包含不允许的认证信息",
        ) from exc

    _save_request_api_key(model_config, request)

    return build_model_config_response(model_config)
