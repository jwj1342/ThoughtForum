"""按两份题单选择实验，核对题面、环境和原始评分文件。"""

import csv
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path

from .result import Failure, Result, Success, capture_result

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / 'experiments/terminal'
ARMS = {'strategy': ('G0', 'G1', 'G2', 'G3'), 'delivery': ('free', 'A', 'C', 'D')}
REVISION = '2fd12b88aafdd04a52c298e3940bcb189f9766d6'


@dataclass(frozen=True)
class Task:
    """一个任务在同一套实验中按指定顺序运行四个条件。"""

    name: str
    arms: tuple[str, ...]
    seconds: int
    digest: str


def _tasks(suite: str, name: str) -> Result[tuple[Task, ...]]:
    """读取并检查四条件的排列，避免误把拼写错误当作全量请求。"""
    arms = ARMS[suite]
    if name == 'example':
        return Success((Task(name, arms, 30, ''),))
    with (CONFIG / f'{suite}.csv').open(encoding='utf8', newline='') as stream:
        rows = tuple(Task(r['task'], tuple(r['order'].split()), int(r['verifier_seconds']), r['sha256'])
                     for r in csv.DictReader(stream, strict=True))
    if not rows or len({t.name for t in rows}) != len(rows):
        return Failure('plan', 'Empty or duplicate task list')
    for t in rows:
        if sorted(t.arms) != sorted(arms) or t.seconds <= 0 or not re.fullmatch(r'[a-z0-9-]+', t.name):
            return Failure('plan', t.name)
    chosen = tuple(t for t in rows if name == 'all' or t.name == name)
    return Success(chosen) if chosen else Failure('task', f'Unknown {suite} task: {name}')


def tasks(suite: str, name: str) -> Result[tuple[Task, ...]]:
    """将任务名、读取或表格格式问题作为可报告的结果。"""
    return capture_result('plan', lambda: _tasks(suite, name), KeyError, OSError, ValueError, TypeError, csv.Error)


def _instruction(task: Task, folder: Path) -> Result[str]:
    """只接受完整、没有附加文件的指定版本输入，拒绝链接。"""
    if folder.is_symlink() or not folder.is_dir() or folder.name != task.name:
        return Failure('task', f'Expected a task directory for {task.name}')
    source = folder / 'instruction.md'
    if task.digest:
        pending = [source, folder / 'task.toml', folder / 'environment', folder / 'tests']
        files: list[tuple[str, Path]] = []
        while pending:
            p = pending.pop()
            if p.is_symlink():
                return Failure('task', f'Symbolic link: {p.name}')
            if p.is_dir():
                pending.extend(p.iterdir())
            elif p.is_file():
                files.append((p.relative_to(folder.parent).as_posix(), p))
            else:
                return Failure('task', f'Missing or unsupported input: {p.name}')
        digest = hashlib.sha256()
        for name, p in sorted(files):
            with p.open('rb') as stream:
                digest.update(name.encode() + b'\0' + hashlib.file_digest(stream, 'sha256').digest())
        if digest.hexdigest() != task.digest:
            return Failure('task', f'{task.name}: expected unmodified task files from {REVISION}')
    return Success(source.read_bytes().decode('utf8'))


def instruction(task: Task, folder: Path) -> Result[str]:
    """返回与题单摘要相符的完整题面。"""
    return capture_result('task', lambda: _instruction(task, folder), OSError, ValueError)
