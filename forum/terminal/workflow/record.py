"""每次四终端运行独占一个目录，区分评分失败和有效零分。"""

import asyncio
import hashlib
from pathlib import Path

from forum.terminal import tracking
from forum.terminal.prompts import snapshot
from forum.terminal.result import Failure, Result, Success, capture, capture_result
from model.terminal.request import Object

from .actor import Case
from .group import Group, run
from .workspace import Workspace


def complete(group: Group) -> bool:
    """四个成员都取得评分并完成清理才算运行完整。"""
    return len(group.attempts) == 4 and all(
        a.verdict.score is not None and not (a.verdict.error or a.verdict.cleanup_error or a.verdict.evidence_error)
        for a in group.attempts
    )


def _outcome(outcome: Result[Group]) -> Result[Object]:
    """结果文件中保留各条轨迹的评分和小组结论，缺分时附具体原因。"""
    if isinstance(outcome, Failure):
        return outcome
    group = outcome.value
    if not complete(group):
        issues = [
            f'{a.turn.actor}: {a.verdict.error or a.verdict.cleanup_error or a.verdict.evidence_error}'
            for a in group.attempts
            if a.verdict.score is None or a.verdict.cleanup_error or a.verdict.evidence_error
        ]
        return Failure('incomplete', '; '.join(issues) or 'See summary.json')
    return Success(
        {
            'summary': 'summary.json',
            'passed': group.passed(),
            'events': len(group.events),
            'scores': [a.verdict.score for a in group.attempts],
        }
    )


def _claim(path: Path) -> None:
    """创建独占目录，保留已有记录。"""
    path.mkdir(mode=0o700, exist_ok=False)


def observe(case: Case, workers: tuple[Workspace, ...], metadata: Object) -> Result[Group]:
    """先写配置和生效的提示词，再启动四个终端和评分。"""
    claim = capture('group_path', lambda: _claim(case.out), OSError)
    if isinstance(claim, Failure):
        return claim
    config: Object = {
        'protocol': case.config.model_dump(mode='json'),
        'task': case.task,
        'condition': case.arm,
        'metadata': metadata,
        'prompts': snapshot(case.prompts),
        'instruction_sha256': hashlib.sha256(case.instruction.encode()).hexdigest(),
    }
    saved = tracking.start(case.out / 'sacred', config, 'terminal-forum')
    if isinstance(saved, Failure):
        return saved
    outcome = capture_result('group', lambda: asyncio.run(run(case, workers)), Exception)
    ended = tracking.finish(saved.value, _outcome(outcome))
    return ended if isinstance(ended, Failure) else outcome
