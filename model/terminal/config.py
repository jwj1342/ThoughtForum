"""读取模型地址、生成设置及密钥环境变量。"""

import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field

from forum.terminal.behavior import Effort, Model
from forum.terminal.result import Failure, Result, Success, capture

from .request import Transport
from .transport import OpenAIService


@dataclass(frozen=True)
class Endpoint:
    """组合模型参数与对应的生成服务。"""

    model: Model
    transport: Transport
    kind: Literal['http', 'demo'] = 'http'
    preflight: bool = False

    def snapshot(self) -> dict[str, object]:
        """只记录非连接参数，不包含地址、密钥或环境变量名。"""
        model = self.model
        return {'backend': self.kind, 'model': model.name, 'render': self.preflight,
                'temperature': model.temperature, 'top_p': model.top_p, 'max_tokens': model.max_tokens,
                'window': model.window, 'enable_thinking': model.enable_thinking,
                'reasoning_effort': model.reasoning_effort}


class Settings(BaseModel):
    """描述一个 TOML 模型服务及有限的可选生成参数。"""

    model_config = ConfigDict(extra='forbid', frozen=True, strict=True, hide_input_in_errors=True)
    base_url: str
    model: str = Field(min_length=1)
    api_key_env: str = Field(pattern=r'^[A-Za-z_][A-Za-z0-9_]*$')
    render: bool = False
    timeout: float = Field(default=600, gt=0, allow_inf_nan=False)
    temperature: float = Field(default=0.7, ge=0, le=2)
    top_p: float = Field(default=0.95, gt=0, le=1)
    max_tokens: int = Field(default=4096, gt=0)
    window: int = Field(default=32768, gt=0)
    enable_thinking: bool | None = None
    reasoning_effort: Effort | None = None


def _valid_url(base: str) -> bool:
    """要求完整 HTTP 地址，并拒绝内嵌凭据、查询参数或片段。"""
    if any(char.isspace() or ord(char) < 32 or ord(char) == 127 for char in base):
        return False
    if any(char in base for char in ('?', '#', '\\', '@')):
        return False
    try:
        url = urlsplit(base)
        return (url.scheme in ('http', 'https') and bool(url.hostname)
                and (url.port is None or url.port > 0))
    except ValueError:
        return False


def _settings(path: Path) -> Result[Settings]:
    """加载并验证设置，错误中不包含文件路径和配置值。"""
    text = capture('model_config', lambda: path.read_text(encoding='utf-8'), OSError, ValueError)
    if isinstance(text, Failure):
        return Failure('model_config', 'Cannot read model configuration')
    parsed = capture('model_config', lambda: Settings.model_validate(tomllib.loads(text.value)),
                     ValueError, RecursionError)
    if isinstance(parsed, Failure):
        return Failure('model_config', 'Invalid model configuration fields or TOML syntax')
    settings = parsed.value
    if not _valid_url(settings.base_url):
        return Failure('model_config', 'Expected an HTTP(S) base_url without credentials, query or fragment')
    if not settings.model.strip() or settings.window <= settings.max_tokens:
        return Failure('model_config', 'Expected a model name and a window larger than max_tokens')
    return parsed


def load(path: Path) -> Result[Endpoint]:
    """读取已命名的密钥环境变量并构建模型服务，不发送请求。"""
    parsed = _settings(path)
    if isinstance(parsed, Failure):
        return parsed
    settings = parsed.value
    key = capture('model_config', lambda: os.environ.get(settings.api_key_env), ValueError, OSError)
    if isinstance(key, Failure) or key.value is None or re.fullmatch(r'[!-~]+', key.value) is None:
        return Failure('model_config', 'Missing or invalid API key in the configured environment variable')
    model = Model(name=settings.model, temperature=settings.temperature, top_p=settings.top_p,
                  max_tokens=settings.max_tokens, window=settings.window, compaction=False,
                  enable_thinking=settings.enable_thinking, reasoning_effort=settings.reasoning_effort)
    service = OpenAIService(settings.base_url, key.value, settings.render, settings.timeout)
    return Success(Endpoint(model, service, preflight=settings.render))
