"""约定每轮遍历次数、打乱单位和成对批次顺序。"""

import math
import random

from .schema import Record, Settings


def order(cfg: Settings, rows: tuple[Record, ...]) -> tuple[Record, ...]:
    """每轮只访问训练数据，按单条或同一任务的两种状态打乱。"""
    n = cfg.steps * cfg.accumulation
    rng = random.Random(cfg.seed)
    if not rows:
        return ()
    epochs = math.ceil(n / len(rows))
    if not cfg.paired:
        return tuple(s for _ in range(epochs) for s in rng.sample(rows, len(rows)))[:n]
    names = sorted({s.key.rsplit('.', 1)[0] for s in rows})
    groups = tuple(tuple(s for s in rows if s.key.rsplit('.', 1)[0] == name) for name in names)
    if cfg.accumulation != 2 or any(len(g) != 2 or g[0].target == g[1].target for g in groups):
        return ()
    return tuple(s for _ in range(epochs) for pair in rng.sample(groups, len(groups)) for s in pair)[:n]
