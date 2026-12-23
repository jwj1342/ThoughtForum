"""只向模型输入分歧点之前的词元，检查同一记录在两种位置的决定。"""

import json

import torch

from forum.terminal.result import Failure, Result, Success, capture_result

from ..adapter import Network, load
from ..corpus import Sample
from ..learning.encoding import encode_all
from ..learning.schema import Record, Row, Trial
from ..sources import verified
from .prefix import repeat, summarize


def _run_scores(trial: Trial, net: Network, data: tuple[Record, ...], label: str) -> Result[Row]:
    """比较本地工作与发帖的下一词元分数，逐条记录分差。"""
    scores: list[float] = []
    with torch.no_grad(), (trial.out / f'{label}.jsonl').open('x') as stream:
        for row in data:
            ids = torch.tensor([row.ids[:row.decision]], device='cuda')
            logits = net.logits(ids, 1)
            if isinstance(logits, Failure):
                return logits
            point = logits.value[0, -1].float()
            margin = float(point[row.post] - point[row.work])
            scores.append(margin)
            stream.write(json.dumps({'key': row.key, 'margin': margin, 'target': row.target}, allow_nan=False) + '\n')
    result = summarize(tuple(scores[:96]))
    if isinstance(result, Failure):
        return result
    if len(scores) != 144:
        return Failure('prefix', 'expected 96 crossed and 48 repeated decisions')
    values = dict(repeat(tuple(scores[96:])), **result.value)
    for k, v in values.items():
        trial.log(f'{label}/{k}', float(str(v)), 0)
    return Success(values)


def _examine(trial: Trial, data: tuple[Sample, ...]) -> Result[Row]:
    """在同一主干上先关闭适配器，再按摘要逐一加载同深度的两组权重。"""
    cfg = trial.cfg
    rows = encode_all(trial, data)
    if isinstance(rows, Failure):
        return rows
    hidden = tuple(r for r in rows.value if r.family in ('blind', 'hidden'))
    for a, b in zip(hidden[::2], hidden[1::2], strict=True):
        if (a.ids[:a.decision], a.post, a.work) != (b.ids[:b.decision], b.post, b.work):
            return Failure('blind', a.key)
    model = load(trial.model, cfg.dtype, cfg.rank, cfg.alpha, cfg.last, cfg.seed)
    if isinstance(model, Failure):
        return model
    net = model.value
    results: Row = {}
    for label, source in (('base', None), *((s.label, s) for s in trial.sources)):
        if source is not None:
            path = verified(source)
            if isinstance(path, Failure):
                return path
            restored = net.restore(path.value)
            if isinstance(restored, Failure):
                return restored
        enabled = net.set_enabled(source is not None)
        if isinstance(enabled, Failure):
            return enabled
        scores = run_scores(trial, net, rows.value, label)
        if isinstance(scores, Failure):
            return scores
        results[label] = scores.value
    return Success(results)


def run_scores(trial: Trial, net: Network, data: tuple[Record, ...], label: str) -> Result[Row]:
    """将分数计算和写入错误转换为结果。"""
    return capture_result(
        'run_scores', lambda: _run_scores(trial, net, data, label),
        RuntimeError, OSError, TypeError, ValueError, IndexError,
    )


def examine(trial: Trial, data: tuple[Sample, ...]) -> Result[Row]:
    """将交换对照计算和读写错误转换为结果。"""
    return capture_result(
        'examine', lambda: _examine(trial, data),
        RuntimeError, OSError, TypeError, ValueError, ImportError,
    )
