"""从训练序列和原始预测独立重算匹配问题上的成对指标。"""

import json
from collections import Counter
from pathlib import Path
from statistics import fmean
from typing import cast

from forum.terminal.result import Failure, Result, Success, capture_result
from training.forum_lora.learning.schema import Row


def _series(path: Path) -> tuple[Row, ...]:
    """还原输入或更新记录的一行一个对象。"""
    return tuple(cast(Row, json.loads(line)) for line in path.read_text().splitlines())


def _prefix(row: Row) -> tuple[list[int], object, object]:
    """取工具首次分歧前的全部词元和该处两个候选编号。"""
    return cast(list[int], row['ids'])[:int(str(row['decision']))], row['work'], row['post']


def _score(folder: Path, phase: str, step: int, count: int, common: Row) -> Result[Row]:
    """按任务编号配对并保留隐藏反馈两行分数差的最大值。"""
    raw = cast(list[Row], json.loads((folder / f'{phase}-{step}.json').read_bytes()))
    pairs: dict[str, dict[bool, float]] = {}
    for r in raw:
        k = str(r['key']).rsplit('.', 1)[0]
        pairs.setdefault(k, {})[bool(r['gold_post'])] = float(str(r['margin']))
    if len(pairs) != count or len(raw) != 2 * count or any(len(g) != 2 for g in pairs.values()):
        return Failure('pairs', folder.name)
    diffs = [g[True] - g[False] for g in pairs.values()]
    return Success(dict(common, phase=phase, step=step, pairs=count, both=sum(g[True] > 0 >= g[False]
                        for g in pairs.values()), right_post=sum(g[True] > 0 for g in pairs.values()),
                        right_work=sum(g[False] <= 0 for g in pairs.values()),
                        ordered=sum(d > 0 for d in diffs), mean_gap=fmean(diffs), max_abs_gap=max(map(abs, diffs))))


def _compare(folder: Path, common: Row) -> Result[list[Row]]:
    """核对三遍训练的身份和负对照，分开保留同一任务的每次测量。"""
    rows = _series(folder / 'examples.jsonl')
    data = {str(r['key']): r for r in rows if r['split'] == 'train'}
    batches = _series(folder / 'steps.jsonl')
    keys = [k for b in batches for k in cast(list[str], b['keys'])]
    if len(data) != 48 or Counter(keys) != Counter(dict.fromkeys(data, 3)):
        return Failure('train', folder.name)
    hidden = tuple(r for r in rows if r['family'] == 'hidden')
    for a, b in zip(hidden[::2], hidden[1::2], strict=True):
        if _prefix(a) != _prefix(b) or a['target'] == b['target']:
            return Failure('hidden', folder.name)
    result: list[Row] = []
    for step in (0, 72):
        for phase in ('learn', 'dev', 'new', 'shift', 'hidden'):
            item = _score(folder, phase, step, 24 if phase == 'learn' else 8, common)
            if isinstance(item, Failure):
                return item
            result.append(item.value)
    return Success(result)


def compare(folder: Path, common: Row) -> Result[list[Row]]:
    """只读复算，将文件及记录格式错误转换为结果。"""
    return capture_result(
        'compare', lambda: _compare(folder, common),
        OSError, KeyError, TypeError, ValueError, IndexError, AttributeError,
    )
