"""调用本机 Docker，限制执行时间和输出大小。"""

import asyncio
import os
import subprocess
from collections.abc import Awaitable
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol

from forum.terminal.result import Failure, Result, Success

_LIMIT = 8192


@dataclass(frozen=True, slots=True)
class Reply:
    """记录 Docker 命令的退出码和两个输出流。"""

    code: int
    stdout: str
    stderr: str


class Run(Protocol):
    """允许工作区换用不依赖 Docker 的测试替身。"""

    def __call__(self, args: tuple[str, ...], seconds: float, *,
                 output_limit: int = _LIMIT) -> Awaitable[Result[Reply]]:
        """将一条容器命令解释为限时操作。"""
        ...


def _argv(config: str, args: tuple[str, ...]) -> tuple[str, ...]:
    """只连接本机套接字，不使用现有 Docker 配置。"""
    return ('docker', '--config', config, '--host', 'unix:///var/run/docker.sock', *args)


def _env() -> dict[str, str]:
    """仅传递查找程序所需的路径和固定语言，不向 Docker 转交凭据或代理。"""
    return {'PATH': os.environ.get('PATH', os.defpath), 'LC_ALL': 'C'}


async def _read(stream: asyncio.StreamReader | None, limit: int = _LIMIT) -> str:
    """读完整个输出流，但只保留有界的首尾文本。"""
    if stream is None:
        return ''
    first, last = bytearray(), bytearray()
    total = 0
    while chunk := await stream.read(_LIMIT):
        total += len(chunk)
        room = limit - len(first)
        first.extend(chunk[:room])
        last.extend(chunk[room:])
        if len(last) > limit:
            del last[:-limit]
    sep = b'\n...[truncated]...\n' if total > 2 * limit else b''
    return (first + sep + last).decode('utf-8', errors='replace')


async def _stop(proc: asyncio.subprocess.Process) -> None:
    """回收超时或被取消的 Docker 客户端。"""
    if proc.returncode is None:
        try:
            proc.kill()
        except ProcessLookupError:
            pass
    # 输出管道可能还有未读取的数据，先排空再等待退出。
    await asyncio.gather(_read(proc.stdout), _read(proc.stderr), proc.wait())


async def run(args: tuple[str, ...], seconds: float, *, output_limit: int = _LIMIT) -> Result[Reply]:
    """运行一条 Docker 命令，区分客户端故障与容器命令退出。"""
    try:
        with TemporaryDirectory() as config:
            proc = await asyncio.create_subprocess_exec(
                *_argv(config, args), env=_env(), stdin=asyncio.subprocess.DEVNULL,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            try:
                async with asyncio.timeout(seconds):
                    stdout, stderr, code = await asyncio.gather(
                        _read(proc.stdout, output_limit), _read(proc.stderr), proc.wait(),
                    )
                return Success(Reply(code, stdout, stderr))
            finally:
                if proc.returncode is None or not all(stream.at_eof() for stream in (proc.stdout, proc.stderr)
                                                     if stream is not None):
                    await _stop(proc)
    except (OSError, TimeoutError, ValueError) as exc:
        return Failure('docker', str(exc) or 'Docker command timed out')


def build(context: Path, image: str, seconds: float) -> Result[str]:
    """以环境目录为唯一构建输入，返回可供四个容器共用的镜像名。"""
    try:
        with TemporaryDirectory() as config:
            args = ('build', '--quiet', '--tag', image, '--file', str(context / 'Dockerfile'), str(context))
            reply = subprocess.run(_argv(config, args), env=_env(), timeout=seconds, check=False,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except (OSError, TimeoutError, subprocess.TimeoutExpired, ValueError) as exc:
        return Failure('build', str(exc) or 'Docker build failed')
    if reply.returncode != 0:
        return Failure('build', f'Docker build exited with {reply.returncode}; check Docker and the task Dockerfile')
    return Success(image)


def checked(reply: Result[Reply], operation: str) -> Result[None]:
    """要求 Docker 管理命令成功并保留错误输出。"""
    if isinstance(reply, Failure):
        return Failure(operation, reply.detail)
    if reply.value.code != 0:
        return Failure(operation, reply.value.stderr.strip() or f'Docker exited with {reply.value.code}')
    return Success(None)
