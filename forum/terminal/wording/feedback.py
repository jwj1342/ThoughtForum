"""为拒绝回执补充可选说明，保留固定的错误代码。"""

from forum.terminal.prompts import Catalog
from model.terminal.request import Object

_KEYS = {
    'invalid_action': 'error_invalid_action',
    'zero_confidence': 'error_zero_confidence',
    'expected_probe_tool': 'error_expected_probe_tool',
    'turn_boundary': 'error_turn_boundary',
    'wait_unavailable': 'error_wait_unavailable',
}


def explain(payload: Object, catalog: Catalog) -> Object:
    """只在模型回执中增加选定的说明，不替换代码或透出内部异常。"""
    code = payload.get('error')
    if not isinstance(code, str):
        return payload
    text = catalog.text(_KEYS.get(code, 'error_other'))
    return {**payload, 'message': text} if text else payload
