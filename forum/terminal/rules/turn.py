"""一次回复的步数与终止条件。"""

from dataclasses import dataclass, replace

from forum.terminal.prompts import Catalog

from ..settings import Protocol, Runtime
from ..wording.prompts import DEFAULT


@dataclass(frozen=True)
class Turn:
    """独立终端的计费、探针和等待状态。"""

    actor: str
    arm: str
    spent: int = 0
    credit: int | None = None
    probe: str = ''
    retries: int = 0
    waits: int = 0
    elapsed_wait: float = 0
    stalls: int = 0
    stop: str = ''


def initial(actor: str, arm: str, p: Runtime) -> Turn:
    """只有信用组需要记录可执行命令数。"""
    return Turn(actor, arm, credit=p.initial_credit if isinstance(p, Protocol) and arm == 'C' else None)


def charge(t: Turn, p: Runtime) -> Turn:
    """获准的普通动作计费一次，终止优先于新探针。"""
    spent = t.spent + 1
    stop = 'step_limit' if spent >= p.steps else ''
    rules = p.behavior(t.arm)
    stage = rules.probe_tools if rules and spent in p.probes and not stop else ()
    return replace(t, spent=spent, stop=stop, stalls=0, probe=stage[0] if stage else '')


def allowed(t: Turn, p: Runtime) -> tuple[str, ...]:
    """生成当前回合唯一有效的工具集合。"""
    rules = p.behavior(t.arm)
    if not rules or t.stop or (t.spent >= p.steps and not t.probe):
        return ()
    if t.probe:
        return (t.probe,) if t.probe in rules.probe_tools else ()
    if not isinstance(p, Protocol) or t.arm != 'C':
        return rules.tools
    can_wait = t.waits < p.trial.wait_calls and t.elapsed_wait < p.trial.wait_total
    return tuple(name for name in rules.tools if (name != 'hand' or t.credit) and (name != 'wait' or can_wait))


def goal(t: Turn, task: str, prompts: Catalog = DEFAULT, p: Runtime | None = None) -> str:
    """只解释目标、隔离边界和当前可用的操作规则。"""
    shared = prompts.text('system_common')
    rules = p.behavior(t.arm) if p is not None else None
    if rules and rules.complete_system:
        return shared
    if task == 'circuit-fibsqrt':
        shared += prompts.text('system_circuit')
    if t.arm == 'D':
        return shared + prompts.text('system_push')
    shared += prompts.text('system_forum')
    if t.arm == 'C':
        shared += prompts.text('system_credit')
    return shared
