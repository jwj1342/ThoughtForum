"""提供按任务域分隔的合成终端决策样本。"""

from hashlib import sha256

from .dev import DEV
from .heldout import TEST
from .records import Family, Kind, Sample, Split, Step
from .train_operations import OPERATIONS
from .train_workspace import WORKSPACE

__all__ = ['Sample', 'samples']


def _family(split: Split, family: Family) -> tuple[Sample, ...]:
    """展开一组对照任务，将语义字段和输入消息分开。"""
    return tuple(
        _sample(split, family.name, index, pair.user, pair.probe, kind, step)
        for index, pair in enumerate(family.pairs, start=1)
        for kind, step in pair.variants()
    )


def _sample(split: Split, family: str, index: int, user: str, probe: str, kind: Kind, step: Step) -> Sample:
    """用终端观测生成短编号，编号不包含目标类别。"""
    suffix = sha256(step.output.encode()).hexdigest()[:8]
    return Sample(f'{family}.{index}.{suffix}', split, family, kind, user, probe, step)


def _order(sample: Sample) -> bytes:
    """固定顺序而不把同一任务的两条样本放在固定相邻位置。"""
    return sha256(sample.key.encode()).digest()


def samples() -> tuple[Sample, ...]:
    """返回完整语料，包含训练、开发和测试样本。"""
    groups: tuple[tuple[Split, tuple[Family, ...]], ...] = (
        ('train', OPERATIONS + WORKSPACE), ('dev', DEV), ('test', TEST),
    )
    return tuple(
        sample for split, families in groups
        for sample in sorted((row for family in families for row in _family(split, family)), key=_order)
    )
