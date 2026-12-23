"""声明 safetensors 的 PyTorch 读取接口。"""

from collections.abc import Callable
from pathlib import Path
from types import TracebackType
from typing import Protocol, Self, cast

import torch
from safetensors import safe_open


class TensorReader(Protocol):
    """把 safetensors 的通用读取接口限制为 PyTorch 张量。"""

    def __enter__(self) -> Self:
        """打开文件。"""
        ...

    def __exit__(
        self, kind: type[BaseException] | None, error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        """关闭文件。"""
        ...

    def keys(self) -> list[str]:
        """列出张量名称。"""
        ...

    def metadata(self) -> dict[str, str] | None:
        """读取格式说明。"""
        ...

    def get_tensor(self, name: str) -> torch.Tensor:
        """读取指定的张量。"""
        ...


def open_cpu(path: Path) -> TensorReader:
    """以 PyTorch 格式读取映射到 CPU 的权重文件。"""
    return cast(Callable[[str, str, str], TensorReader], safe_open)(str(path), "pt", "cpu")
