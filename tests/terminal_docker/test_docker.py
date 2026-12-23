"""验证主机侧 Docker 命令的地址和构建边界。"""

import subprocess
from pathlib import Path

import pytest

from benchmark.terminal.docker import build
from forum.terminal.result import Success


def test_build_targets_local_docker_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """环境中的 Docker 地址和凭据配置不会进入子进程。"""
    monkeypatch.setenv('DOCKER_HOST', 'tcp://example.invalid:2376')
    monkeypatch.setenv('DOCKER_CONFIG', str(tmp_path / 'config'))
    monkeypatch.setenv('HTTPS_PROXY', 'http://example.invalid:1234')
    seen = False

    def process(args: tuple[str, ...], *, env: dict[str, str], timeout: float, check: bool,
                stdin: int, stdout: int, stderr: int) -> subprocess.CompletedProcess[bytes]:
        """匹配实际进程参数并防止执行 Docker。"""
        nonlocal seen
        seen = True
        assert args[:2] == ('docker', '--config')
        assert Path(args[2]).is_dir() and not any(Path(args[2]).iterdir())
        assert args[3:6] == ('--host', 'unix:///var/run/docker.sock', 'build')
        assert args[-5:] == ('--tag', 'local:test', '--file', str(tmp_path / 'Dockerfile'), str(tmp_path))
        assert env.keys() == {'PATH', 'LC_ALL'}
        assert timeout == 9 and not check
        assert stdin == stdout == stderr == subprocess.DEVNULL
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr('benchmark.terminal.docker.subprocess.run', process)
    assert build(tmp_path, 'local:test', 9) == Success('local:test')
    assert seen
