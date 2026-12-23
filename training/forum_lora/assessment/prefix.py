"""以相同长度的可见前缀复核工具分歧的分数，不读参考后缀。"""

import math

from forum.terminal.result import Failure, Result, Success

from ..learning.schema import Row


def repeat(scores: tuple[float, ...]) -> Row:
    """按初始匹配实验的固定顺序重算成对数，并量出遮挡分差。"""
    counts: Row = {}
    for name, i in (('new', 0), ('shift', 16), ('hidden', 32)):
        pairs = zip(scores[i:i+16:2], scores[i+1:i+16:2], strict=True)
        counts[name] = sum(a > 0 >= b for a, b in pairs)
    counts['hidden_delta'] = max(abs(a - b) for a, b in zip(scores[32::2], scores[33::2], strict=True))
    return counts


def summarize(scores: tuple[float, ...]) -> Result[dict[str, int]]:
    """顺序为同一编号在前与在后，每种位置先测可见再测遮挡，各有两种标签。"""
    if len(scores) != 96 or not all(map(math.isfinite, scores)):
        return Failure('crossed', 'length or numerical error')
    if scores[2::4] != scores[3::4]:
        return Failure('blind', 'same prefix yielded different margins')
    pairs = tuple(x > 0 >= y for x, y in zip(scores[::4], scores[1::4], strict=True))
    return Success({'records': 12, 'first': sum(pairs[::2]), 'last': sum(pairs[1::2]),
                        'all_four': sum(a and b for a, b in zip(pairs[::2], pairs[1::2], strict=True)),
                        'right_post': sum(x > 0 for x in scores[::4]), 'right_work': sum(x <= 0 for x in scores[1::4]),
                        'blind_posts': sum(x > 0 for x in scores[2::4]),
                        'reversed': sum((scores[i] > 0) != (scores[i+4] > 0)
                                     for i in range(len(scores)) if i % 8 in (0, 1))})
