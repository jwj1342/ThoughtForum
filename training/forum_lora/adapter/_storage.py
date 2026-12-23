"""只保存和恢复适配器矩阵。"""

import os
from collections.abc import Mapping
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Protocol, cast

import torch
from safetensors import SafetensorError
from safetensors import torch as tensor_io

from forum.terminal.result import Failure, Result, Success, capture, capture_result

from ._safetensors import open_cpu


class _TensorWriter(Protocol):
    """声明按字符串路径保存 PyTorch 张量的接口。"""

    def save_file(self, tensors: dict[str, torch.Tensor], filename: str, metadata: dict[str, str]) -> None:
        """保存张量和格式说明。"""
        ...


def _write(path: Path, parameters: Mapping[str, torch.nn.Parameter], scale: float) -> None:
    """在目标旁写入临时文件，完整保存后再替换目标文件。"""
    data = {name: param.detach().to("cpu", copy=True).contiguous() for name, param in parameters.items()}
    with NamedTemporaryFile(dir=path.parent, prefix=".adapter-", delete=False) as tmp:
        pending = Path(tmp.name)
    try:
        cast(_TensorWriter, tensor_io).save_file(data, str(pending), {"probe_lora": "1", "scale": scale.hex()})
        os.replace(pending, path)
    finally:
        pending.unlink(missing_ok=True)


def save(path: Path, parameters: Mapping[str, torch.nn.Parameter], scale: float) -> Result[None]:
    """把保存时的文件和张量错误转换为结果。"""
    return capture(
        "adapter.save", lambda: _write(path, parameters, scale),
        OSError, RuntimeError, ValueError, SafetensorError,
    )


def _restore(path: Path, parameters: Mapping[str, torch.nn.Parameter], scale: float) -> Result[None]:
    """先核对所有参数与缩放比例，再原位更新矩阵。"""
    with open_cpu(path) as reader:
        metadata = reader.metadata() or {}
        if metadata.get("probe_lora") != "1" or metadata.get("scale") != scale.hex():
            return Failure("adapter.restore", "adapter format or scale differs")
        if set(reader.keys()) != set(parameters):
            return Failure("adapter.restore", "adapter parameter names differ")
        source = {name: reader.get_tensor(name) for name in parameters}
    for name, parameter in parameters.items():
        if source[name].shape != parameter.shape or source[name].dtype != torch.float32:
            return Failure("adapter.restore", f"invalid shape or dtype for {name}")
    moved = {name: tensor.to(device=parameters[name].device) for name, tensor in source.items()}
    with torch.no_grad():
        for name, parameter in parameters.items():
            parameter.copy_(moved[name])
    return Success(None)


def restore(path: Path, parameters: Mapping[str, torch.nn.Parameter], scale: float) -> Result[None]:
    """把恢复时的文件和张量错误转换为结果。"""
    return capture_result(
        "adapter.restore", lambda: _restore(path, parameters, scale),
        OSError, RuntimeError, ValueError, SafetensorError,
    )
