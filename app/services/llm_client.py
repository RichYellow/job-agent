import httpx

from app.core.config import Settings


class LLMClientError(Exception):
    """调用模型服务时产生的可预期错误。"""

    def __init__(self, status_code: int, message: str) -> None:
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
    ) -> None:
        selected_base_url = base_url or settings.llm_base_url
        selected_model = model or settings.llm_model

        self.base_url = selected_base_url.rstrip("/")
        self.api_key = settings.llm_api_key.get_secret_value()
        self.model = selected_model
        self.timeout = settings.llm_timeout_seconds

    def _build_endpoint(self) -> str:
        """生成 Chat Completions 请求地址。"""

        if self.base_url.endswith("/chat/completions"):
            return self.base_url

        return f"{self.base_url}/chat/completions"

    async def generate(self, message: str) -> str:
        """向模型发送消息并返回回复文本。"""

        if not self.api_key or self.api_key == "your-api-key-here":
            raise LLMClientError(400, "尚未配置有效的 API Key")

        if not self.model or self.model == "your-model-name":
            raise LLMClientError(400, "尚未配置有效的模型名称")

        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
        }

        payload = {
            "model": self.model,
            "messages": [
                {
                    "role": "user",
                    "content": message,
                }
            ],
            # "temperature": 0.2, // 可选参数，控制生成文本的随机性，部分模型不支持自定义该参数值，故先注释掉。
        }

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    self._build_endpoint(),
                    headers=headers,
                    json=payload,
                )

        except httpx.TimeoutException as exc:
            raise LLMClientError(504, "连接模型服务超时") from exc

        except httpx.RequestError as exc:
            raise LLMClientError(
                502,
                f"无法连接模型服务：{exc}",
            ) from exc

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
                "请求过于频繁、账户余额不足或已达到调用限额",
            )

        if not response.is_success:
            try:
                error_data = response.json()

                if isinstance(error_data.get("error"), dict):
                    error_message = error_data["error"].get("message")
                else:
                    error_message = error_data.get("message")

            except ValueError:
                error_message = None

            if not error_message:
                error_message = "模型服务未提供详细错误信息"

            raise LLMClientError(
                response.status_code,
                f"模型服务请求失败：{error_message}",
            )
        
        try:
            data = response.json()
            return data["choices"][0]["message"]["content"]

        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LLMClientError(
                502,
                "模型返回的数据格式不符合预期",
            ) from exc