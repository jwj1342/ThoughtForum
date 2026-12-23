"""用只读词条保存单次运行的完整提示词。"""

import hashlib
import json
import re
from collections.abc import Mapping
from dataclasses import dataclass

from forum.terminal.result import Failure, Result, Success

_SLOT = re.compile(r'\{([a-zA-Z_][a-zA-Z_0-9]*)\}')


def slots(text: str) -> tuple[str, ...]:
    """列出模板中的具名参数及其出现次数，保留 JSON 中的普通花括号。"""
    return tuple(sorted(m.group(1) for m in _SLOT.finditer(text)))


@dataclass(frozen=True, slots=True)
class Catalog:
    """按名称排序的模板副本，可随一次实验独立传递。"""

    name: str
    entries: tuple[tuple[str, str], ...]

    def text(self, key: str, /, **values: object) -> str:
        """在程序内固定的键和参数位置替换一次，插入的文本保持原样。"""
        template = dict(self.entries)[key]
        return _SLOT.sub(lambda match: str(values[match.group(1)]), template)

    def render(self, key: str, /, **values: object) -> Result[str]:
        """检查外部传来的词条和参数集合，缺项与多余项返回失败。"""
        template = dict(self.entries).get(key)
        if template is None:
            return Failure('prompt_key', key)
        if set(slots(template)) != values.keys():
            return Failure('prompt_arguments', key)
        return Success(self.text(key, **values))


def defaults(entries: Mapping[str, str]) -> Catalog:
    """从实验定义复制默认词条，不保留对原字典的引用。"""
    return Catalog('default', tuple(sorted(entries.items())))


def snapshot(catalog: Catalog) -> dict[str, object]:
    """生成 Sacred 可保存的全文与内容摘要，名称变更不影响文本身份。"""
    messages = dict(catalog.entries)
    wire = json.dumps(messages, sort_keys=True, ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return {'version': 1, 'name': catalog.name, 'messages': messages, 'sha256': hashlib.sha256(wire).hexdigest()}
