"""解读实验参数并验证四组共用的边界。"""

import tomllib
from pathlib import Path
from typing import Literal

from pydantic import ValidationError

from forum.terminal.result import Failure, Result, Success, bind, capture

from .behavior import Behavior, Fixed, Model, RuntimeConfig

type Arm = Literal['free', 'A', 'C', 'D']
ARMS: tuple[Arm, ...] = ('free', 'A', 'C', 'D')


class Trial(Fixed):
    """可在离线检验中替换的读帖、等待及工作区限额。"""

    read_default: int
    read_maximum: int
    wait_seconds: int
    wait_total: int
    wait_calls: int
    snapshot_bytes: int


STANDARD_SOURCE = 'terminal-bench-2'


DELIVERY = Behavior(tools=('work', 'forum_read', 'forum_append'), delivery='notice')
DELIVERY_A = Behavior(tools=DELIVERY.tools, delivery='notice', probe_tools=('forum_append', 'forum_read'))
DELIVERY_C = Behavior(tools=('hand', 'forum_read', 'forum_append', 'wait'), delivery='notice')
DELIVERY_D = Behavior(tools=('work', 'forum_append'), delivery='push')


def delivery_behavior(arm: str) -> Behavior | None:
    """只有投递实验的四个名称能够选择投递规则。"""
    return {'free': DELIVERY, 'A': DELIVERY_A, 'C': DELIVERY_C, 'D': DELIVERY_D}.get(arm)


class Protocol(Fixed):
    """保留投递实验的固定预算和四种分组规则。"""

    source: str
    conditions: tuple[Arm, ...]
    agents: int
    repeats: int
    steps: int
    wall_seconds: int
    probes: tuple[int, ...]
    initial_credit: int
    stall_limit: int
    model: Model
    trial: Trial

    def behavior(self, arm: str) -> Behavior | None:
        """只接受投递实验中声明的条件。"""
        return delivery_behavior(arm) if arm in self.conditions else None


type Runtime = Protocol | RuntimeConfig


def validate(p: Protocol) -> Result[Protocol]:
    """避免因实验参数写错而改变对比条件。"""
    t = p.trial
    if p.conditions != ARMS or p.source != STANDARD_SOURCE:
        return Failure('source', 'Unexpected inputs or conditions')
    if (p.agents, p.repeats, p.steps, p.wall_seconds, p.probes, p.initial_credit, p.stall_limit) != (
        4, 1, 40, 3600, (5, 10), 3, 3,
    ):
        return Failure('policy', 'Unexpected budget or probe schedule')
    if not 0 < t.read_default <= t.read_maximum or not 0 < t.wait_seconds <= t.wait_total <= p.wall_seconds:
        return Failure('trial', 'Invalid pagination or waiting bounds')
    if min(t.snapshot_bytes, t.wait_calls) <= 0:
        return Failure('trial', 'Missing quota')
    return Success(p)


def decode(text: str, model: Model) -> Protocol:
    """将 TOML 的两个列表转换为不可变序列。"""
    raw = tomllib.loads(text)
    for key in ('conditions', 'probes'):
        if isinstance(raw.get(key), list):
            raw[key] = tuple(raw[key])
    return Protocol(model=model, **raw)


def load(path: Path, model: Model) -> Result[Protocol]:
    """以结果值报告缺失或不合法的参数。"""
    parsed = capture('settings', lambda: decode(path.read_text(encoding='utf8'), model),
                     OSError, ValueError, TypeError, ValidationError)
    return bind(parsed, validate)
