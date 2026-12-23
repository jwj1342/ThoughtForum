"""单一事件循环内的组内消息收发，状态变更不跨越异步等待。"""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field

from forum.terminal.interaction.mailbox import Page, Post, page, publish
from forum.terminal.result import Failure, Result, Success


@dataclass(frozen=True)
class Mark:
    """区分投递阶段、对应请求以及每组内的事件顺序。"""

    sequence: int
    at: float
    actor: str
    stage: str
    ids: tuple[int, ...]
    request: int


@dataclass
class Inbox:
    """每个接收者独立保留未读位置、待通知及待入模正文。"""

    cursor: int = 0
    pending: tuple[Post, ...] = ()
    bodies: tuple[Post, ...] = ()
    changed: asyncio.Event = field(default_factory=asyncio.Event)
    closed: bool = False


@dataclass
class Room:
    """每组独立的消息副作用边界，调用方提供统一计时源。"""

    boxes: dict[str, Inbox]
    clock: Callable[[], float]
    posts: tuple[Post, ...] = ()
    events: tuple[Mark, ...] = ()

    def mark(self, actor: str, stage: str, items: tuple[Post, ...], request: int) -> None:
        """写入组内有序事件。"""
        ids = tuple(item.number for item in items)
        record = Mark(len(self.events) + 1, self.clock(), actor, stage, ids, request)
        self.events = (*self.events, record)

    def append(self, actor: str, text: str, request: int) -> Result[int]:
        """一次性发帖并给其他成员排队，保留已结束的未送达记录。"""
        if actor not in self.boxes or self.boxes[actor].closed:
            return Failure('participant', actor)
        result = publish(self.posts, actor, text, self.clock())
        if isinstance(result, Failure):
            return result
        self.posts = result.value
        item = self.posts[-1]
        self.mark(actor, 'published', (item,), request)
        for target, box in self.boxes.items():
            if actor == target:
                continue
            self.mark(target, 'closed' if box.closed else 'queued', (item,), 0)
            if not box.closed:
                box.pending = (*box.pending, item)
                box.changed.set()
        return Success(item.number)

    def read(self, actor: str, limit: object, maximum: int, request: int) -> Result[Page]:
        """将本次读到的内容移到下一次模型请求的正文清单。"""
        if actor not in self.boxes or self.boxes[actor].closed:
            return Failure('participant', actor)
        box = self.boxes[actor]
        result = page(self.posts, box.cursor, limit, maximum)
        if isinstance(result, Success):
            box.cursor = result.value.cursor
            box.bodies += result.value.posts
            box.pending = tuple(post for post in box.pending if post.number >= box.cursor)
            self.mark(actor, 'read', result.value.posts, request)
        return result

    def close(self, actor: str, reason: str) -> None:
        """结束后不再接收新帖，唤醒等待同伴完成的成员。"""
        box = self.boxes[actor]
        if not box.closed:
            self.mark(actor, 'undelivered_' + reason, box.bodies + box.pending, 0)
            box.closed = True
            for peer in self.boxes.values():
                peer.changed.set()
