"""核对自动投递正文及其对可用上下文的影响。"""

import asyncio
import json

from forum.terminal.interaction.inbox import Inbox, Room
from forum.terminal.result import Failure, Result, Success
from forum.terminal.rules.turn import Turn, allowed
from forum.terminal.settings import Protocol
from forum.terminal.workflow.dispatch import dispatch
from forum.terminal.workflow.queue import batch


class Fake:
    """按新增消息估算长度，按需模拟服务故障。"""

    def __init__(self, n: int, failed: bool) -> None:
        """区分正文超限和生成失败。"""
        self.n = n
        self.failed = failed
        self.sent: list[bytes] = []

    async def render(self, body: bytes) -> Result[int]:
        """给无正文请求固定基准长度。"""
        return Success(self.n if b'peer_posts' in body else 7)

    async def generate(self, body: bytes) -> Result[bytes]:
        """保存实际收到的内容后返回模型样例。"""
        self.sent.append(body)
        if self.failed:
            return Failure('provider_error', '422')
        return Success(json.dumps({'choices': [{'message': {'content': 'ok'}, 'finish_reason': 'stop'}],
                                   'usage': {'prompt_tokens': self.n, 'completion_tokens': 1}}).encode())


def test_push(config: Protocol) -> None:
    """三份正文按编号送达，作者不自收，不消耗额外步骤。"""
    room = Room({f'a{i}': Inbox() for i in range(4)}, lambda: 1.0)
    room.append('a0', 'first', 1)
    room.append('a0', '第二条', 2)
    assert not room.boxes['a0'].pending
    for actor in ('a1', 'a2', 'a3'):
        t = Turn(actor, 'D')
        assert allowed(t, config) == ('work', 'forum_append')
        fake = Fake(55, False)
        result = asyncio.run(dispatch(room, t, config, (), 1, fake))
        assert isinstance(result.outcome, Success) and result.proof['delivery_tokens'] == 48
        data = json.loads(json.loads(fake.sent[0])['messages'][0]['content'])
        assert data['peer_posts'] == [{'id': 0, 'author': 'a0', 'content': 'first'},
                                      {'id': 1, 'author': 'a0', 'content': '第二条'}]
        assert not batch(t, room.boxes[actor]).messages and t.spent == 0
    assert sum(x.stage == 'body' and x.ids == (0, 1) for x in room.events) == 3


def test_no_false_delivery(config: Protocol) -> None:
    """截止前没有完成请求的接收者不计入已送达。"""
    room = Room({f'a{i}': Inbox() for i in range(4)}, lambda: 1.0)
    room.close('a3', 'finished')
    room.append('a0', 'post', 1)
    assert not room.boxes['a3'].pending
    for actor, n, error in [('a1', 122881, 'context_limit'), ('a2', 12, 'provider_error')]:
        service = Fake(n, True)
        result = asyncio.run(dispatch(room, Turn(actor, 'D'), config, (), 1, service))
        assert isinstance(result.outcome, Failure) and result.outcome.operation == error
        assert len(service.sent) == int(n == 12)
        room.close(actor, error)
        assert room.events[-1].ids == (0,) and room.events[-1].stage == 'undelivered_' + error
    assert not any(event.stage == 'body' for event in room.events)
