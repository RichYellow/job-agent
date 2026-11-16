import json

import httpx
import pytest
import respx

from app.core.config import Settings
from app.services.llm_client import (
    LLMClientError,
    OpenAICompatibleClient,
)


def create_client(
    base_url: str = "https://example.com/v1",
) -> OpenAICompatibleClient:
    """创建只用于测试的模型客户端。"""

    settings = Settings(
        _env_file=None,
        llm_base_url=base_url,
        llm_api_key="test-api-key",
        llm_model="test-model",
        llm_timeout_seconds=5,
        llm_retry_attempts=3,
        llm_retry_base_delay_seconds=0,
        llm_retry_max_delay_seconds=0,
    )

    return OpenAICompatibleClient(settings)


def test_build_endpoint_appends_chat_completions() -> None:
    """基础地址后应自动增加 /chat/completions。"""

    client = create_client("https://example.com/v1")

    assert (
        client._build_endpoint()
        == "https://example.com/v1/chat/completions"
    )


def test_build_endpoint_removes_trailing_slash() -> None:
    """基础地址末尾有斜杠时，不应产生重复斜杠。"""

    client = create_client("https://example.com/v1/")

    assert (
        client._build_endpoint()
        == "https://example.com/v1/chat/completions"
    )


def test_build_endpoint_keeps_complete_endpoint() -> None:
    """已经是完整接口地址时，不应重复追加路径。"""

    client = create_client(
        "https://example.com/v1/chat/completions"
    )

    assert (
        client._build_endpoint()
        == "https://example.com/v1/chat/completions"
    )

@pytest.mark.asyncio
@respx.mock
async def test_generate_returns_model_reply() -> None:
    """客户端应正确解析模型返回的文本。"""

    client = create_client()

    mocked_request = respx.post(
        "https://example.com/v1/chat/completions"
    ).mock(
        return_value=httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "role": "assistant",
                            "content": "JobPilot 模型连接成功。",
                        }
                    }
                ]
            },
        )
    )

    reply = await client.generate("你好")

    assert reply == "JobPilot 模型连接成功。"
    assert mocked_request.called
    assert mocked_request.call_count == 1

    sent_request = mocked_request.calls.last.request
    sent_data = json.loads(sent_request.content)

    assert sent_data["model"] == "test-model"
    assert sent_data["messages"] == [
        {
            "role": "user",
            "content": "你好",
        }
    ]

    assert "temperature" not in sent_data
    assert (
        sent_request.headers["Authorization"]
        == "Bearer test-api-key"
    )


@pytest.mark.asyncio
@respx.mock
async def test_generate_with_images_sends_one_bounded_data_image() -> None:
    client = create_client()
    mocked_request = respx.post(
        "https://example.com/v1/chat/completions"
    ).mock(
        return_value=httpx.Response(
            200,
            json={"choices": [{"message": {"content": "{}"}}]},
        )
    )

    reply = await client.generate_with_images(
        "extract",
        [b"small-image"],
        mime_type="image/jpeg",
    )

    assert reply == "{}"
    sent_data = json.loads(mocked_request.calls.last.request.content)
    content = sent_data["messages"][0]["content"]
    assert content[0] == {"type": "text", "text": "extract"}
    assert content[1]["image_url"]["url"].startswith(
        "data:image/jpeg;base64,"
    )


@pytest.mark.asyncio
@respx.mock
async def test_generate_retries_without_unsupported_response_format() -> None:
    """明确不支持 response_format 时应自动降级重试。"""

    client = create_client()
    route = respx.post(
        "https://example.com/v1/chat/completions"
    )
    route.side_effect = [
        httpx.Response(
            400,
            json={
                "error": {
                    "message": "This response_format type is unavailable now",
                }
            },
        ),
        httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "message": {
                            "content": "{}",
                        }
                    }
                ]
            },
        ),
    ]

    reply = await client.generate(
        "extract",
        response_format={"type": "json_schema", "json_schema": {}},
    )

    assert reply == "{}"
    assert route.call_count == 2
    first_payload = json.loads(route.calls[0].request.content)
    retry_payload = json.loads(route.calls[1].request.content)
    assert "response_format" in first_payload
    assert "response_format" not in retry_payload


