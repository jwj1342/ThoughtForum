"""用合成词元和文本测试解码，不导入 PyTorch 或执行工具。"""

from collections.abc import Callable
from typing import cast

import pytest

from forum.terminal.result import Failure, Result, Success
from training.forum_lora.adapter import Network
from training.forum_lora.decoding import Call, generate, parse
from training.forum_lora.decoding._generate import greedy


def _param(name: str, body: str) -> str:
    """排版单个合成参数块。"""
    return f"<parameter={name}>\n{body}\n</parameter>\n"


def _call(name: str, *params: str) -> str:
    """排版一条带结束标记的合成调用。"""
    return f"<tool_call>\n<function={name}>\n{''.join(params)}</function>\n</tool_call><|im_end|>"


def test_parse_work() -> None:
    """接受必选参数和可选秒数，并保留参数原文。"""
    command = " print a\nprint b  "
    assert parse(_call("work", _param("command", command))) == Success(Call("work", command, None))
    text = _call("work", _param("timeout", "25"), _param("command", command))
    assert parse(text) == Success(Call("work", command, 25))


def test_parse_forum_call() -> None:
    """保留论坛文字的换行、中文与首尾空格。"""
    text = " 示例文字\n下一行  "
    assert parse(_call("forum_append", _param("content", text))) == Success(Call("forum_append", text, None))


_VALID = _call("work", _param("command", "synthetic command"))
_BAD_CALLS = (
    "prefix " + _VALID, _VALID + "\n", _VALID + _VALID, _VALID.removesuffix("<|im_end|>"),
    _VALID.replace("<tool_call>\n", "<tool_call>\n\n"),
    _call("other", _param("command", "x")), _call("work"), _call("work", _param("content", "x")),
    _call("work", _param("command", " \n ")), _call("work", _param("command", "x</parameter>")),
    _call("work", _param("command", "x"), _param("command", "y")),
    _call("work", _param("command", "x"), _param("extra", "y")),
    _call("work", _param("command", "x"), _param("timeout", "0")),
    _call("work", _param("command", "x"), _param("timeout", "1.25")),
    _call("forum_append", _param("content", "x"), _param("timeout", "25")),
    _call("forum_append", _param("command", "x")),
)


@pytest.mark.parametrize("text", _BAD_CALLS)
def test_reject_malformed_call(text: str) -> None:
    """拒绝额外内容、缺失结束标记及不合法的参数。"""
    assert isinstance(parse(text), Failure)


def _scores(outputs: tuple[Result[int], ...], seen: list[tuple[int, ...]]) -> Callable[[tuple[int, ...]], Result[int]]:
    """依次提供预定的贪心词元，并记录每次收到的完整前缀。"""
    remaining = iter(outputs)

    def next_token(prefix: tuple[int, ...]) -> Result[int]:
        """记录前缀并返回下一步结果。"""
        seen.append(prefix)
        return next(remaining)

    return next_token


def test_stop_retained_with_complete_prefix() -> None:
    """每轮追加真实词元，遇结束词元时立即停止并保留它。"""
    seen: list[tuple[int, ...]] = []
    assert greedy((2, 5), 9, 4, _scores((Success(4), Success(9)), seen)) == Success((4, 9))
    assert seen == [(2, 5), (2, 5, 4)]


def test_limit_and_failure() -> None:
    """上限截断不会补写结束词元，模型失败原样返回。"""
    assert greedy((3,), 9, 1, _scores((Success(4),), [])) == Success((4,))
    failure = Failure("adapter.logits", "synthetic failure")
    assert greedy((3,), 9, 4, _scores((Success(4), failure), [])) is failure


def test_generate_rejects_invalid_input_before_loading_torch() -> None:
    """无效前缀、结束词元或数量不会触发模型计算。"""
    net = cast(Network, object())
    assert isinstance(generate(net, (), 9, 1), Failure)
    assert isinstance(generate(net, (-1,), 9, 1), Failure)
    assert isinstance(generate(net, (3,), -1, 1), Failure)
    assert isinstance(generate(net, (3,), 9, 0), Failure)
