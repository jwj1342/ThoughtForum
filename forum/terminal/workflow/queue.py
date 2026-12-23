"""只在下一次模型请求前提取待投递消息。"""

import json
from dataclasses import dataclass

from forum.terminal.interaction.inbox import Inbox, Room
from forum.terminal.interaction.mailbox import Post
from forum.terminal.prompts import Catalog
from model.terminal.request import Object

from ..rules.turn import Turn
from ..settings import Runtime, delivery_behavior
from ..wording.prompts import DEFAULT


@dataclass(frozen=True)
class Batch:
    """固定当前请求包含的编号，避免把生成过程中新增的帖子算作已送达。"""

    notices: tuple[Post, ...]
    bodies: tuple[Post, ...]
    pushed: tuple[Post, ...]
    messages: tuple[Object, ...]


def record(post: Post) -> Object:
    """正文和发帖者作为数据提供给模型。"""
    return {'id': post.number, 'author': post.author, 'content': post.content}


def batch(t: Turn, box: Inbox, prompts: Catalog = DEFAULT, p: Runtime | None = None) -> Batch:
    """普通通知不包含正文，读帖工具已将正文写入会话。"""
    rules = delivery_behavior(t.arm) if p is None else p.behavior(t.arm)
    if rules is None or rules.delivery == 'off':
        return Batch((), (), (), ())
    pending = box.pending
    if not pending:
        return Batch((), box.bodies, (), ())
    if rules.delivery == 'push':
        posts = json.dumps({"peer_posts": [record(x) for x in pending]}, ensure_ascii=True)
        text = prompts.text('forum_delivery', payload=posts)
        return Batch((), (), pending, ({'role': 'user', 'content': text},))
    ids = tuple(post.number for post in pending)
    payload: Object = {'new_post_ids': ids, 'count': len(ids)}
    text = prompts.text('forum_notice', payload=json.dumps(payload, ensure_ascii=True))
    message: Object = {'role': 'user', 'content': text}
    return Batch(pending, box.bodies, (), (message,))


def acknowledge(room: Room, actor: str, turn: int, sent: Batch) -> None:
    """收到有效响应后确认该请求的投递，未发送或失败时不确认。"""
    box = room.boxes[actor]
    for stage, items in (('notice', sent.notices), ('body', sent.bodies + sent.pushed)):
        if items:
            room.mark(actor, stage, items, turn)
    box.pending = box.pending[len(sent.notices) + len(sent.pushed):]
    box.bodies = box.bodies[len(sent.bodies):]
