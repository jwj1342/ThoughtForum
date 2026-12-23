"""在真实工具名的首个分歧处读出决策，同时保留整段工具调用的预测损失。"""

import json
import math
from dataclasses import asdict, dataclass
from statistics import fmean

import torch
import torch.nn.functional as F

from forum.terminal.result import Failure, Result, Success, capture_result

from ..adapter import Network
from .schema import Record, Trial


@dataclass(frozen=True)
class Loss:
    """保留有梯度的损失和二选一差值。"""

    nll: torch.Tensor
    choice: torch.Tensor
    margin: torch.Tensor
    best: torch.Tensor


def _forward(net: Network, row: Record) -> Result[Loss]:
    """只取末尾预测目标所需的分数，输入与目标严格错开一个词元。"""
    labels = torch.tensor(row.ids[row.start:], device='cuda', dtype=torch.long)
    inputs = torch.tensor([row.ids[:-1]], device='cuda', dtype=torch.long)
    output = net.logits(inputs, labels.numel())
    if isinstance(output, Failure):
        return output
    logits = output.value[0].float()
    losses = F.cross_entropy(logits, labels, reduction='none')
    offset = row.decision - row.start
    point = logits[offset]
    return Success(Loss(losses.mean(), losses[offset], point[row.post] - point[row.work], point.argmax()))


@dataclass(frozen=True)
class Reading:
    """记录工具决策处的原始倾向和完整调用损失。"""

    key: str
    nll: float
    choice: float
    margin: float
    post: bool
    gold_post: bool
    top_correct: bool


def metrics(rows: tuple[Reading, ...]) -> dict[str, float]:
    """同时衡量两类决策和同一任务下两种状态都判对的比例。"""
    pairs = {r.key.rsplit('.', 1)[0] for r in rows}
    missed = {r.key.rsplit('.', 1)[0] for r in rows if r.post != r.gold_post}
    return {
        'nll': fmean(r.nll for r in rows), 'choice_nll': fmean(r.choice for r in rows),
        'choice_accuracy': fmean(r.post == r.gold_post for r in rows),
        'choice_top1': fmean(r.top_correct for r in rows), 'post_rate': fmean(r.post for r in rows),
        'pair_accuracy': 1 - len(missed) / len(pairs),
        'recall_post': fmean(r.post for r in rows if r.gold_post),
        'recall_work': fmean(not r.post for r in rows if not r.gold_post),
        'binary_nll': fmean(math.log1p(math.exp(-abs(r.margin))) + max(0., -r.margin if r.gold_post else r.margin)
                            for r in rows),
    }


def _evaluate(trial: Trial, net: Network, data: tuple[Record, ...], step: int, phase: str) -> Result[dict[str, float]]:
    """记录单条结果与整体指标，不用测试数据决定训练步数。"""
    if {row.target for row in data} != {'work', 'forum_append'}:
        return Failure('evaluation', 'expected both target tools')
    readings: list[Reading] = []
    with torch.no_grad():
        for row in data:
            result = forward(net, row)
            if isinstance(result, Failure):
                return result
            loss = result.value
            margin = float(loss.margin)
            if not math.isfinite(margin) or not math.isfinite(float(loss.nll)):
                return Failure('evaluation', f'nonfinite logits for {row.key}')
            readings.append(Reading(row.key, float(loss.nll), float(loss.choice), margin, margin > 0,
                                    row.target == 'forum_append', int(loss.best) == row.ids[row.decision]))
    scores = metrics(tuple(readings))
    path = trial.out / f'{phase}-{step}.json'
    path.write_text(json.dumps([asdict(r) for r in readings], indent=2, allow_nan=False))
    for key, value in scores.items():
        trial.log(f'{phase}/{key}', value, step)
    print(phase, step, scores, flush=True)
    return Success(scores)


def forward(net: Network, row: Record) -> Result[Loss]:
    """将张量运算失败转换为结果。"""
    return capture_result(
        'forward', lambda: _forward(net, row),
        RuntimeError, TypeError, ValueError, IndexError,
    )


def evaluate(trial: Trial, net: Network, data: tuple[Record, ...], step: int, phase: str) -> Result[dict[str, float]]:
    """将评价中的计算和写入错误转换为结果。"""
    return capture_result(
        'evaluate', lambda: _evaluate(trial, net, data, step, phase),
        RuntimeError, OSError, TypeError, ValueError, IndexError,
    )
