"""固定小规模对照的样本顺序和优化步数。"""

from forum.terminal.result import Failure, Result, Success

from .schema import Settings

# 定义训练、留出评估及反馈位置对照的固定参数。
PROFILES = (
    Settings('swap-2', 72, 2, 0.0002, mode='swap'),
    Settings('swap-4', 72, 4, 0.0002, mode='swap'),
    *(Settings(f'match-{depth}-{seed}', 72, depth, 0.0002, extra_choice=0.5, checkpoint_every=24,
               paired=True, relevance=True, seed=seed) for depth in (2, 4) for seed in (142, 319)),
    Settings('context-short', 4, 2, 0.0002, extra_choice=0.5, checkpoint_every=4),
    Settings('context-mid', 4, 2, 0.0002, extra_choice=0.5, checkpoint_every=4, extra_history=1400, max_length=2200),
    Settings('context-long', 4, 2, 0.0002, extra_choice=0.5, checkpoint_every=4, extra_history=3450, max_length=4200),
    Settings('paired', 32, 2, 0.0002, extra_choice=0.5, paired=True),
    Settings('paired-repeat', 32, 2, 0.0002, extra_choice=0.5, paired=True, seed=319),
    Settings('deeper', 32, 4, 0.0002, extra_choice=0.5, paired=True),
    Settings('deeper-repeat', 32, 4, 0.0002, extra_choice=0.5, paired=True, seed=319),
    Settings('base', 32, 2, 0.0002, mode='base'),
    Settings('fitted', 32, 2, 0.0002, extra_choice=0.5, mode='fitted'),
    Settings('repeat', 32, 2, 0.0002, extra_choice=0.5, seed=319),
    Settings('smoke', 2, 1, 0.0002, checkpoint_every=2),
    Settings('shallow', 32, 1, 0.0002),
    Settings('plain', 32, 2, 0.0002),
    Settings('choice', 32, 2, 0.0002, extra_choice=0.5),
    Settings('lower', 32, 2, 0.00005, extra_choice=0.5),
)


def select(name: str) -> Result[Settings]:
    """只运行显式选中的一项配置。"""
    for profile in PROFILES:
        if profile.name == name:
            return Success(profile)
    return Failure('profile', name)
