"""把模型函数调用解释为一个经过参数检查的动作。"""

import json
from dataclasses import dataclass
from typing import cast

from forum.terminal.result import Failure, Result, Success, capture
from model.terminal.response import Call

from ..settings import Protocol, Runtime
from .turn import Turn, allowed


@dataclass(frozen=True)
class Action:
    """保留已验证的文本或页长。"""

    name: str
    text: str = ''
    limit: int = 0


def admit(t: Turn, call: Call, p: Runtime) -> Result[Action]:
    """禁用的工具和格式不符的参数均不执行。"""
    name = call.function.name
    if call.type != 'function' or name not in allowed(t, p):
        reason = 'zero_confidence' if name == 'hand' and t.credit == 0 else 'invalid_action'
        return Failure('expected_probe_tool' if t.probe else reason, name)
    raw: Result[object] = capture('invalid_action', lambda: json.loads(call.function.arguments),
                                  ValueError, RecursionError)
    if isinstance(raw, Failure):
        return raw
    value = raw.value
    if not isinstance(value, dict):
        return Failure('invalid_action', 'Expected an object')
    args = cast(dict[str, object], value)
    if name == 'forum_read':
        if not isinstance(p, Protocol):
            return Failure('invalid_action', name)
        limit = args.get('limit', p.trial.read_default)
        valid_keys = not args or (not t.probe and set(args) == {'limit'})
        if valid_keys and type(limit) is int and 1 <= limit <= p.trial.read_maximum:
            return Success(Action(name, limit=limit))
    elif name == 'wait':
        if not args:
            return Success(Action(name))
    else:
        key = 'content' if name == 'forum_append' else 'command'
        text = args.get(key)
        if set(args) == {key} and isinstance(text, str) and text.strip() and '\x00' not in text:
            encoded = capture('invalid_action', text.encode, UnicodeError)
            if isinstance(encoded, Failure) or len(encoded.value) >= 128000:
                return Failure('invalid_action', name)
            if name != 'forum_append' or len(text) <= 8000:
                return Success(Action(name, text=text))
    return Failure('invalid_action', name)
