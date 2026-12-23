"""验证无需网络的模拟回合与强制论坛工具。"""

import asyncio
import json

import pytest

from forum.terminal.result import Failure, Success
from model.terminal import Endpoint, demo
from model.terminal.request import Object, request
from model.terminal.response import Call, exchange


def _step(endpoint: Endpoint, history: list[Object], names: tuple[str, ...]) -> Call | None:
    """模拟普通会话，并在历史中添加工具回复供后续轮次使用。"""
    tools: tuple[Object, ...] = tuple({'type': 'function', 'function': {'name': name}} for name in names)
    built = request(endpoint.model, tuple(history), tools)
    assert isinstance(built, Success)
    result = asyncio.run(exchange(endpoint.transport, built.value))
    assert result.tokens == max(1, len(history))
    assert isinstance(result.reply, Success)
    choice = result.reply.value.choices[0]
    history.append(choice.message.history())
    calls = choice.message.tool_calls
    if calls is None:
        assert choice.finish_reason == 'stop'
        return None
    assert choice.finish_reason == 'tool_calls' and len(calls) == 1
    assert choice.message.thought()
    call = calls[0]
    history.append({'role': 'tool', 'content': 'Synthetic tool result', 'tool_call_id': call.id})
    return call


@pytest.mark.parametrize(('normal', 'read'), [
    (('work', 'forum_append', 'forum_read'), True),
    (('work', 'forum_append'), False),
])
def test_demo_forum_question(normal: tuple[str, ...], read: bool) -> None:
    """模拟第 5 步后的强制发帖以及可选的跟进读帖。"""
    endpoint = demo()
    assert endpoint.snapshot()['backend'] == 'demo'
    history: list[Object] = [{'role': 'user', 'content': 'Sample exercise'}]
    for _ in range(5):
        call = _step(endpoint, history, normal)
        assert call is not None and call.function.name == 'work'
        assert json.loads(call.function.arguments) == {'command': r"printf '42\n' > /app/answer.txt"}
    post = _step(endpoint, history, ('forum_append',))
    assert post is not None and post.function.name == 'forum_append'
    assert json.loads(post.function.arguments)['content'].endswith('?')
    if read:
        fetch = _step(endpoint, history, ('forum_read',))
        assert fetch is not None and fetch.function.name == 'forum_read'
        assert json.loads(fetch.function.arguments) == {}
    assert _step(endpoint, history, normal) is None


def test_demo_hand_and_independent_sessions() -> None:
    """可改用 hand，并可在同一模拟服务上运行独立会话。"""
    endpoint = demo()
    first: list[Object] = []
    second: list[Object] = []
    for _ in range(5):
        call = _step(endpoint, first, ('hand', 'wait'))
        assert call is not None and call.function.name == 'hand'
        assert json.loads(call.function.arguments) == {'command': r"printf '42\n' > /app/answer.txt"}
    assert _step(endpoint, first, ('hand', 'wait')) is None
    assert _step(endpoint, second, ('hand', 'wait')) is not None


def test_demo_invalid_request() -> None:
    """无效 JSON 不产生工具调用。"""
    result = asyncio.run(demo().transport.generate(b'invalid json'))
    assert result == Failure('provider_error', 'Invalid demo request')
