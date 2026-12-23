"""检查导入参数，并将模型和设备的错误转换为结果。"""

from math import isfinite
from pathlib import Path

from forum.terminal.result import Failure, Result, capture_result

from ._network import Network


def _load(path: Path, dtype: str, rank: int, alpha: float, last: int, seed: int) -> Result[Network]:
    """仅在加载时导入模型和 PyTorch。"""
    from ._backend import build

    return build(path, dtype, rank, alpha, last, seed)


def load(path: Path, dtype: str, rank: int, alpha: float, last: int, seed: int) -> Result[Network]:
    """从本地权重加载文本模型，并在末尾指定数量的全量注意力层添加适配器。"""
    if dtype not in ("bfloat16", "float16"):
        return Failure("adapter.load", "dtype must be bfloat16 or float16")
    if rank <= 0 or not isfinite(alpha) or alpha <= 0 or alpha / rank == 0:
        return Failure("adapter.load", "rank and alpha must give a positive finite scale")
    if last not in (1, 2, 4, 8) or not 0 <= seed < 2**64:
        return Failure("adapter.load", "invalid full-attention layer count or seed")
    return capture_result(
        "adapter.load", lambda: _load(path, dtype, rank, alpha, last, seed),
        OSError, ImportError, AttributeError, TypeError, ValueError, KeyError, RuntimeError,
    )
