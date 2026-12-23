"""将单独的 TOML 文件解析成一次运行所用的提示词。"""

import re
import tomllib
from collections.abc import Mapping
from pathlib import Path
from typing import cast

from forum.terminal.result import Failure, Result, Success, bind, capture

from .catalog import Catalog, slots, snapshot


def _merge(base: Catalog, changes: Mapping[str, object], name: str) -> Result[Catalog]:
    """仅接收已知词条，要求具名参数与默认模板一一对应。"""
    original = dict(base.entries)
    updated: dict[str, str] = {}
    for key, value in changes.items():
        if key not in original or not re.fullmatch('[a-z][a-z0-9_]*', key):
            return Failure('prompt_key', key)
        if not isinstance(value, str):
            return Failure('prompt_text', key)
        if slots(value) != slots(original[key]):
            return Failure('prompt_slots', key)
        updated[key] = value
    return Success(Catalog(name, tuple(sorted((original | updated).items()))))


def parse(base: Catalog, source: str, name: str = 'custom') -> Result[Catalog]:
    """解析可选名称和词条覆盖，拒绝未知参数、缺表及无效 TOML。"""
    parsed = capture('prompt_toml', lambda: tomllib.loads(source), ValueError, RecursionError)
    if isinstance(parsed, Failure):
        return parsed
    data: Mapping[str, object] = parsed.value
    label = data.get('name', name)
    changes = data.get('messages')
    if not isinstance(label, str) or not label.strip() or set(data) - {'messages', 'name'}:
        return Failure('prompt_profile', 'Expected optional name and messages')
    if not isinstance(changes, dict):
        return Failure('prompt_profile', 'Expected [messages]')
    return _merge(base, cast(dict[str, object], changes), label)


def load(base: Catalog, path: Path | None) -> Result[Catalog]:
    """只在选择独立版本时读取一次，后续生成与记录使用同一副本。"""
    if path is None:
        return Success(base)
    text = capture('prompt_file', lambda: path.read_text(encoding='utf8'), OSError, UnicodeError)
    return bind(text, lambda source: parse(base, source, path.stem))


def restore(base: Catalog, saved: Mapping[str, object]) -> Result[Catalog]:
    """从 Sacred 参数恢复完整词条，拒绝缺键、版本不符或内容变化。"""
    name, messages = saved.get('name'), saved.get('messages')
    if type(saved.get('version')) is not int or saved['version'] != 1:
        return Failure('prompt_version', 'Expected version 1')
    if not isinstance(name, str) or not name.strip() or not isinstance(messages, dict):
        return Failure('prompt_record', 'Expected name and messages')
    entries = cast(dict[str, object], messages)
    if entries.keys() != dict(base.entries).keys():
        return Failure('prompt_keys', 'Expected a complete catalog')
    catalog = _merge(base, entries, name)
    if isinstance(catalog, Failure):
        return catalog
    if saved.get('sha256') != snapshot(catalog.value)['sha256']:
        return Failure('prompt_digest', 'Unexpected message digest')
    return catalog
