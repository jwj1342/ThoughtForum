"""按分片读取文本参数，并逐个传入目标设备。"""

from itertools import groupby
from pathlib import Path

import torch
from safetensors import SafetensorError

from forum.terminal.result import Failure, Result, Success, capture_result

from ._layout import Weights, verify_names
from ._safetensors import open_cpu


def _read(
    root: Path, weights: tuple[Weights, ...], expected: dict[str, torch.Tensor],
    device: torch.device, dtype: torch.dtype, tied: bool,
) -> Result[dict[str, torch.Tensor]]:
    """读取全部所需权重，拒绝错误形状、类型或缺失项。"""
    valid = verify_names(weights, set(expected), tied)
    if isinstance(valid, Failure):
        return valid
    state: dict[str, torch.Tensor] = {}
    for shard, items in groupby(sorted(weights, key=lambda item: item.shard), key=lambda item: item.shard):
        with open_cpu(root / shard) as source:
            for item in items:
                tensor = source.get_tensor(item.source)
                if tensor.shape != expected[item.target].shape or not tensor.is_floating_point():
                    return Failure("adapter.weights", f"invalid shape or dtype for {item.source}")
                keep_fp32 = item.target.endswith((".linear_attn.A_log", ".linear_attn.norm.weight"))
                state[item.target] = tensor.to(device=device, dtype=torch.float32 if keep_fp32 else dtype)
    if tied:
        embedding = state["model.embed_tokens.weight"]
        head = state.get("lm_head.weight")
        if head is not None and not torch.equal(head, embedding):
            return Failure("adapter.weights", "tied embedding and output weights differ")
        state["lm_head.weight"] = embedding
    return Success(state)


def read(
    root: Path, weights: tuple[Weights, ...], expected: dict[str, torch.Tensor],
    device: torch.device, dtype: torch.dtype, tied: bool,
) -> Result[dict[str, torch.Tensor]]:
    """将权重文件和张量传输的错误转换为结果。"""
    return capture_result(
        "adapter.weights", lambda: _read(root, weights, expected, device, dtype, tied),
        OSError, ValueError, RuntimeError, SafetensorError,
    )
