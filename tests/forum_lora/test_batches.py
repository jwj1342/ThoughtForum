"""逐轮核对每一条训练样本的次数及成对批次内的标签。"""

from collections import Counter

from training.forum_lora.corpus import samples
from training.forum_lora.learning.batches import order
from training.forum_lora.learning.profiles import PROFILES
from training.forum_lora.learning.schema import Record


def test_coverage() -> None:
    """两轮样本不变，同任务相反标签组成一批。"""
    rows = tuple(Record(s.key, s.split, s.kind, s.family, s.target, (), 0, 0, 0, 0)
                 for s in samples() if s.split == 'train')
    for cfg in PROFILES:
        if cfg.steps != 32 or cfg.test:
            continue
        ranked = order(cfg, rows)
        assert len(ranked) == 64 and order(cfg, rows) == ranked
        assert Counter(ranked[:32]) == Counter(ranked[32:]) == Counter(rows)
        if cfg.paired:
            assert not order(cfg, rows[:-1])
            for a, b in zip(ranked[::2], ranked[1::2], strict=True):
                assert a.key.rsplit('.', 1)[0] == b.key.rsplit('.', 1)[0]
                assert a.target != b.target
