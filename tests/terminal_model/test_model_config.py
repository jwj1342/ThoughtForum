"""验证配置加载、请求格式和密钥隔离。"""

import json
from pathlib import Path

import pytest

from forum.terminal.behavior import Model
from forum.terminal.result import Failure, Success
from model.terminal import load
from model.terminal.request import request

_BASE = ('base_url = "http://127.0.0.1:8765/v1"\nmodel = "test-model"\n'
         'api_key_env = "TERMINAL_CONFIG_TEST_KEY"\n')


@pytest.mark.parametrize('contents', [
    '',
    'base_url = [',
    _BASE.replace('127.0.0.1', 'user:dummy@127.0.0.1'),
    _BASE.replace('v1"', 'v1?key=dummy"'),
    _BASE.replace('http://', 'file://'),
    _BASE.replace(':8765', ':0'),
    _BASE.replace(':8765', ':87654'),
    _BASE.replace('test-model', '   '),
    _BASE + 'token = "synthetic-config-value"\n',
    _BASE + 'max_tokens = 20\nwindow = 20\n',
    _BASE + 'max_tokens = true\n',
    _BASE + 'temperature = nan\n',
    _BASE + 'timeout = inf\n',
    _BASE + 'reasoning_effort = "unknown"\n',
])
def test_invalid_config(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, contents: str) -> None:
    """拒绝无效设置而不回显文件路径或输入值。"""
    monkeypatch.setenv('TERMINAL_CONFIG_TEST_KEY', 'synthetic-config-key')
    path = tmp_path / 'test-file.toml'
    path.write_text(contents, encoding='utf-8')
    result = load(path)
    assert isinstance(result, Failure)
    assert result.operation == 'model_config'
    assert str(path) not in repr(result)
    assert 'dummy' not in repr(result)
    assert 'synthetic-config-' not in repr(result)


@pytest.mark.parametrize('key', [None, '', ' ', 'synthetic invalid key'])
def test_key_validation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, key: str | None) -> None:
    """已配置的环境变量必须含有效且可用于授权头的值。"""
    path = tmp_path / 'test-file.toml'
    path.write_text(_BASE, encoding='utf-8')
    if key is None:
        monkeypatch.delenv('TERMINAL_CONFIG_TEST_KEY', raising=False)
    else:
        monkeypatch.setenv('TERMINAL_CONFIG_TEST_KEY', key)
    result = load(path)
    assert isinstance(result, Failure)
    assert 'Missing or invalid API key' in result.detail
    assert 'TERMINAL_CONFIG_TEST_KEY' not in repr(result)
    assert 'synthetic invalid key' not in repr(result)


def test_unreadable_config(tmp_path: Path) -> None:
    """无法读取文件时只返回固定诊断。"""
    assert load(tmp_path / 'missing.toml') == Failure('model_config', 'Cannot read model configuration')


def test_original_request_shape() -> None:
    """直接传入公共 Model 时保持指定的 JSON 字段和顺序。"""
    model = Model(name='test-model', temperature=0.7, top_p=0.95, enable_thinking=True,
                  compaction=False, window=32, max_tokens=8)
    result = request(model, (), ())
    assert isinstance(result, Success)
    assert result.value.body == (b'{"model": "test-model", "messages": [], "tools": [], "temperature": 0.7, '
                                 b'"top_p": 0.95, "max_tokens": 8, "chat_template_kwargs": {"enable_thinking": true}}')
    invalid = request(model, ({'content': object()},), ())
    assert invalid == Failure('request', 'Request is not valid JSON')


@pytest.mark.parametrize('render', ['true', 'false'])
def test_standard_reasoning_parameter(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, render: str) -> None:
    """推理强度和渲染预检均不自动添加模板参数。"""
    path = tmp_path / 'test-file.toml'
    path.write_text(_BASE + f'reasoning_effort = "medium"\nrender = {render}\n', encoding='utf-8')
    monkeypatch.setenv('TERMINAL_CONFIG_TEST_KEY', 'synthetic-config-key')
    endpoint = load(path)
    assert isinstance(endpoint, Success)
    result = request(endpoint.value.model, (), ())
    assert isinstance(result, Success)
    body = json.loads(result.value.body)
    assert body['reasoning_effort'] == 'medium'
    assert 'chat_template_kwargs' not in body
