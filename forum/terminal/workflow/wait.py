"""限制等待总量，在没有可继续发帖的成员时主动唤醒。"""

import asyncio
from dataclasses import dataclass, field

from forum.terminal.interaction.inbox import Room
from forum.terminal.result import Failure, Result, Success

from ..rules.turn import Turn, allowed
from ..settings import Protocol


@dataclass(frozen=True)
class Wake:
    """等待只报告唤醒原因和耗时。"""

    reason: str
    seconds: float


@dataclass
class Waiting:
    """在一个组的同一事件循环内协调等待和退出。"""

    room: Room
    active: set[str] = field(default_factory=set[str])
    released: set[str] = field(default_factory=set[str])

    def reason(self, actor: str) -> str:
        """检查等待状态，最后进入等待的成员同时唤醒其余成员。"""
        box = self.room.boxes[actor]
        if any(x.author != actor for x in self.room.posts[box.cursor:]):
            return 'unread'
        alive = {key for key, item in self.room.boxes.items() if not item.closed}
        if not alive - {actor}:
            return 'peers_finished'
        if alive <= self.active and not self.released:
            self.released.update(alive)
            for target in alive:
                self.room.boxes[target].changed.set()
        return 'all_waiting' if actor in self.released else ''

    async def wait(self, t: Turn, p: Protocol, deadline: float) -> Result[Wake]:
        """等待不越过单次、累计与任务三重时限，取消时归还等待位置。"""
        actor = t.actor
        box = self.room.boxes.get(actor)
        if box is None or box.closed or actor in self.active or 'wait' not in allowed(t, p):
            return Failure('wait_unavailable', actor)
        now = self.room.clock
        start = now()
        end = min(deadline, start + p.trial.wait_seconds, start + p.trial.wait_total - t.elapsed_wait)
        self.active.add(actor)
        try:
            while True:
                box.changed.clear()
                reason = self.reason(actor)
                if reason:
                    return Success(Wake(reason, now() - start))
                try:
                    async with asyncio.timeout(max(0.0, end - now())):
                        await box.changed.wait()
                except TimeoutError:
                    return Success(Wake('deadline' if end == deadline else 'timeout', now() - start))
        finally:
            self.active.discard(actor)
            self.released.discard(actor)
