"""识别站点文本模板生成的单条完整工具调用。"""

from dataclasses import dataclass

from forum.terminal.result import Failure, Result, Success, capture

_OPEN = "<tool_call>\n<function="
_END = "</function>\n</tool_call><|im_end|>"
_PARAMETER = "<parameter="
_MARKERS = ("<tool_call>", "</tool_call>", "<function=", "</function>", _PARAMETER, "</parameter>",
            "<|im_start|>", "<|im_end|>")


@dataclass(frozen=True)
class Call:
    """保存工具名、必选参数原文与可选的秒数。"""

    name: str
    argument: str
    timeout: int | None


def _parameters(text: str) -> Result[dict[str, str]]:
    """逐个读取参数块，不允许重复名称或混入模板标记。"""
    values: dict[str, str] = {}
    rest = text
    while rest:
        if not rest.startswith(_PARAMETER):
            return Failure("decoding.parse", "expected a parameter tag")
        name, sep, tail = rest.removeprefix(_PARAMETER).partition(">\n")
        value, end, rest = tail.partition("\n</parameter>\n")
        if not sep or not end or name not in ("command", "timeout", "content") or name in values:
            return Failure("decoding.parse", "unknown, repeated, or incomplete parameter")
        if not value.strip() or any(marker in value for marker in _MARKERS):
            return Failure("decoding.parse", "parameter must be nonempty text without template markers")
        values[name] = value
    return Success(values)


def _work(values: dict[str, str]) -> Result[Call]:
    """读取操作文字和可选的正整数等待时间。"""
    command = values.get("command")
    if command is None or "content" in values:
        return Failure("decoding.parse", "work requires command and accepts only optional timeout")
    timeout = values.get("timeout")
    if timeout is None:
        return Success(Call("work", command, None))
    if not timeout.isascii() or not timeout.isdecimal():
        return Failure("decoding.parse", "timeout must be a positive decimal integer")
    seconds = capture("decoding.parse", lambda: int(timeout), ValueError)
    if isinstance(seconds, Failure):
        return seconds
    if seconds.value <= 0:
        return Failure("decoding.parse", "timeout must be a positive decimal integer")
    return Success(Call("work", command, seconds.value))


def parse(text: str) -> Result[Call]:
    """接受有结束词元且前后没有额外内容的单条调用。"""
    if not text.startswith(_OPEN) or not text.endswith(_END):
        return Failure("decoding.parse", "expected exactly one complete tool call ending in <|im_end|>")
    name, sep, body = text.removeprefix(_OPEN).removesuffix(_END).partition(">\n")
    if not sep or name not in ("work", "forum_append"):
        return Failure("decoding.parse", "unknown or incomplete tool name")
    parameters = _parameters(body)
    if isinstance(parameters, Failure):
        return parameters
    if name == "work":
        return _work(parameters.value)
    if set(parameters.value) == {"content"}:
        return Success(Call(name, parameters.value["content"], None))
    return Failure("decoding.parse", "forum_append requires only content")
