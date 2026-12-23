"""验证普通服务和渲染服务使用相同的请求格式。"""

import asyncio
import hashlib
import json
from dataclasses import replace
from pathlib import Path

import httpx
import pytest

from forum.terminal.result import Success
from model.terminal import load
from model.terminal.request import Object, request
from model.terminal.response import exchange
from model.terminal.transport import OpenAIService


@pytest.mark.parametrize('preflight', [False, True])
def test_openai_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, preflight: bool) -> None:
    """用内存 HTTP 服务验证请求字节、授权、工具调用和词元计数。"""
    config = tmp_path / 'settings.toml'
    text = ('base_url = "https://example.invalid/prefix/v1/"\nmodel = "test-model"\n'
            'api_key_env = "TERMINAL_TEST_KEY"\nwindow = 32\nmax_tokens = 8\n')
    config.write_text(text + ('render = true\nenable_thinking = false\nreasoning_effort = "low"\n'
                              if preflight else ''), encoding='utf-8')
    monkeypatch.setenv('TERMINAL_TEST_KEY', 'synthetic-key')
    loaded = load(config)
    assert isinstance(loaded, Success)
    endpoint = loaded.value
    assert isinstance(endpoint.transport, OpenAIService)
    assert 'synthetic-key' not in repr(endpoint)
    snapshot = endpoint.snapshot()
    assert snapshot['model'] == 'test-model'
    assert snapshot['render'] is preflight
    assert 'example.invalid' not in repr(snapshot)
    assert 'TERMINAL_TEST_KEY' not in repr(snapshot)
    assert 'synthetic-key' not in repr(snapshot)
    msg: Object = {'role': 'user', 'content': '样例'}
    tool: Object = {'type': 'function', 'function': {'name': 'work', 'parameters': {'type': 'object'}}}
    built = request(endpoint.model, (msg,), (tool,))
    assert isinstance(built, Success)
    wire = built.value
    assert (wire.limit, wire.reserve) == (24, 8)
    assert wire.digest == hashlib.sha256(wire.body).hexdigest()
    assert b'\\u6837' in wire.body
    expected = {'model': 'test-model', 'messages': [msg], 'tools': [tool], 'temperature': 0.7,
                'top_p': 0.95, 'max_tokens': 8}
    if preflight:
        expected.update(chat_template_kwargs={'enable_thinking': False}, reasoning_effort='low')
    assert json.loads(wire.body) == expected
    paths: list[str] = []

    def respond(req: httpx.Request) -> httpx.Response:
        """模拟 vLLM 预检和一条规范的工具回复。"""
        assert req.method == 'POST'
        assert req.url.host == 'example.invalid'
        assert req.headers['Authorization'] == 'Bearer synthetic-key'
        assert req.headers['Content-Type'] == 'application/json'
        assert req.content == wire.body
        paths.append(req.url.path)
        if req.url.path.endswith('/render'):
            return httpx.Response(200, json={'token_ids': [0, 1, 2]})
        return httpx.Response(200, json={
            'choices': [{'message': {'content': None, 'reasoning': 'Example reasoning', 'tool_calls': [
                {'id': 'call-example', 'type': 'function', 'function': {'name': 'work', 'arguments': '{}'}},
            ]}, 'finish_reason': 'tool_calls'}],
            'usage': {'prompt_tokens': 3, 'completion_tokens': 2},
        })

    service = replace(endpoint.transport, transport=httpx.MockTransport(respond))
    result = asyncio.run(exchange(service, wire))
    path = '/prefix/v1/chat/completions'
    assert paths == ([path + '/render', path] if preflight else [path])
    assert result.tokens == 3
    assert isinstance(result.reply, Success)
    message = result.reply.value.choices[0].message
    calls = message.tool_calls
    assert calls is not None and len(calls) == 1
    assert calls[0].id == 'call-example'
    assert calls[0].function.name == 'work'
    assert message.thought()
    assert message.history()['role'] == 'assistant'
    assert message.history()['reasoning'] == 'Example reasoning'
