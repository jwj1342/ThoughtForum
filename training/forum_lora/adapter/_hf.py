"""适配 Transformers 文本模型和纯 PyTorch 运算。"""

from collections.abc import Callable
from contextlib import ExitStack
from inspect import unwrap
from threading import RLock
from typing import Protocol, cast
from unittest.mock import patch

import torch
from transformers.models.qwen3_5 import modeling_qwen3_5 as qwen
from transformers.models.qwen3_5.configuration_qwen3_5 import Qwen3_5TextConfig

from ._layout import Layout


class _ConfigFactory(Protocol):
    """限制配置工厂接受的参数类型。"""

    def from_dict(
        self, config_dict: dict[str, object], *, attn_implementation: str, use_cache: bool,
    ) -> Qwen3_5TextConfig:
        """按本地文本配置创建模型设置。"""
        ...


class _Output(Protocol):
    """声明语言模型输出所需的字段。"""

    logits: torch.Tensor


_KERNEL_NAMES = ("causal_conv1d_fn", "causal_conv1d_update", "torch_chunk_gated_delta_rule",
                 "torch_recurrent_gated_delta_rule")
_KERNEL_LOCK = RLock()


def construct(layout: Layout) -> qwen.Qwen3_5ForCausalLM:
    """在不分配实际参数的设备上构造文本模型。"""
    factory = cast(_ConfigFactory, Qwen3_5TextConfig)
    config = factory.from_dict(dict(layout.config), attn_implementation="eager", use_cache=False)
    with torch.device("meta"):
        build = cast(Callable[[Qwen3_5TextConfig], qwen.Qwen3_5ForCausalLM], qwen.Qwen3_5ForCausalLM)
        model = build(config)
    model.use_kernels = False
    return model


def place_rotary(model: qwen.Qwen3_5ForCausalLM, device: torch.device) -> None:
    """重算不在权重文件中的位置编码，保留 float32 精度。"""
    with torch.device("cpu"):
        rotary = qwen.Qwen3_5TextRotaryEmbedding(model.config)
    model.model.rotary_emb = rotary.to(device=device)


class TextForward:
    """运行单条文本序列，只生成需要的词元分数。"""

    def __init__(self, model: qwen.Qwen3_5ForCausalLM, device: torch.device) -> None:
        """保存文本模型与所在显卡。"""
        self._model = model
        self._device = device

    def __call__(self, ids: torch.Tensor, keep: int) -> torch.Tensor:
        """只在当前前向使用参考运算，不使用融合运算或缓存。"""
        with _KERNEL_LOCK, ExitStack() as stack:
            for name in _KERNEL_NAMES:
                reference: object = unwrap(getattr(qwen, name))
                stack.enter_context(patch.object(qwen, name, reference))
            result = cast(_Output, self._model(
                input_ids=ids.to(device=self._device), logits_to_keep=keep,
                use_cache=False, return_dict=True,
            ))
        return result.logits
