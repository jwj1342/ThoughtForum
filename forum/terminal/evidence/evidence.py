"""清理前写入独立的镜像、诊断及候选清单。"""

import json
import re
from dataclasses import asdict, dataclass, replace
from functools import partial
from pathlib import Path

from forum.terminal.result import Failure, Result, Success, capture, capture_result

from .files import File, valid


@dataclass(frozen=True)
class Origin:
    """记录题目与评分环境的身份和实际启动信息。"""

    task: str
    image: str
    verifier: str
    source: str
    argv: tuple[str, ...]
    log: str
    receipt: str = ''
    baseline: tuple[dict[str, str | int | None], ...] = ()
    baseline_error: str = ''


@dataclass(frozen=True)
class Incident:
    """记录失败阶段、原始评分输出及其工作区副本。"""

    origin: Origin
    stage: str
    detail: str
    grading: str
    files: Result[tuple[File, ...]]


def redact(text: str) -> str:
    """移除诊断中的认证字段。"""
    return re.sub(r'(?i)(token|password|authorization)\s*[:=].*', '[redacted]', text)


def sanitized(origin: Origin) -> Origin:
    """原始轨迹和恢复清单使用同一份简短诊断。"""
    return replace(origin, log=redact(origin.log)[-8192:], baseline_error=redact(origin.baseline_error))


def _write(base: Path, files: tuple[File, ...]) -> None:
    """在新目录中按白名单创建副本，每个目标只写一次。"""
    base.mkdir(mode=0o700, exist_ok=False)
    for item in files:
        if item.data is not None:
            target = base / item.path
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with target.open('xb') as stream:
                stream.write(item.data)


def _save(path: Path, problem: Incident) -> Result[None]:
    """即使收集交件失败，也保留失败阶段和原因。"""
    path.mkdir(mode=0o700, exist_ok=False)
    origin = sanitized(problem.origin)
    data = problem.files
    files = data.value if isinstance(data, Success) else ()
    if any(not valid(f.path) for f in files):
        data = Failure('candidate_path', 'Invalid path in candidate set')
        files = ()
    saved = capture('candidate_write', partial(_write, path / 'files', files), OSError, ValueError)
    issue = data if isinstance(data, Failure) else saved
    error = asdict(issue) if isinstance(issue, Failure) else None
    manifest = {'origin': asdict(origin), 'stage': problem.stage,
                'detail': redact(problem.detail), 'grading': problem.grading, 'missing': error,
                'changes': [f.summary() for f in files]}
    with (path / 'manifest.json').open('x', encoding='utf8') as stream:
        json.dump(manifest, stream, ensure_ascii=True, sort_keys=True)
    return issue if isinstance(issue, Failure) else Success(None)


def save(path: Path, problem: Incident) -> Result[None]:
    """按独占路径保存证据，写入错误不覆盖原评分。"""
    return capture_result('evidence', lambda: _save(path, problem), OSError, TypeError, ValueError)
