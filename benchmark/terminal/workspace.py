"""将单个智能体绑定到独立、断网的 Docker 容器。"""

import asyncio
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal
from uuid import uuid4

from forum.terminal.evidence.evidence import Origin
from forum.terminal.evidence.files import File
from forum.terminal.result import Failure, Result, Success
from forum.terminal.workflow.workspace import Score, Workspace

from . import docker, grading
from .dependencies import Bundle


def _create(name: str, image: str) -> tuple[str, ...]:
    """创建不挂载主机文件、禁止联网且只使用本地镜像的容器。"""
    return ('create', '--name', name, '--pull', 'never', '--network', 'none', '--ipc', 'private', '--init',
            '--no-healthcheck', '--security-opt', 'no-new-privileges', '--cap-drop', 'NET_RAW', '--pids-limit',
            '512', '--entrypoint', '/bin/sleep', image, 'infinity')


@dataclass(slots=True)
class DockerWorkspace:
    """管理单个容器的执行、评分和删除。"""

    task: Path
    image: str
    verifier_seconds: int
    run: docker.Run
    bundle: Bundle | None = None
    name: str = field(default_factory=lambda: f'thoughtforum-tb2-{uuid4().hex}')
    origin: Origin = field(init=False)
    _state: Literal['new', 'creating', 'ready', 'finished', 'closed'] = field(default='new', init=False)
    _lock: asyncio.Lock = field(default_factory=asyncio.Lock, init=False)

    def __post_init__(self) -> None:
        """记录任务、镜像与创建参数，不记录主机路径。"""
        self.origin = Origin(self.task.name, self.image, self.image, 'docker', _create(self.name, self.image), '')

    async def start(self) -> Result[None]:
        """创建并启动容器，即使启动失败也保留清理所需的名称。"""
        async with self._lock:
            if self._state != 'new':
                return Failure('start', 'Workspace was already started or closed')
            if not self.image or self.image.startswith('-') or self.verifier_seconds <= 0:
                return Failure('start', 'Expected a local image and positive verifier timeout')
            self._state = 'creating'
            created = docker.checked(await self.run(_create(self.name, self.image), 30), 'create')
            if isinstance(created, Failure):
                return created
            started = docker.checked(await self.run(('start', self.name), 30), 'start')
            if isinstance(started, Success):
                self._state = 'ready'
            return started

    async def execute(self, command: str, remaining: float) -> Result[dict[str, object]]:
        """运行一条限时命令，将命令自身的退出码交还调用方。"""
        async with self._lock:
            if self._state != 'ready' or not math.isfinite(remaining) or remaining <= 0:
                return Failure('execute', 'Workspace is not ready or time has run out')
            limit = min(300, max(1, int(remaining)))
            result = await self.run(('exec', self.name, '/usr/bin/timeout', '-k', '2s', f'{limit}s',
                                     '/bin/bash', '-lc', command), limit + 5)
            if isinstance(result, Failure):
                self._state = 'finished'
                return Failure('execute', result.detail)
            if result.value.code and result.value.stderr.startswith(('Error response from daemon:',
                                                                     'Cannot connect to the Docker daemon')):
                self._state = 'finished'
                return Failure('execute', result.value.stderr)
            reply = result.value
            output = reply.stdout + (f'\n[stderr]\n{reply.stderr}' if reply.stderr else '')
            if len(output) > 20000:
                output = output[:10000] + '\n...[truncated]...\n' + output[-10000:]
            return Success({'exit_code': reply.code, 'output': output})

    async def snapshot(self) -> Result[tuple[File, ...]]:
        """不向主机提取容器中的解题文件。"""
        return Success(())

    async def grade(self) -> Result[Score]:
        """停止接收解题命令并启动原题评分，每个容器只评分一次。"""
        async with self._lock:
            if self._state != 'ready':
                return Failure('grading', 'Workspace is not ready for grading')
            self._state = 'finished'
            return await grading.grade(self.run, self.task, self.name, self.verifier_seconds, self.bundle)

    async def cleanup(self) -> Result[None]:
        """强制删除自己的容器与匿名卷，删除失败后可以重试。"""
        async with self._lock:
            if self._state in ('new', 'closed'):
                self._state = 'closed'
                return Success(None)
            self._state = 'finished'
            reply = await self.run(('rm', '--force', '--volumes', self.name), 30)
            if isinstance(reply, Success) and reply.value.stderr.strip() == (
                f'Error response from daemon: No such container: {self.name}'
            ):
                reply = Success(docker.Reply(0, '', ''))
            removed = docker.checked(reply, 'cleanup')
            if isinstance(removed, Success):
                self._state = 'closed'
            return removed


def workspace(task: Path, image: str, verifier_seconds: int, bundle: Bundle | None = None) -> Workspace:
    """返回全新的工作区；同一题的四个智能体各调用一次。"""
    return DockerWorkspace(task, image, verifier_seconds, docker.run, bundle)
