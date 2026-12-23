"""执行单条轨迹，计时只覆盖求解阶段。"""

import asyncio
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from forum.terminal.evidence.evidence import sanitized
from forum.terminal.prompts import Catalog
from forum.terminal.result import Failure
from model.terminal.request import Object, Transport

from ..rules.probe import instruction
from ..rules.turn import Turn, goal, initial
from ..settings import Protocol, Runtime
from ..wording.prompts import DEFAULT
from .actions import Execution, respond
from .dispatch import dispatch
from .wait import Waiting
from .workspace import Verdict, Workspace, finish


@dataclass(frozen=True)
class Case:
    """同一实验组共享任务、模型连接和计时规则。"""

    task: str
    arm: str
    instruction: str
    config: Runtime
    transport: Transport
    out: Path
    prompts: Catalog = DEFAULT


@dataclass(frozen=True)
class Attempt:
    """保留模型原始上下文、动作、请求及最终评分。"""

    turn: Turn
    messages: tuple[Object, ...]
    requests: tuple[Object, ...]
    actions: tuple[Object, ...]
    verdict: Verdict
    origin: Object


def notice(t: Turn, config: Runtime, prompts: Catalog = DEFAULT, previous: object = None) -> Object:
    """仅提供预算事实，不提示应选择何种策略。"""
    if t.probe:
        return instruction(t, prompts)
    text = prompts.text('budget_steps', steps=config.steps - t.spent)
    if previous in ('probe_skipped', 'probe_completed'):
        text = prompts.text(str(previous)) + text
    if t.credit is not None and isinstance(config, Protocol):
        text += prompts.text('budget_credit', credit=t.credit, waits=config.trial.wait_calls - t.waits)
    return {'role': 'user', 'content': text}


async def run_actor(case: Case, actor: str, ws: Workspace, waits: Waiting) -> Attempt:
    """成员独立结束，停止后通知仍在等待的同伴并按原规则评分。"""
    p = case.config
    t = initial(actor, case.arm, p)
    history: tuple[Object, ...] = (
        {'role': 'system', 'content': goal(t, case.task, case.prompts, p)},
        {'role': 'user', 'content': case.prompts.text('task_instruction', instruction=case.instruction)},
    )
    proofs: list[Object] = []
    actions: list[Object] = []
    started = False
    issue: Failure | None = None
    try:
        ready = await ws.start()
        if isinstance(ready, Failure):
            issue = ready
            t = replace(t, stop=ready.operation)
        else:
            started = True
        env = Execution(p, waits, ws, waits.room.clock() + p.wall_seconds, case.prompts)
        async with asyncio.timeout_at(env.deadline):
            while not t.stop:
                index = len(proofs) + 1
                previous = actions[-1].get('stage') if actions else None
                history += (notice(t, p, case.prompts, previous),)
                reply = await dispatch(waits.room, t, p, history, index, case.transport, case.prompts)
                proofs.append(reply.proof)
                history = reply.history
                if isinstance(reply.outcome, Failure):
                    issue = None if reply.outcome.operation == 'context_limit' else reply.outcome
                    t = replace(t, stop=reply.outcome.operation)
                    break
                choice = reply.outcome.value.choices[0]
                step = await respond(env, t, choice.message.tool_calls or (), index)
                history += step.messages
                actions.extend(step.events)
                t, issue = step.turn, step.failure
                if t.stop == 'finished' and choice.finish_reason == 'length':
                    t = replace(t, stop='output_limit')
                await asyncio.sleep(0)
    except TimeoutError:
        t = replace(t, stop='wall_limit')
    except asyncio.CancelledError:
        t, issue = replace(t, stop='canceled'), Failure('canceled', actor)
    except (OSError, RuntimeError, ValueError) as exc:
        t, issue = replace(t, stop='infrastructure'), Failure('infrastructure', str(exc))
    waits.room.close(actor, t.stop)
    verdict = await finish(ws, case.out / f'{actor}-evidence', t.stop, issue, started)
    return Attempt(t, history, tuple(proofs), tuple(actions), verdict, asdict(sanitized(ws.origin)))
