"""把执行、评分、失败留证和清理连接到同一个工作区。"""

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from forum.terminal.evidence.evidence import Incident, Origin, redact, save
from forum.terminal.evidence.files import File
from forum.terminal.result import Failure, Result, Success
from model.terminal.request import Object


@dataclass(frozen=True)
class Score:
    """只接受原评分器返回的结果。"""

    passed: bool
    output: str


class Workspace(Protocol):
    """允许离线替身与隔离终端使用相同的调用顺序。"""

    @property
    def origin(self) -> Origin:
        """给出当前任务和执行环境。"""
        ...

    async def start(self) -> Result[None]:
        """创建隔离执行环境。"""
        ...

    async def execute(self, command: str, remaining: float) -> Result[Object]:
        """运行一条已获准命令。"""
        ...

    async def snapshot(self) -> Result[tuple[File, ...]]:
        """在评分改变工作区前保存候选。"""
        ...

    async def grade(self) -> Result[Score]:
        """按原题规定时限评分。"""
        ...

    async def cleanup(self) -> Result[None]:
        """仅清理本次创建的资源。"""
        ...


@dataclass(frozen=True)
class Verdict:
    """区分得分、留证状态与清理问题。"""

    score: bool | None
    output: str
    error: str
    evidence_error: str
    cleanup_error: str


def problem(value: Result[object]) -> str:
    """保留操作名称和错误详情。"""
    return redact(f'{value.operation} {value.detail}') if isinstance(value, Failure) else ''


async def finish(ws: Workspace, out: Path, stop: str, error: Failure | None, started: bool) -> Verdict:
    """先取候选再评分，失败时先写诊断再释放工作区。"""
    files: Result[tuple[File, ...]] = Failure('workspace', 'Not started')
    grade: Result[Score] = error or Failure('no_grade', stop)
    saved: Result[None] = Success(None)
    try:
        if started:
            files = await ws.snapshot()
            if error is None:
                grade = await ws.grade()
        score = grade.value.passed if isinstance(grade, Success) else None
        output = grade.value.output if isinstance(grade, Success) else ''
        if score is not True:
            saved = save(out, Incident(ws.origin, stop, problem(grade), output, files))
    except (ValueError, OSError, RuntimeError) as exc:
        grade = Failure('workspace', str(exc))
        score, output = None, ''
        saved = save(out, Incident(ws.origin, 'workspace', problem(grade), output, files))
    except asyncio.CancelledError:
        grade = Failure('canceled', 'Canceled during evidence collection or grading')
        score, output = None, ''
        saved = save(out, Incident(ws.origin, 'canceled', problem(grade), output, files))
    finally:
        try:
            cleanup = await ws.cleanup()
        except (ValueError, OSError, RuntimeError) as exc:
            cleanup = Failure('cleanup', str(exc))
    evidence = '; '.join(filter(None, (problem(saved), ws.origin.baseline_error)))
    return Verdict(score, output, problem(grade), evidence, problem(cleanup))
