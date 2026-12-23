"""检查单张 CUDA 显卡、低精度反向传播和本地模型依赖。"""

import json
import subprocess
from importlib import import_module
from importlib.metadata import version
from pathlib import Path
from typing import Protocol, cast

from forum.terminal.result import Failure, Result, Success, capture, capture_result

from .learning.schema import Log, Row


class _Scalar(Protocol):
    """声明标量反向传播所需的接口。"""

    def backward(self) -> None:
        """将梯度传播回矩阵。"""
        ...


def _measure(out: Path, log: Log) -> Result[Row]:
    """测量设备与矩阵梯度，并核对模型类能否导入。"""
    import torch

    if not torch.cuda.is_available():
        return Failure('device', 'cuda:0 is unavailable')
    info = subprocess.check_output(['nvidia-smi', '--query-gpu=name,memory.total,driver_version',
                                    '--format=csv,noheader'], text=True)
    (out / 'gpu.txt').write_text(info, encoding='utf-8')
    x = torch.ones((8, 8), device='cuda:0', dtype=torch.float16, requires_grad=True)
    cast(_Scalar, (x @ x).sum()).backward()
    grad = x.grad
    if grad is None or float(grad[0, 0]) != 16:
        return Failure('device', 'unexpected gradient for the matrix product')
    module = import_module('transformers.models.qwen3_5.modeling_qwen3_5')
    result: Row = {
        'device': torch.cuda.get_device_name(), 'capacity': torch.cuda.mem_get_info(0)[1],
        'torch': version('torch'), 'cuda': str(import_module('torch.version').cuda),
        'gradient': float(grad[0, 0]), 'model': module.Qwen3_5ForCausalLM.__name__,
        'tensorboard': version('tensorboard'),
    }
    log('device/gradient', float(grad[0, 0]), 0)
    (out / 'summary.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    return Success(result)


def _check(out: Path) -> Result[Row]:
    """在首次读取显卡前写入检查参数。"""
    from .recording import run

    created = capture('output', lambda: out.mkdir(parents=True), OSError)
    if isinstance(created, Failure):
        return created
    return run(out, {'dtype': 'float16', 'size': 8, 'operation': 'ones matmul sum backward'},
               lambda log: _measure(out, log))


def check(out: Path) -> Result[Row]:
    """将检查所需的文件和第三方操作错误转换为失败。"""
    return capture_result('device', lambda: _check(out), ImportError, OSError, RuntimeError, subprocess.SubprocessError)
