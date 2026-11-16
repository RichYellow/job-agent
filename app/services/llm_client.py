import asyncio
import base64
from typing import Any

import httpx

from app.core.config import Settings


class LLMClientError(Exception):
    """调用模型服务时产生的可预期错误。"""

    def __init__(
        self,
        status_code: int,
        message: str,
    ) -> None:
        self.status_code = status_code
        self.message = message
        super().__init__(message)


class OpenAICompatibleClient:
    """调用 OpenAI Chat Completions 兼容接口。"""

    def __init__(
        self,
        settings: Settings,
        *,
        base_url: str | None = None,
        model: str | None = None,
        api_key: str | None = None,
        timeout_seconds: float | None = None,
        retry_attempts: int | None = None,
        retry_base_delay_seconds: float | None = None,
        retry_max_delay_seconds: float | None = None,
    ) -> None:
        selected_base_url = (
            base_url or settings.llm_base_url
        )
        selected_model = (
            model or settings.llm_model
        )

        self.base_url = selected_base_url.rstrip("/")
        self.api_key = (
            api_key
            if api_key is not None
            else settings.llm_api_key.get_secret_value()
        )
        self.model = selected_model
        self.timeout = (
            timeout_seconds
            if timeout_seconds is not None
            else settings.llm_timeout_seconds
        )
        self.retry_attempts = (
            retry_attempts
            if retry_attempts is not None
            else settings.llm_retry_attempts
        )
        self.retry_base_delay = (
            retry_base_delay_seconds
            if retry_base_delay_seconds is not None
            else settings.llm_retry_base_delay_seconds
        )
        self.retry_max_delay = (
            retry_max_delay_seconds
            if retry_max_delay_seconds is not None
            else settings.llm_retry_max_delay_seconds
        )

    def _build_endpoint(self) -> str:
        """生成 Chat Completions 请求地址。"""

        if self.base_url.endswith(
            "/chat/completions"
        ):
            return self.base_url

        return f"{self.base_url}/chat/completions"

    def _validate_configuration(self) -> None:
        """检查模型配置。"""

        if (
            not self.api_key
            or self.api_key == "your-api-key-here"
        ):
            raise LLMClientError(
                400,
                "尚未配置有效的 API Key",
            )

        if (
            not self.model
            or self.model == "your-model-name"
        ):
            raise LLMClientError(
                400,
                "尚未配置有效的模型名称",
            )

    @staticmethod
    def _response_format_unsupported(
        status_code: int,
        message: str,
    ) -> bool:
        """判断接口是否明确拒绝结构化输出参数。"""

        if status_code not in {400, 422}:
            return False
        normalized = message.casefold()
        mentions_format = any(
            token in normalized
            for token in (
                "response_format",
                "response format",
                "json_schema",
                "structured output",
            )
        )
        indicates_unsupported = any(
            token in normalized
            for token in (
                "unavailable",
                "unsupported",
                "not support",
                "not supported",
                "invalid",
            )
        )
        return mentions_format and indicates_unsupported

    def _retry_delay_seconds(
        self,
        attempt: int,
        response: httpx.Response | None = None,
    ) -> float:
        delay = min(
            self.retry_base_delay * (2 ** (attempt - 1)),
            self.retry_max_delay,
        )
        if response is not None:
            retry_after = response.headers.get("Retry-After")
            if retry_after:
                try:
                    delay = max(delay, float(retry_after))
                except ValueError:
                    pass
        return min(delay, self.retry_max_delay)

    async def _request(
        self,
        messages: list[dict],
        *,
        response_format: dict[str, Any] | None = None,
    ) -> str:
        """发送 Chat Completions 请求并提取文本。"""

        self._validate_configuration()

        headers = {
            "Authorization": (
                f"Bearer {self.api_key}"
            ),
            "Content-Type": "application/json",
        }

        payload = {
            "model": self.model,
            "messages": messages,
        }
        if response_format is not None:
            payload["response_format"] = response_format

        response: httpx.Response | None = None
        for attempt in range(1, self.retry_attempts + 1):
            try:
                async with httpx.AsyncClient(
                    timeout=self.timeout
                ) as client:
                    response = await client.post(
                        self._build_endpoint(),
                        headers=headers,
                        json=payload,
                    )

            except httpx.TimeoutException as exc:
                if attempt < self.retry_attempts:
                    await asyncio.sleep(
                        self._retry_delay_seconds(attempt)
                    )
                    continue
                raise LLMClientError(
                    504,
                    "连接模型服务超时",
                ) from exc

            except httpx.RequestError as exc:
                if attempt < self.retry_attempts:
                    await asyncio.sleep(
                        self._retry_delay_seconds(attempt)
                    )
                    continue
                raise LLMClientError(
                    502,
                    f"无法连接模型服务：{exc}",
                ) from exc

            if (
                response.status_code in {429, 500, 502, 503, 504}
                and attempt < self.retry_attempts
            ):
                await asyncio.sleep(
                    self._retry_delay_seconds(attempt, response)
                )
                continue

            break

        if response is None:
            raise LLMClientError(502, "模型服务没有返回响应")

        if response.status_code in {401, 403}:
            raise LLMClientError(
                response.status_code,
                "API Key 无效或没有模型访问权限",
            )

        if response.status_code == 404:
            raise LLMClientError(
                404,
                "接口地址或模型名称不存在",
            )

        if response.status_code == 429:
            raise LLMClientError(
                429,
                "请求过于频繁、账户余额不足"
                "或已达到调用限额",
            )

        if not response.is_success:
            try:
                error_data = response.json()

                if isinstance(
                    error_data.get("error"),
                    dict,
                ):
                    error_message = (
                        error_data["error"].get(
                            "message"
                        )
                    )
                else:
                    error_message = (
                        error_data.get("message")
                    )

            except ValueError:
                error_message = None

            if not error_message:
                error_message = (
                    "模型服务未提供详细错误信息"
                )

            if (
                response_format is not None
                and self._response_format_unsupported(
                    response.status_code,
                    error_message,
                )
            ):
                return await self._request(
                    messages,
                    response_format=None,
                )

            raise LLMClientError(
                response.status_code,
                "模型服务请求失败："
                f"{error_message}",
            )

        try:
            data = response.json()
            content = data["choices"][0][
                "message"
            ]["content"]

        except (
            ValueError,
            KeyError,
            IndexError,
            TypeError,
        ) as exc:
            raise LLMClientError(
                502,
                "模型返回的数据格式不符合预期",
            ) from exc

        if not isinstance(content, str):
            raise LLMClientError(
                502,
                "模型返回的消息内容不是文本",
            )

        return content

    async def generate(
        self,
        message: str,
        *,
        response_format: dict[str, Any] | None = None,
    ) -> str:
        """向文本模型发送消息。"""

        return await self._request(
            [
                {
                    "role": "user",
                    "content": message,
                }
            ],
            response_format=response_format,
        )

    async def generate_with_images(
        self,
        prompt: str,
        images: list[bytes],
        *,
        mime_type: str = "image/png",
        response_format: dict[str, Any] | None = None,
    ) -> str:
        """向支持视觉输入的模型发送文本和图片。"""

        if not images:
            raise LLMClientError(
                400,
                "视觉审核至少需要一张页面图片",
            )

        if len(images) > 2:
            raise LLMClientError(
                400,
                "一次最多审核两张页面图片",
            )

        content: list[dict] = [
            {
                "type": "text",
                "text": prompt,
            }
        ]

        for image_bytes in images:
            encoded_image = base64.b64encode(
                image_bytes
            ).decode("ascii")

            content.append(
                {
                    "type": "image_url",
                    "image_url": {
                        "url": (
                            f"data:{mime_type};base64,"
                            f"{encoded_image}"
                        ),
                        "detail": "high",
                    },
                }
            )

        return await self._request(
            [
                {
                    "role": "user",
                    "content": content,
                }
            ],
            response_format=response_format,
        )
