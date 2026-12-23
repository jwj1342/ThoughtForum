"""论坛动作只通过当前小组执行。"""

from dataclasses import dataclass

from forum.terminal.interaction.inbox import Room
from forum.terminal.result import Failure, Result, Success
from model.terminal.request import Object
from model.terminal.response import Call

from ..rules.action import Action
from ..rules.probe import Outcome, check, settle
from ..rules.turn import Turn
from ..settings import Protocol, Runtime
from .queue import record


@dataclass(frozen=True)
class ForumResult:
    """工具返回值和读到的新同伴帖子数。"""

    payload: Object
    peers: int


def apply(room: Room, t: Turn, action: Action, p: Runtime, request: int) -> Result[ForumResult]:
    """把本次发布或读取和触发动作的请求关联。"""
    if action.name == 'forum_append':
        post = room.append(t.actor, action.text, request)
        if isinstance(post, Failure):
            return post
        return Success(ForumResult({'post_id': post.value}, 0))
    if action.name != 'forum_read' or not isinstance(p, Protocol):
        return Failure('invalid_action', action.name)
    page = room.read(t.actor, action.limit, p.trial.read_maximum, request)
    if isinstance(page, Failure):
        return page
    items = page.value.posts
    payload: Object = {'posts': [record(x) for x in items], 'remaining_unread': page.value.remaining}
    return Success(ForumResult(payload, sum(x.author != t.actor for x in items)))


def probe(room: Room, t: Turn, calls: tuple[Call, ...], p: Runtime, request: int) -> tuple[Outcome, Object]:
    """错误调用只产生拒绝回执，绝不传给终端。"""
    rules = p.behavior(t.arm)
    sequence = rules.probe_tools if rules else ()
    checked = check(t, calls, p)
    result = checked if isinstance(checked, Failure) else apply(room, t, checked.value, p, request)
    if isinstance(result, Failure):
        return settle(t, result, sequence), {'error': result.operation, 'expected': t.probe}
    return settle(t, None, sequence), result.value.payload
