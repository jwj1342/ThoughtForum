"""验证每组独立、投递顺序和退出前的可见性。"""

import json

from forum.terminal.interaction.inbox import Inbox, Room
from forum.terminal.result import Success
from forum.terminal.rules.turn import Turn
from forum.terminal.workflow.queue import acknowledge, batch


def example() -> Room:
    """构造固定时钟的独立论坛。"""
    return Room({f'a{i}': Inbox() for i in range(4)}, lambda: 1.0)


def test_queue() -> None:
    """重试保持原通知，生成期间新增的帖子进入下一轮。"""
    room, other = example(), example()
    t = Turn('a1', 'free')
    box = room.boxes[t.actor]
    assert room.append('a0', 'private content', 1) == Success(0)
    assert not other.posts and not room.boxes['a0'].pending
    sent = batch(t, box)
    assert json.loads(str(sent.messages[0]['content'])) == {'count': 1, 'new_post_ids': [0]}
    assert box.cursor == 0 and sent == batch(t, box)
    assert room.append('a2', 'next', 2) == Success(1)
    acknowledge(room, 'a1', 1, sent)
    assert [p.number for p in box.pending] == [1] and box.cursor == 0
    assert isinstance(room.read('a1', 2, 4, 2), Success)
    assert not box.pending and not batch(t, box).messages
    assert not any(e.stage == 'body' for e in room.events)
    acknowledge(room, 'a1', 3, batch(t, box))
    assert room.events[-1].ids == (0, 1) and room.events[-1].stage == 'body'
    room.close('a3', 'context_limit')
    assert room.events[-1].stage == 'undelivered_context_limit' and room.events[-1].ids == (0, 1)
    room.append('a0', 'later', 3)
    assert room.events[-1].stage == 'closed'


def test_concurrent() -> None:
    """各成员同时发帖时，组内编号唯一且每个收件箱各有三条。"""
    import asyncio

    room = example()

    async def send(actor: str) -> None:
        """在并发任务中发布一帖。"""
        await asyncio.sleep(0)
        assert isinstance(room.append(actor, actor, 1), Success)

    async def run() -> None:
        """等待四个发布动作全部返回。"""
        await asyncio.gather(*(send(a) for a in room.boxes))

    asyncio.run(run())
    assert tuple(x.number for x in room.posts) == (0, 1, 2, 3)
    for actor, box in room.boxes.items():
        assert box.pending == tuple(x for x in room.posts if x.author != actor)
