"""附加交流步骤单独计数，不终止普通任务。"""

from dataclasses import dataclass, replace
from itertools import pairwise

from forum.terminal.prompts import Catalog
from forum.terminal.result import Failure, Result
from model.terminal.request import Object
from model.terminal.response import Call

from ..settings import Runtime
from ..wording.prompts import DEFAULT
from .action import Action, admit
from .turn import Turn


@dataclass(frozen=True)
class Outcome:
    """保存阶段、重试次数以及恢复结果。"""

    turn: Turn
    event: str
    error: str = ''


def instruction(t: Turn, prompts: Catalog = DEFAULT) -> Object:
    """说明本次唯一允许的工具和恢复条件。"""
    return {'role': 'user', 'content': prompts.text('probe_instruction', tool=t.probe)}


def check(t: Turn, calls: tuple[Call, ...], p: Runtime) -> Result[Action]:
    """整轮验证后再发帖，避免多动作回复产生部分写入。"""
    if not t.probe or len(calls) != 1:
        return Failure('expected_probe_tool', t.probe)
    return admit(t, calls[0], p)


def settle(t: Turn, failure: Failure | None, sequence: tuple[str, ...] = ('forum_append', 'forum_read')) -> Outcome:
    """每个阶段至多重试一次，最后一个阶段后恢复普通动作。"""
    if failure is not None:
        if t.retries == 0:
            return Outcome(replace(t, retries=1), 'probe_retry', failure.operation)
        return Outcome(replace(t, probe='', retries=0), 'probe_skipped', failure.operation)
    for current, following in pairwise(sequence):
        if t.probe == current:
            return Outcome(replace(t, probe=following, retries=0), 'probe_posted')
    return Outcome(replace(t, probe='', retries=0), 'probe_completed')
