"""封装训练接口，保留调用方的梯度开关。"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from forum.terminal.result import Failure, Result, capture

if TYPE_CHECKING:
    import torch

    from ._lora import Projection


class Network:
    """提供末尾词元分数与可单独保存的低秩参数。"""

    def __init__(
        self, forward: Callable[[torch.Tensor, int], torch.Tensor],
        projections: tuple[tuple[str, Projection], ...], scale: float,
    ) -> None:
        """保存模型调用、适配器位置及保存文件所需的缩放比例。"""
        self._forward = forward
        self._projections = projections
        self._scale = scale
        self._named = {
            f"{name}.{suffix}": parameter
            for name, proj in projections
            for suffix, parameter in (("a", proj.a), ("b", proj.b))
        }

    @property
    def parameters(self) -> tuple[torch.nn.Parameter, ...]:
        """返回训练用参数，不包含原始模型参数。"""
        return tuple(self._named.values())

    def logits(self, ids: torch.Tensor, keep: int) -> Result[torch.Tensor]:
        """返回单条序列末尾指定数量的词元分数。"""
        if ids.ndim != 2 or ids.shape[0] != 1 or not 0 < keep <= ids.shape[1]:
            return Failure("adapter.logits", "expected [1, sequence] ids and 1 <= keep <= sequence")
        return capture("adapter.logits", lambda: self._forward(ids, keep), RuntimeError, ValueError, TypeError)

    def _enable(self, enabled: bool) -> None:
        """统一切换各适配器的计算分支。"""
        for _, projection in self._projections:
            projection.enabled = enabled

    def set_enabled(self, enabled: bool) -> Result[None]:
        """启用或暂时绕过低秩适配器，不改动参数。"""
        return capture("adapter.enable", lambda: self._enable(enabled), RuntimeError, TypeError)

    def save(self, path: Path) -> Result[None]:
        """只把低秩参数写入 safetensors 文件。"""
        from ._storage import save

        return save(path, self._named, self._scale)

    def restore(self, path: Path) -> Result[None]:
        """原位恢复低秩参数，保留优化器引用。"""
        from ._storage import restore

        return restore(path, self._named, self._scale)
