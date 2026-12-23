"""执行获准动作并给每个调用返回独立的工具回执。"""

import json
from dataclasses import dataclass, replace

from forum.terminal.prompts import Catalog
from forum.terminal.result import Failure, Result, Success
from model.terminal.request import Object
from model.terminal.response import Call

from ..rules.action import Action, admit
from ..rules.credit import end_turn, paid, waited
from ..rules.turn import Turn, allowed
from ..settings import Protocol, Runtime
from ..wording.feedback import explain
from ..wording.prompts import DEFAULT
from .forum import apply, probe
from .wait import Waiting
from .workspace import Workspace


@dataclass(frozen=True)
class Execution:
    """绑定本组共享的消息协调器和本次独占的终端。"""

    config: Runtime
    waits: Waiting
    ws: Workspace
    deadline: float
    prompts: Catalog = DEFAULT


@dataclass(frozen=True)
class Step:
    """记录本次回复产生的全部回执和状态变化。"""

    turn: Turn
    messages: tuple[Object, ...]
    events: tuple[Object, ...]
    failure: Failure | None = None


def receipt(call: Call, payload: Object) -> Object:
    """按模型请求的工具编号关联返回值。"""
    return {'role': 'tool', 'tool_call_id': call.id, 'content': json.dumps(payload, ensure_ascii=True)}


async def perform(env: Execution, t: Turn, a: Action, index: int) -> Result[tuple[Turn, Object]]:
    """等待不收费，命令的非零退出状态仍消耗预算。"""
    room, p = env.waits.room, env.config
    if a.name == 'wait':
        if not isinstance(p, Protocol):
            return Failure('invalid_action', a.name)
        wake = await env.waits.wait(t, p, env.deadline)
        if isinstance(wake, Failure):
            return wake
        info: Object = {'wake': wake.value.reason, 'seconds': wake.value.seconds}
        return Success((waited(t, wake.value.seconds), info))
    if a.name in ('work', 'hand'):
        command = await env.ws.execute(a.text, env.deadline - room.clock())
        if isinstance(command, Failure):
            return command
        return Success((paid(t, p, a.name), command.value))
    result = apply(room, t, a, p, index)
    if isinstance(result, Failure):
        return result
    return Success((paid(t, p, a.name, result.value.peers), result.value.payload))


async def respond(env: Execution, t: Turn, calls: tuple[Call, ...], index: int) -> Step:
    """每次回复最多执行一个终端命令或等待，探针不能夹带普通动作。"""
    if t.probe:
        result, probe_payload = probe(env.waits.room, t, calls, env.config, index)
        event: Object = {
            'turn': index,
            'stage': result.event,
            'expected': t.probe,
            'attempt': t.retries + 1,
            'error': result.error,
            'spent': t.spent,
            'requested': [c.function.name for c in calls],
        }
        feedback = explain(probe_payload, env.prompts) if result.error else probe_payload
        return Step(result.turn, tuple(receipt(c, feedback) for c in calls), (event,))
    if not calls:
        return Step(replace(t, stop='finished'), (), ())
    current, used, accepted = t, False, False
    replies: list[Object] = []
    events: list[Object] = []
    for call in calls:
        before, name = current, call.function.name
        single = name in ('wait', 'work', 'hand')
        valid = admit(current, call, env.config)
        if current.probe or current.stop or (used and single) or (accepted and name not in allowed(t, env.config)):
            valid = Failure('turn_boundary', name)
        problem: Failure | None = None
        payload: Object = {}
        if isinstance(valid, Failure):
            payload = {'error': valid.operation}
        else:
            outcome = await perform(env, current, valid.value, index)
            if isinstance(outcome, Failure):
                problem = outcome
                payload = {'error': outcome.operation}
                if name in ('work', 'hand'):
                    current = paid(current, env.config, name)
            else:
                current, payload = outcome.value
                accepted = True
                used = used or single
        replies.append(
            receipt(call, explain(payload, env.prompts) if isinstance(valid, Failure) or problem else payload)
        )
        events.append(
            {
                'turn': index,
                'stage': 'refused' if isinstance(valid, Failure) else 'admitted',
                'name': name,
                'call': call.id,
                'credit_before': before.credit,
                'credit_after': current.credit,
                'spent': current.spent,
                'result': payload,
            }
        )
        if problem:
            return Step(replace(current, stop=problem.operation), tuple(replies), tuple(events), problem)
    return Step(end_turn(t, current, env.config, accepted), tuple(replies), tuple(events))
