"""分别复算训练样本、新编号、同义改写和隐藏状态上的工具选择。"""

from forum.terminal.result import Failure, Result, Success

from ..adapter import Network
from .measure import evaluate
from .schema import Record, Row, Trial


def diagnose(trial: Trial, net: Network, rows: tuple[Record, ...], step: int) -> Result[Row]:
    """只在固定起点和终点测量，不使用测试指标调节更新。"""
    values: Row = {}
    for name in ('learn', 'new', 'shift', 'hidden'):
        group = tuple(r for r in rows if r.family == name)
        result = evaluate(trial, net, group, step, name)
        if isinstance(result, Failure):
            return result
        values[name] = result.value
    return Success(values)
