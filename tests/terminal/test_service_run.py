"""从模型配置到评分记录，模拟服务和容器的完整调用过程。"""

import json
from pathlib import Path

import httpx
import pytest

from benchmark.terminal.docker import Reply
from forum.terminal.__main__ import run
from forum.terminal.result import Failure, Result, Success


@pytest.mark.parametrize('fail', [False, True])
def test_configured_service(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fail: bool) -> None:
    """核对实际请求、配置留存、失败清理和密钥隔离。"""
    config = tmp_path / 'model.toml'
    config.write_text('base_url = "https://example.invalid/v1"\nmodel = "sample"\napi_key_env = "FORUM_TEST_KEY"\n')
    monkeypatch.setenv('FORUM_TEST_KEY', 'example-key-value')
    created: set[str] = set()
    removed: set[str] = set()

    async def send(client: httpx.AsyncClient, request: httpx.Request, **options: object) -> httpx.Response:
        """只接受标准生成请求，模拟正常结束或服务中断。"""
        assert request.url.path == '/v1/chat/completions'
        assert request.headers['Authorization'] == 'Bearer example-key-value'
        data = json.loads(request.content)
        assert data['model'] == 'sample' and 'chat_template_kwargs' not in data
        if fail:
            return httpx.Response(503, json={'error': {'message': 'example-key-value'}})
        return httpx.Response(200, json={
            'choices': [{'message': {'content': 'Done.'}, 'finish_reason': 'stop'}],
            'usage': {'prompt_tokens': 12, 'completion_tokens': 2},
        })

    async def docker(args: tuple[str, ...], seconds: float, *, output_limit: int = 8192) -> Result[Reply]:
        """模拟无答案的终端并记录所有创建和清理操作。"""
        if args[0] == 'create':
            created.add(args[2])
        elif args[0] == 'rm':
            removed.add(args[-1])
        output = '0' if '/logs/verifier/reward.txt' in args else ''
        return Success(Reply(0, output, ''))

    monkeypatch.setattr(httpx.AsyncClient, 'send', send)
    monkeypatch.setattr('forum.terminal.runtime.prepare', lambda _: Success('example-image'))
    monkeypatch.setattr('benchmark.terminal.docker.run', docker)
    out = tmp_path / 'results'
    result = run('delivery', 'example', out, None, config, True)
    assert (isinstance(result, Failure) if fail else result == Success(4))
    assert created == removed and len(created) == (4 if fail else 16)
    root = out / 'example--free'
    saved = json.loads((root / 'sacred/record/config.json').read_bytes())
    assert saved['protocol']['model']['enable_thinking'] is None
    assert json.loads((root / 'summary.json').read_bytes())['group_pass'] is (None if fail else False)
    for path in out.rglob('*.json'):
        assert b'example-key-value' not in path.read_bytes()
