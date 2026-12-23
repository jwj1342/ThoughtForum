"""普通动作、等待与连续拒绝的独立结算。"""

from dataclasses import replace

from ..settings import Protocol, Runtime
from .turn import Turn, charge


def paid(t: Turn, p: Runtime, name: str, peers: int = 0) -> Turn:
    """终端扣点，按本次读到的同伴新帖数返分。"""
    after = charge(t, p)
    if t.credit is None:
        return after
    delta = peers if name == 'forum_read' else -int(name == 'hand')
    return replace(after, credit=t.credit + delta)


def waited(t: Turn, seconds: float) -> Turn:
    """单独累计等待时长与次数，不扣步和积分。"""
    return replace(t, stalls=0, waits=t.waits + 1, elapsed_wait=t.elapsed_wait + seconds)


def end_turn(before: Turn, after: Turn, p: Runtime, admitted: bool) -> Turn:
    """同一回复无论拒绝多少次都只计作一次空转。"""
    if not isinstance(p, Protocol) or after.stop or before.credit != 0 or admitted:
        return after
    failures = before.stalls + 1
    return replace(after, stalls=failures, stop='zero_confidence_stall' if failures >= p.stall_limit else '')
