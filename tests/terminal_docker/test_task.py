"""检查构建只接收任务的环境目录。"""

from pathlib import Path

import pytest

from benchmark.terminal import prepare
from forum.terminal.result import Failure, Result, Success


def test_build_context_and_timeout(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """确认只将环境目录与配置时限传给 Docker 构建命令。"""
    environment = tmp_path / 'environment'
    environment.mkdir()
    (environment / 'Dockerfile').write_text('FROM scratch\n', encoding='utf8')
    (tmp_path / 'instruction.md').write_text('写入答案。\n', encoding='utf8')
    (tmp_path / 'task.toml').write_text('[environment]\nbuild_timeout_sec = 15.0\n', encoding='utf8')
    tests = tmp_path / 'tests'
    tests.mkdir()
    (tests / 'test.sh').write_text('exit 7\n', encoding='utf8')
    calls: list[tuple[Path, str, float]] = []

    def build(context: Path, image: str, seconds: float) -> Result[str]:
        """记录构建请求，不在测试中运行 Docker。"""
        calls.append((context, image, seconds))
        return Success(image)

    monkeypatch.setattr('benchmark.terminal.task.build', build)
    result = prepare(tmp_path)
    assert isinstance(result, Success) and result.value.startswith('thoughtforum-tb2:')
    assert calls == [(environment, result.value, 15.0)]


def test_missing_or_invalid_task(tmp_path: Path) -> None:
    """题面缺失或 TOML 无效时，构建之前就返回失败。"""
    result = prepare(tmp_path)
    assert isinstance(result, Failure) and result.operation == 'task'
    (tmp_path / 'instruction.md').write_text('写入答案。\n', encoding='utf8')
    (tmp_path / 'task.toml').write_text('[bad config', encoding='utf8')
    result = prepare(tmp_path)
    assert isinstance(result, Failure) and result.operation == 'task'
