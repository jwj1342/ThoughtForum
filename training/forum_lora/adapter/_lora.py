"""给指定的线性映射增加可绕过的低秩分支。"""

from typing import cast

import torch
from torch import nn
from torch.nn import functional


class Projection(nn.Module):
    """在原映射结果上叠加两个小矩阵计算的修正值。"""

    def __init__(self, base: nn.Linear, rank: int, scale: float, rng: torch.Generator) -> None:
        """使用独立随机数初始化第一个矩阵，第二个矩阵从全零开始。"""
        cast(type[object], nn.Module).__init__(self)
        self.base: nn.Linear = base
        self.scale: float = scale
        self.enabled: bool = True
        device = base.weight.device
        a = torch.empty((rank, base.in_features), dtype=torch.float32, device=device)
        nn.init.kaiming_uniform_(a, a=5**0.5, generator=rng)
        self.a: nn.Parameter = nn.Parameter(a)
        self.b: nn.Parameter = nn.Parameter(
            torch.zeros((base.out_features, rank), dtype=torch.float32, device=device)
        )

    def forward(self, hidden: torch.Tensor) -> torch.Tensor:
        """以 float32 计算修正值，再转换到原映射的输出精度。"""
        original = functional.linear(hidden, self.base.weight, self.base.bias)
        if not self.enabled:
            return original
        with torch.autocast(device_type=hidden.device.type, enabled=False):
            low_rank = functional.linear(hidden.to(torch.float32), self.a)
            delta = functional.linear(low_rank, self.b) * self.scale
        return original + delta.to(original.dtype)
