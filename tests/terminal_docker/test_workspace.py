"""验证容器独立性、命令结果和失败后的清理。"""

import asyncio
from pathlib import Path

import pytest

from benchmark.terminal import workspace
from benchmark.terminal.docker import Reply
from forum.terminal.result import Failure, Result, Success


class Fake:
    """记录容器命令并提供可配置的退出结果。"""

    def __init__(self, overrides: dict[str, Result[Reply]] | None = None) -> None:
        """保存各操作的替代结果。"""
        self.calls: list[tuple[str, ...]] = []
        self.overrides = overrides or {}

    async def run(self, args: tuple[str, ...], seconds: float, *, output_limit: int = 8192) -> Result[Reply]:
        """只记录命令，不访问 Docker。"""
        self.calls.append(args)
        assert seconds > 0 and output_limit > 0
        return self.overrides.get(args[0], Success(Reply(0, '', '')))


def test_four_independent_offline_containers(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """四个工作区没有共享名称、挂载或预先注入的评分文件。"""
    fake = Fake({'exec': Success(Reply(7, 'stdout', 'stderr'))})
    monkeypatch.setattr('benchmark.terminal.docker.run', fake.run)
    items = [workspace(tmp_path, 'local:test', 10) for _ in range(4)]

    async def run() -> None:
        """逐个检查命令语义并清理全部工作区。"""
        try:
            for item in items:
                assert item.origin.task == tmp_path.name
                assert await item.start() == Success(None)
                result = await item.execute('exit 7', 2.5)
                assert result == Success({'exit_code': 7, 'output': 'stdout\n[stderr]\nstderr'})
                assert await item.snapshot() == Success(())
        finally:
            for item in items:
                assert await item.cleanup() == Success(None)
                assert await item.cleanup() == Success(None)

    asyncio.run(run())
    creates = [args for args in fake.calls if args[0] == 'create']
    names = {args[args.index('--name') + 1] for args in creates}
    assert len(names) == len(creates) == 4
    for args in creates:
        assert args[args.index('--network') + 1] == 'none'
        assert args[args.index('--pull') + 1] == 'never'
        assert args[args.index('--ipc') + 1] == 'private'
        assert not {'--privileged', '--mount', '--volume', '-v'}.intersection(args)
    assert not any(args[0] in ('cp', 'network') for args in fake.calls)
    assert {args[-1] for args in fake.calls if args[:3] == ('rm', '--force', '--volumes')} == names


@pytest.mark.parametrize('phase', ['create', 'start'])
def test_failure_can_be_cleaned(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, phase: str) -> None:
    """创建或启动故障后仍以原名称清理容器，清理失败可重试。"""
    fake = Fake({phase: Failure('docker', 'unavailable'), 'rm': Failure('docker', 'busy')})
    monkeypatch.setattr('benchmark.terminal.docker.run', fake.run)
    item = workspace(tmp_path, 'local:test', 10)

    async def run() -> None:
        """验证失败状态阻止执行且允许重试清理。"""
        assert await item.start() == Failure(phase, 'unavailable')
        assert isinstance(await item.execute('echo hi', 10), Failure)
        assert await item.cleanup() == Failure('cleanup', 'busy')
        del fake.overrides['rm']
        assert await item.cleanup() == Success(None)

    asyncio.run(run())
    assert fake.calls[-1][-1] == fake.calls[-2][-1] == fake.calls[0][2]
