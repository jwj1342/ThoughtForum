"""逐词元贪心续写，不调用外部工具。"""

from __future__ import annotations

from collections.abc import Callable
from typing import TYPE_CHECKING

from forum.terminal.result import Failure, Result, Success, capture_result

if TYPE_CHECKING:
    from ..adapter import Network


def greedy(
    prompt: tuple[int, ...], stop: int, limit: int, next_token: Callable[[tuple[int, ...]], Result[int]],
) -> Result[tuple[int, ...]]:
    """每轮把真实前缀和已生成词元一起交给模型。"""
    generated: list[int] = []
    for _ in range(limit):
        token = next_token(prompt + tuple(generated))
        if isinstance(token, Failure):
            return token
        generated.append(token.value)
        if token.value == stop:
            break
    return Success(tuple(generated))


def _forward(net: Network, prompt: tuple[int, ...], stop: int, limit: int) -> Result[tuple[int, ...]]:
    """关闭梯度，并只取末尾位置分数最高的词元。"""
    import torch

    def next_token(prefix: tuple[int, ...]) -> Result[int]:
        """从完整的单条前缀计算下一个词元。"""
        ids = torch.tensor((prefix,), dtype=torch.long, device="cpu")
        result = net.logits(ids, keep=1)
        if isinstance(result, Failure):
            return result
        scores = result.value
        if scores.ndim != 3 or scores.shape[:2] != (1, 1) or scores.shape[2] == 0:
            return Failure("decoding.generate", "expected next-token logits with shape [1, 1, vocabulary]")
        return Success(int(scores.argmax(dim=-1).item()))

    with torch.no_grad():
        return greedy(prompt, stop, limit, next_token)


def generate(net: Network, prompt: tuple[int, ...], stop: int, limit: int) -> Result[tuple[int, ...]]:
    """只返回新增词元，保留结束词元；到达上限时返回已有续写。"""
    if not prompt or any(token < 0 for token in prompt) or stop < 0 or limit <= 0:
        return Failure("decoding.generate", "expected a nonempty prompt, nonnegative token ids and a positive limit")
    return capture_result(
        "decoding.generate", lambda: _forward(net, prompt, stop, limit),
        ImportError, RuntimeError, ValueError, TypeError, OverflowError,
    )
