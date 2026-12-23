"""声明可比较的训练参数和单条工具调用监督区间。"""

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from ..sources import AdapterSource

# 固定训练、基座、单适配器和交换对照四种运行方式。
type Mode = Literal['train', 'base', 'fitted', 'swap']

# 记录名称、值和训练步。
type Log = Callable[[str, float, int], None]
# 保存输入消息或输出指标的动态字段。
type Row = dict[str, object]


@dataclass(frozen=True)
class Settings:
    """每个优化步骤累积若干条样本，每条样本等权。"""

    name: str
    steps: int
    last: int
    lr: float
    extra_choice: float = 0.0
    rank: int = 8
    alpha: float = 16.0
    accumulation: int = 2
    seed: int = 142
    dtype: str = 'float16'
    clip: float = 1.0
    weight_decay: float = 0.01
    eps: float = 1e-8
    betas: tuple[float, float] = (0.9, 0.999)
    checkpoint_every: int = 8
    max_length: int = 1536
    extra_history: int = 0
    relevance: bool = False
    paired: bool = False
    mode: Mode = 'train'
    limit: int = 96
    decoding: str = 'greedy, stop after im_end, no tool execution'
    precision: str = 'fp32 adapters, fp16 base'
    optimizer: str = 'AdamW constant learning rate'
    targets: tuple[str, ...] = ('q_proj', 'v_proj')
    objective: str = 'mean call token NLL plus extra_choice times first divergent token NLL'
    enable_thinking: bool = False

    @property
    def test(self) -> bool:
        """只有训练方案可以更新权重。"""
        return self.mode != 'train'

    @property
    def source_labels(self) -> tuple[str, ...]:
        """确定每组评估必须提供的来源及顺序。"""
        if self.mode == 'swap':
            return ('seed142', 'seed319')
        return ('fitted',) if self.mode == 'fitted' else ()


@dataclass(frozen=True)
class Record:
    """保存完整输入、工具名首个差异位置及两种动作对应的词元。"""

    key: str
    split: str
    kind: str
    family: str
    target: str
    ids: tuple[int, ...]
    start: int
    decision: int
    post: int
    work: int


@dataclass(frozen=True)
class Trial:
    """关联独立运行目录、模型原件和记录函数。"""

    cfg: Settings
    out: Path
    model: Path
    log: Log
    sources: tuple[AdapterSource, ...] = ()
