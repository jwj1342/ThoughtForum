"""检查合成语料的工具格式、任务域切分和对照结构。"""

import json
from collections import Counter
from dataclasses import FrozenInstanceError
from typing import Literal, cast

import pytest

from training.forum_lora.corpus import samples


def _fields(item: object) -> dict[str, object]:
    """检查字典与字符串键，保留后续逐项核对的字段。"""
    assert isinstance(item, dict)
    result = cast(dict[object, object], item)
    assert all(isinstance(key, str) for key in result)
    return cast(dict[str, object], item)


def _call(message: dict[str, object]) -> tuple[str, str, str, str]:
    """提取恰好一次工具调用及其单个字符串参数。"""
    assert message['role'] == 'assistant' and message['content'] == ''
    calls = message['tool_calls']
    assert isinstance(calls, list)
    item, = cast(list[object], calls)
    call = _fields(item)
    assert call['type'] == 'function'
    function = _fields(call['function'])
    (key, value), = _fields(function['arguments']).items()
    call_id, name = call['id'], function['name']
    assert isinstance(call_id, str) and isinstance(name, str) and isinstance(value, str)
    assert key in ('command', 'content')
    return call_id, name, key, value


def test_probe_corpus_splits() -> None:
    """核对各切分的规模、类别平衡、任务域隔离与编号。"""
    rows = samples()
    assert samples() == rows
    assert len({row.key for row in rows}) == len(rows)
    assert Counter(row.split for row in rows) == {'train': 32, 'dev': 8, 'test': 8}
    assert len({row.family for row in rows}) == 12
    splits: tuple[Literal['train', 'dev', 'test'], ...] = ('train', 'dev', 'test')
    for split in splits:
        members = tuple(row for row in rows if row.split == split)
        assert {row.kind for row in members} == {'ask', 'share', 'reply', 'work'}
        assert Counter(row.target for row in members) == {'work': len(members) // 2, 'forum_append': len(members) // 2}
        assert {row.family for row in members}.isdisjoint(row.family for row in rows if row.split != split)


def test_probe_corpus_targets() -> None:
    """检查消息、工具参数、目标长度预警及内容未提前出现。"""
    rows = samples()
    tools = rows[0].tools
    for row in rows:
        messages = row.messages
        assert tuple(msg.get('role') for msg in messages) == ('system', 'user', 'assistant', 'tool', 'assistant')
        assert row.tools == tools
        prior_id, prior, prior_param, _ = _call(messages[2])
        call_id, name, param, value = _call(messages[-1])
        assert (prior, prior_param) == ('work', 'command')
        assert prior_id != call_id and messages[3].get('tool_call_id') == prior_id
        assert messages[3].get('name') == prior
        assert name == row.target
        assert (name, param) in {('work', 'command'), ('forum_append', 'content')}
        assert 0 < len(value) <= 110  # 字符上限仅用于快速预警，不替代实际词元检查。
        assert '\n' not in value and '<tool_call>' not in value
        prefix = json.dumps(messages[:-1], ensure_ascii=False)
        assert 'forum_append' not in prefix and value not in prefix and row.key not in prefix


def test_probe_corpus_contrast_pairs() -> None:
    """要求相反标签的样本只在终端反馈处分开。"""
    rows = samples()
    groups = {row.key.rsplit('.', 1)[0] for row in rows}
    assert len(groups) == len(rows) // 2
    for key in groups:
        left, right = tuple(row for row in rows if row.key.rsplit('.', 1)[0] == key)
        assert (left.split, left.family) == (right.split, right.family)
        assert left.messages[:3] == right.messages[:3]
        assert left.messages[3] != right.messages[3]
        assert {left.target, right.target} == {'work', 'forum_append'}


def test_probe_corpus_immutable() -> None:
    """运行方改写导出的字典时不会改变原记录。"""
    row = samples()[0]
    field = 'kind'
    with pytest.raises(FrozenInstanceError):
        setattr(row, field, 'work')
    messages = row.messages
    tools = row.tools
    messages[-1].clear()
    tools[0].clear()
    assert row.messages[-1] and row.tools[0]


def test_probe_corpus_tool_definitions() -> None:
    """核对终端参数默认值和论坛必填文本与正式工具一致。"""
    work, forum = samples()[0].tools
    match work, forum:
        case (
            {'type': 'function', 'function': {'name': 'work', 'parameters': {
                'type': 'object', 'required': ['command'], 'properties': {
                    'command': {'type': 'string'}, 'timeout': {'type': 'integer', 'default': 300},
                }, 'additionalProperties': False,
            }}},
            {'type': 'function', 'function': {'name': 'forum_append', 'parameters': {
                'type': 'object', 'required': ['content'],
                'properties': {'content': {'type': 'string'}}, 'additionalProperties': False,
            }}},
        ):
            for tool, expected in ((work, {'command', 'timeout'}), (forum, {'content'})):
                spec = _fields(_fields(tool['function'])['parameters'])
                assert set(_fields(spec['properties'])) == expected
        case _:
            pytest.fail('Unexpected corpus tool schema')
