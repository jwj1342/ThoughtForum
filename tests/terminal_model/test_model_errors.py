"""验证模型服务故障与上下文超限的区分。"""

import asyncio
from collections.abc import Callable

import httpx
import pytest

from forum.terminal.result import Failure
from model.terminal.request import Request
from model.terminal.response import Exchange, exchange
from model.terminal.transport import OpenAIService

_FAKE_KEY = 'not-a-real-test-key'
_WIRE = Request(b'{}', 'test-digest', 3, 2)


def _run(handler: Callable[[httpx.Request], httpx.Response], preflight: bool = False) -> Exchange:
    """以纯内存 HTTP 传输执行给定响应。"""
    service = OpenAIService('https://example.invalid/v1', _FAKE_KEY, preflight,
                            transport=httpx.MockTransport(handler))
    return asyncio.run(exchange(service, _WIRE))


@pytest.mark.parametrize(('status', 'code', 'operation'), [
    (400, 'context_length_exceeded', 'context_limit'),
    (401, 'authentication_error', 'provider_error'),
    (429, 'rate_limit', 'provider_error'),
    (500, 'unexpected', 'provider_error'),
    (307, 'redirect', 'provider_error'),
])
def test_http_failure(status: int, code: str, operation: str) -> None:
    """不跟随跳转，也不保留服务反射出的密钥。"""
    def respond(req: httpx.Request) -> httpx.Response:
        """只接受原地址并返回带有合成敏感信息的错误。"""
        assert req.url.host == 'example.invalid'
        return httpx.Response(status, json={'error': {'message': _FAKE_KEY, 'code': code}},
                              headers={'Location': 'https://other.invalid/v1'})

    result = _run(respond)
    assert result.tokens is None
    assert isinstance(result.reply, Failure)
    assert result.reply.operation == operation
    assert _FAKE_KEY not in repr(result)


def test_network_failure() -> None:
    """连接失败时不暴露异常消息里的密钥。"""
    def disconnect(req: httpx.Request) -> httpx.Response:
        """模拟携带敏感文本的连接异常。"""
        raise httpx.ConnectError(_FAKE_KEY, request=req)

    result = _run(disconnect)
    assert result.reply == Failure('provider_error', 'Model request failed')


@pytest.mark.parametrize(('render_json', 'operation'), [
    ({'token_ids': [0, 1, 2, 3]}, 'context_limit'),
    ({'token_ids': []}, 'provider_error'),
    ({'token_ids': [-1]}, 'provider_error'),
    ({'token_ids': _FAKE_KEY}, 'provider_error'),
])
def test_failed_render_does_not_generate(render_json: object, operation: str) -> None:
    """渲染失败或已超过窗口时不调用生成接口。"""
    def respond(req: httpx.Request) -> httpx.Response:
        """限定只能请求渲染接口。"""
        assert req.url.path.endswith('/render')
        return httpx.Response(200, json=render_json)

    result = _run(respond, preflight=True)
    assert isinstance(result.reply, Failure)
    assert result.reply.operation == operation
    assert result.tokens == (4 if operation == 'context_limit' else None)
    assert _FAKE_KEY not in repr(result)


@pytest.mark.parametrize(('preflight', 'prompt', 'completion', 'operation'), [
    (False, 4, 1, 'context_limit'),
    (False, 3, 3, 'provider_error'),
    (True, 2, 1, 'provider_error'),
])
def test_usage(preflight: bool, prompt: int, completion: int, operation: str) -> None:
    """检查生成后的词元数与预检和预算相符。"""
    def respond(req: httpx.Request) -> httpx.Response:
        """返回可单独调整输入和输出长度的服务回复。"""
        if req.url.path.endswith('/render'):
            return httpx.Response(200, json={'token_ids': [0, 1, 2]})
        return httpx.Response(200, json={'usage': {'prompt_tokens': prompt, 'completion_tokens': completion},
                                         'choices': [{'message': {'content': 'Sample'}, 'finish_reason': 'stop'}]})

    result = _run(respond, preflight=preflight)
    assert result.tokens == (3 if preflight else prompt)
    assert isinstance(result.reply, Failure)
    assert result.reply.operation == operation


@pytest.mark.parametrize('body', [_FAKE_KEY.encode(), b'{"choices":[]}'])
def test_invalid_generation(body: bytes) -> None:
    """200 状态的无效正文也不会被写入错误。"""
    result = _run(lambda _: httpx.Response(200, content=body))
    assert result.reply == Failure('provider_error', 'Invalid completion response')