@pytest.mark.asyncio
@respx.mock
async def test_generate_does_not_retry_unrelated_bad_request() -> None:
    """普通 400 错误不得被误判为结构化输出兼容问题。"""

    client = create_client()
    route = respx.post(
        "https://example.com/v1/chat/completions"
    ).mock(
        return_value=httpx.Response(
            400,
            json={"error": {"message": "invalid image payload"}},
        )
    )

    with pytest.raises(LLMClientError) as exc_info:
        await client.generate(
            "extract",
            response_format={"type": "json_schema", "json_schema": {}},
        )

    assert exc_info.value.status_code == 400
    assert route.call_count == 1


@pytest.mark.asyncio
@respx.mock
async def test_generate_retries_rate_limit_and_transient_server_errors() -> None:
    """429 和临时 5xx 应进行有限重试。"""

    client = create_client()
    route = respx.post(
        "https://example.com/v1/chat/completions"
    )
    route.side_effect = [
        httpx.Response(429, json={"error": {"message": "rate limited"}}),
        httpx.Response(503, json={"error": {"message": "temporarily unavailable"}}),
        httpx.Response(
            200,
            json={"choices": [{"message": {"content": "恢复成功"}}]},
        ),
    ]

    reply = await client.generate("你好")

    assert reply == "恢复成功"
    assert route.call_count == 3


@pytest.mark.asyncio
@respx.mock
async def test_generate_stops_after_retry_limit() -> None:
    """持续 5xx 应在达到重试上限后返回错误。"""

    client = create_client()
    route = respx.post(
        "https://example.com/v1/chat/completions"
    ).mock(
        return_value=httpx.Response(
            503,
            json={"error": {"message": "unavailable"}},
        )
    )

    with pytest.raises(LLMClientError) as exc_info:
        await client.generate("你好")

    assert exc_info.value.status_code == 503
    assert route.call_count == 3


@pytest.mark.asyncio
@respx.mock
async def test_generate_raises_error_for_invalid_api_key() -> None:
    """模型服务返回401时，应转为清晰的客户端异常。"""

    client = create_client()

    respx.post(
        "https://example.com/v1/chat/completions"
    ).mock(
        return_value=httpx.Response(
            401,
            json={
                "error": {
                    "message": "Invalid API key",
                }
            },
        )
    )

    with pytest.raises(LLMClientError) as exc_info:
        await client.generate("你好")

    assert exc_info.value.status_code == 401
    assert (
        exc_info.value.message
        == "API Key 无效或没有模型访问权限"
    )

@pytest.mark.asyncio
@respx.mock
async def test_generate_raises_error_when_request_times_out() -> None:
    """模型请求超时时，应返回504错误。"""

    client = create_client()
    endpoint = "https://example.com/v1/chat/completions"

    request = httpx.Request(
        method="POST",
        url=endpoint,
    )

    respx.post(endpoint).mock(
        side_effect=httpx.ReadTimeout(
            "Request timed out",
            request=request,
        )
    )

    with pytest.raises(LLMClientError) as exc_info:
        await client.generate("你好")

    assert exc_info.value.status_code == 504
    assert exc_info.value.message == "连接模型服务超时"

@pytest.mark.asyncio
@respx.mock
async def test_generate_raises_error_for_invalid_response() -> None:
    """模型返回异常JSON结构时，应给出明确错误。"""

    client = create_client()

    respx.post(
        "https://example.com/v1/chat/completions"
    ).mock(
        return_value=httpx.Response(
            200,
            json={
                "unexpected": "data",
            },
        )
    )

    with pytest.raises(LLMClientError) as exc_info:
        await client.generate("你好")

    assert exc_info.value.status_code == 502
    assert (
        exc_info.value.message
        == "模型返回的数据格式不符合预期"
    )

@pytest.mark.asyncio
async def test_generate_rejects_placeholder_api_key() -> None:
    """使用示例API Key时，不应发送网络请求。"""

    settings = Settings(
        _env_file=None,
        llm_base_url="https://example.com/v1",
        llm_api_key="your-api-key-here",
        llm_model="test-model",
        llm_timeout_seconds=5,
    )

    client = OpenAICompatibleClient(settings)

    with pytest.raises(LLMClientError) as exc_info:
        await client.generate("你好")

    assert exc_info.value.status_code == 400
    assert exc_info.value.message == "尚未配置有效的 API Key"
