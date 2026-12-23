"""按接收者和请求编号汇总可复核的工具行为。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from forum.terminal.interaction.inbox import Mark
from model.terminal.request import Object

if TYPE_CHECKING:
    from forum.terminal.workflow.actor import Attempt
    from forum.terminal.workflow.group import Group


@dataclass(frozen=True)
class Review:
    """逐条核读用的具体证据位置，不根据调用量推断采纳。"""

    actor: str
    post: int
    delivery_turn: int
    action_turn: int
    call: str
    prior: str
    result: str


def delivered(events: tuple[Mark, ...], actor: str, own: set[int]) -> dict[int, int]:
    """只计算实际进入模型请求的同伴正文。"""
    return {n: e.request for e in events if e.actor == actor and e.stage == 'body' for n in e.ids if n not in own}


def number(row: Object, key: str) -> int:
    """读取事件内由计数器写入的正整数或零。"""
    value = row.get(key)
    return value if type(value) is int else -1


def counts(group: Group, attempt: Attempt) -> Object:
    """以成功回复及获准动作计算分母、等待结果和接收后的行动。"""
    actor = attempt.turn.actor
    own = {post.number for post in group.posts if post.author == actor}
    received = delivered(group.events, actor, own)
    events = [e for e in group.events if e.actor == actor]
    proofs = [r for r in attempt.requests if 'output_tokens' in r]
    actions = [e for e in attempt.actions if e['stage'] == 'admitted']
    forum = [e for e in actions if e['name'] in ('forum_append', 'forum_read')]
    completed = sum(e['stage'] == 'probe_completed' for e in attempt.actions)
    assigned = sum(e['stage'] in ('probe_completed', 'probe_posted') for e in attempt.actions)
    waits = [e for e in actions if e['name'] == 'wait']
    commands = [e for e in actions if e['name'] in ('work', 'hand')]
    first = min(received.values(), default=len(attempt.requests) + 1)
    costs = [n for r in proofs if isinstance(n := r.get('delivery_tokens'), int)]
    missed = {
        n for e in events if e.stage == 'closed' or e.stage.startswith('undelivered_') for n in e.ids if n not in own
    }
    return {
        'actor': actor,
        'score': attempt.verdict.score,
        'stop': attempt.turn.stop,
        'refused': sum(e['stage'] == 'refused' for e in attempt.actions),
        'probe_errors': sum(bool(e.get('error')) for e in attempt.actions),
        'undelivered': sorted(missed),
        'published': len(own),
        'peer_posts': len(group.posts) - len(own),
        'unread_peer_posts': len(group.posts) - len(own) - len(received),
        'forum_with_terminal': sum(e['credit_before'] != 0 for e in forum),
        'step': attempt.turn.spent,
        'missing': attempt.verdict.score is None,
        'free_forum': assigned,
        'first_credit': forum[0]['credit_before'] if forum else None,
        'forum_at_zero': sum(e['credit_before'] == 0 for e in forum),
        'post_ten': any(not r['probe'] and number(r, 'step') >= 10 for r in proofs),
        'post_ten_forum': sum(number(e, 'spent') > 10 for e in forum),
        'probes_completed': completed,
        'probes_skipped': sum(e['stage'] == 'probe_skipped' for e in attempt.actions),
        'notifications': sum(len(e.ids) for e in events if e.stage == 'notice'),
        'queued': sum(len(e.ids) for e in events if e.stage == 'queued'),
        'peer_bodies': received,
        'opportunity': any(number(r, 'turn') >= first and not r['probe'] for r in proofs),
        'commands_after': sum(number(e, 'turn') >= first for e in commands),
        'delivery_tokens': sum(costs),
        'delivery_measurements': len(costs),
        'unmeasured': sum('measurement_error' in r for r in attempt.requests),
        'waits': [e['result'] for e in waits],
        'waited_seconds': attempt.turn.elapsed_wait,
        'wait_followed_by_body': sum(any(n > number(e, 'turn') for n in received.values()) for e in waits),
        'wait_followed_by_hand': sum(
            any(cmd['name'] == 'hand' and number(cmd, 'turn') > number(e, 'turn') for cmd in commands) for e in waits
        ),
        'response': None,
        'adoption': None,
        'paid_forum': len(forum),
    }


def compare(base: bool | None, treatment: bool | None) -> str:
    """同一题的组结果缺失时不推断胜负。"""
    if base is None or treatment is None:
        return 'unknown'
    if base == treatment:
        return 'same'
    return 'gained' if treatment else 'lost'


def verified(group: Group, note: Review) -> bool:
    """核实引用的同伴帖和获准动作可定位，语义仍由复核者判断。"""
    expected = {'response': ('forum_append',), 'adoption': ('work', 'hand')}
    attempt = next((a for a in group.attempts if a.turn.actor == note.actor), None)
    if attempt is None or not note.prior.strip() or note.delivery_turn > note.action_turn:
        return False
    own = {p.number for p in group.posts if p.author == note.actor}
    if delivered(group.events, note.actor, own).get(note.post) != note.delivery_turn:
        return False
    return any(
        e['stage'] == 'admitted'
        and e['turn'] == note.action_turn
        and e['call'] == note.call
        and e['name'] in expected.get(note.result, ())
        for e in attempt.actions
    )
