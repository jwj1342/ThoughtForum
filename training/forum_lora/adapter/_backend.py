"""加载原始文本参数，并只在指定的注意力层安装适配器。"""

from pathlib import Path

import torch
from torch import nn
from transformers.models.qwen3_5.modeling_qwen3_5 import Qwen3_5ForCausalLM

from forum.terminal.result import Failure, Result, Success

from . import _layout, _weights
from ._hf import TextForward, construct, place_rotary
from ._lora import Projection
from ._network import Network


def _attach(
    model: Qwen3_5ForCausalLM, device: torch.device,
    rank: int, scale: float, last: int, seed: int,
) -> Result[Network]:
    """仅替换最后指定数量的全量注意力层中的查询和值映射。"""
    types = model.config.layer_types or []
    full = tuple(i for i, kind in enumerate(types) if kind == "full_attention")
    if len(full) < last:
        return Failure("adapter.attach", "checkpoint has too few full-attention layers")
    modules: list[tuple[str, nn.Module, str, nn.Linear]] = []
    for i in full[-last:]:
        prefix = f"model.layers.{i}.self_attn"
        attention = model.get_submodule(prefix)
        for name in ("q_proj", "v_proj"):
            base = attention.get_submodule(name)
            if not isinstance(base, nn.Linear):
                return Failure("adapter.attach", f"expected a linear projection at {prefix}.{name}")
            if rank > min(base.in_features, base.out_features):
                return Failure("adapter.attach", f"adapter rank exceeds the dimensions at {prefix}.{name}")
            modules.append((f"{prefix}.{name}", attention, name, base))
    rng = torch.Generator(device=device).manual_seed(seed)
    projections: list[tuple[str, Projection]] = []
    for key, attention, name, base in modules:
        projection = Projection(base, rank, scale, rng)
        attention.set_submodule(name, projection)
        projections.append((key, projection))
    nn.Module.train(model, False)
    return Success(Network(TextForward(model, device), tuple(projections), scale))


def build(path: Path, dtype: str, rank: int, alpha: float, last: int, seed: int) -> Result[Network]:
    """完整加载文本主干，重算位置编码，然后添加低秩矩阵。"""
    layout = _layout.read(path)
    if isinstance(layout, Failure):
        return layout
    device = torch.device("cuda:0")
    if not torch.cuda.is_available():
        return Failure("adapter.load", "cuda:0 is unavailable")
    precision = torch.bfloat16 if dtype == "bfloat16" else torch.float16
    if precision == torch.bfloat16 and torch.cuda.get_device_capability(device)[0] < 8:
        return Failure("adapter.load", "cuda:0 does not support native bfloat16; use float16")
    model = construct(layout.value)
    tied = model.config.tie_word_embeddings
    weights = _weights.read(path, layout.value.weights, model.state_dict(), device, precision, tied)
    if isinstance(weights, Failure):
        return weights
    model.load_state_dict(weights.value, strict=True, assign=True)
    if tied:
        model.tie_weights()
    place_rotary(model, device)
    for name, tensor in (*model.named_parameters(), *model.named_buffers()):
        if tensor.device != device:
            return Failure("adapter.load", f"model tensor {name} was not initialized on {device}")
    model.requires_grad_(False)
    return _attach(model, device, rank, alpha / rank, last, seed)
