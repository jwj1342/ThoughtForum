"""生成与当前回合许可相同的工具描述。"""

from forum.terminal.prompts import Catalog
from model.terminal.request import Object

from ..rules.turn import Turn, allowed
from ..settings import Protocol, Runtime
from .prompts import DEFAULT


def schema(name: str, t: Turn, p: Runtime, prompts: Catalog = DEFAULT) -> Object:
    """只接受与该工具有关的参数。"""
    fields: Object = {}
    required: list[str] = []
    if name in ('work', 'hand', 'forum_append'):
        key = 'content' if name == 'forum_append' else 'command'
        fields[key] = {'type': 'string', 'minLength': 1, **({'maxLength': 8000} if key == 'content' else {})}
        required.append(key)
    if name == 'forum_read' and not t.probe and isinstance(p, Protocol):
        fields['limit'] = {'type': 'integer', 'minimum': 1, 'maximum': p.trial.read_maximum,
                           'default': p.trial.read_default}
    params = {'type': 'object', 'properties': fields, 'required': required, 'additionalProperties': False}
    function = {'name': name, 'parameters': params, 'description': prompts.text(f'tool_{name}')}
    return {'type': 'function', 'function': function}


def tools(t: Turn, p: Runtime, prompts: Catalog = DEFAULT) -> tuple[Object, ...]:
    """按声明顺序提供工具。"""
    return tuple(schema(name, t, p, prompts) for name in allowed(t, p))
