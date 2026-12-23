"""访问 OpenAI 兼容的生成接口和 vLLM 的渲染接口。"""

from dataclasses import dataclass, field

import httpx
from pydantic import BaseModel, Field

from forum.terminal.result import Failure, Result, Success, capture


class Rendered(BaseModel):
    """保存渲染服务生成的词元编号。"""

    token_ids: tuple[int, ...] = Field(min_length=1)


class ErrorCode(BaseModel):
    """读取服务的结构化错误编号而不保留错误正文。"""

    code: str | int | None = None


class ErrorResponse(BaseModel):
    """读取 OpenAI 风格的错误外层结构。"""

    error: ErrorCode


def status_failure(reply: httpx.Response) -> Failure:
    """输出固定错误或状态码，省略可能含有密钥的内容。"""
    if reply.status_code in (400, 422):
        parsed = capture('provider_error', lambda: ErrorResponse.model_validate_json(reply.content), ValueError)
        if isinstance(parsed, Success) and parsed.value.error.code in ('context_length_exceeded', 'context_limit'):
            return Failure('context_limit', 'Provider rejected the context length')
    return Failure('provider_error', f'HTTP {reply.status_code}')


@dataclass(frozen=True)
class OpenAIService:
    """持有一个明确地址，不跟随重定向或读取代理环境变量。"""

    base_url: str = field(repr=False)
    api_key: str | None = field(repr=False)
    preflight: bool = False
    timeout: float = 600
    transport: httpx.AsyncBaseTransport | None = field(default=None, repr=False)

    async def send(self, data: bytes, suffix: str) -> Result[bytes]:
        """发送 JSON 并把网络异常转换为不含请求内容的错误。"""
        if suffix not in ('', '/render'):
            return Failure('provider_error', 'Invalid endpoint')
        url = f'{self.base_url.rstrip("/")}/chat/completions{suffix}'
        headers = {'Content-Type': 'application/json'}
        if self.api_key is not None:
            headers['Authorization'] = f'Bearer {self.api_key}'
        try:
            async with httpx.AsyncClient(trust_env=False, transport=self.transport, timeout=self.timeout,
                                         follow_redirects=False) as client:
                reply = await client.post(url, content=data, headers=headers)
                return Success(reply.content) if reply.is_success else status_failure(reply)
        except (httpx.HTTPError, httpx.InvalidURL, ValueError, OSError):
            return Failure('provider_error', 'Model request failed')

    async def render(self, body: bytes) -> Result[int | None]:
        """按需返回实际模板长度，普通服务不发送此请求。"""
        if not self.preflight:
            return Success(None)
        return await self.count(body)

    async def count(self, body: bytes) -> Result[int]:
        """解析实际渲染的词元序列，不保留原始响应。"""
        reply = await self.send(body, '/render')
        if isinstance(reply, Failure):
            return reply
        data = capture('provider_error', lambda: Rendered.model_validate_json(reply.value, strict=True), ValueError)
        if isinstance(data, Failure) or min(data.value.token_ids) < 0:
            return Failure('provider_error', 'Invalid render response')
        return Success(len(data.value.token_ids))

    async def generate(self, body: bytes) -> Result[bytes]:
        """发送未经截断的原请求。"""
        return await self.send(body, '')
