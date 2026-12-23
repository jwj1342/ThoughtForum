"""运行同题四个独立终端，并保留按组排序的原始收据。"""

import asyncio
import json
from dataclasses import asdict, dataclass
from pathlib import Path

from analysis.terminal.metrics import counts
from forum.terminal.interaction.inbox import Inbox, Mark, Room
from forum.terminal.interaction.mailbox import Post
from forum.terminal.result import Failure, Result, Success, capture
from model.terminal.request import Object

from .actor import Attempt, Case, run_actor
from .wait import Waiting
from .workspace import Workspace


@dataclass(frozen=True)
class Group:
    """一次四终端运行共享的证据。"""

    attempts: tuple[Attempt, ...]
    events: tuple[Mark, ...]
    posts: tuple[Post, ...]

    def passed(self) -> bool | None:
        """有通过则为真，缺分且没有通过则未知。"""
        scores = tuple(a.verdict.score for a in self.attempts)
        return True if True in scores else None if None in scores else False


def _write(path: Path, row: Object) -> None:
    """以新文件保存单条收据。"""
    with path.open('x', encoding='utf8') as stream:
        json.dump(row, stream, ensure_ascii=True, allow_nan=False)


def write(path: Path, row: Object) -> Result[None]:
    """以结果值报告写入故障。"""
    return capture('receipt', lambda: _write(path, row), OSError, ValueError, TypeError)


async def participant(case: Case, actor: str, ws: Workspace, waits: Waiting) -> Result[Attempt]:
    """每个独立评分完成即写入收据，不等待全组结束。"""
    attempt = await run_actor(case, actor, ws, waits)
    saved = write(case.out / f'{actor}.json', asdict(attempt))
    return saved if isinstance(saved, Failure) else Success(attempt)


async def run(case: Case, work: tuple[Workspace, ...]) -> Result[Group]:
    """为同一组的四个成员创建独立收件箱并并发运行。"""
    rules = case.config.behavior(case.arm)
    if rules is None:
        return Failure('condition', case.arm)
    if len(work) != case.config.agents or len({id(w) for w in work}) != len(work):
        return Failure('group', 'Expected four independent workspaces')
    if any(w.origin.task != case.task for w in work):
        return Failure('group', 'Workspace for another task')
    boxes = {f'a{i}': Inbox() for i in range(len(work))}
    room = Room(boxes, asyncio.get_running_loop().time)
    waits = Waiting(room)
    jobs = [
        asyncio.create_task(participant(case, a, w, waits), name=f'delivery-agent-{a}')
        for a, w in zip(boxes, work, strict=True)
    ]
    results = await asyncio.gather(*jobs)
    group = Group(tuple(r.value for r in results if isinstance(r, Success)), room.events, room.posts)
    failures = [r for r in results if isinstance(r, Failure)]
    row: Object = {
        'task': case.task,
        'condition': case.arm,
        'group_pass': group.passed() if not failures else None,
        'metrics': [counts(group, a) for a in group.attempts],
        'events': [asdict(e) for e in group.events],
        'posts': [asdict(x) for x in group.posts],
        'errors': [asdict(f) for f in failures],
    }
    saved = write(case.out / 'summary.json', row)
    if isinstance(saved, Failure):
        return saved
    return failures[0] if failures else Success(group)
