"""构造模型请求，并为可选的上下文预检保留原字节。"""

import hashlib
import json
from dataclasses import dataclass
from typing import Protocol

from forum.terminal.behavior import Model
from forum.terminal.result import Failure, Result, Success, capture

# 消息和工具使用 OpenAI 兼容的 JSON 对象。
type Object = dict[str, object]


@dataclass(frozen=True)
class Request:
    """保存请求字节、摘要和输入输出上限。"""

    body: bytes
    digest: str
    limit: int
    reserve: int


class Transport(Protocol):
    """提供模型生成和可选的模板长度预检。"""

    async def render(self, body: bytes) -> Result[int | None]:
        """返回模板渲染后的输入长度；未启用预检时返回空值。"""
        ...

    async def generate(self, body: bytes) -> Result[bytes]:
        """使用原请求字节取得模型回复。"""
        ...


def request(model: Model, history: tuple[Object, ...], tools: tuple[Object, ...]) -> Result[Request]:
    """完整保留会话消息和工具描述，不在本地截断。"""
    if model.compaction or not 0 < model.max_tokens < model.window:
        return Failure('model', 'Expected full history and a positive input and output budget')
    params: Object = {'model': model.name, 'messages': history, 'tools': tools, 'temperature': model.temperature,
                      'top_p': model.top_p, 'max_tokens': model.max_tokens}
    if model.enable_thinking is not None:
        params['chat_template_kwargs'] = {'enable_thinking': model.enable_thinking}
    if model.reasoning_effort is not None:
        params['reasoning_effort'] = model.reasoning_effort
    encoded = capture('request', lambda: json.dumps(params, ensure_ascii=True, allow_nan=False).encode(),
                      ValueError, TypeError, RecursionError)
    if isinstance(encoded, Failure):
        return Failure('request', 'Request is not valid JSON')
    body = encoded.value
    return Success(Request(body, hashlib.sha256(body).hexdigest(), model.window - model.max_tokens, model.max_tokens))
