"""逐题配对比较四个条件，分开报告缺分、发帖和收到的同伴正文。"""

import argparse
import json
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from forum.terminal.plan import ARMS
from forum.terminal.result import Failure, Result, Success, capture_result


class Member(BaseModel):
    """只取汇总所需的成员字段。"""

    model_config = ConfigDict(strict=True)
    actor: str
    score: bool | None
    published: int
    peer_bodies: dict[str, int]
    paid_forum: int
    probes_completed: int


class Group(BaseModel):
    """保留一个任务在一个条件下的四个判定。"""

    task: str
    condition: str
    metrics: list[Member]

    def passed(self) -> bool | None:
        """任一个通过即成功，只有四个明确零分才算失败。"""
        if any(m.score is True for m in self.metrics):
            return True
        return False if all(m.score is False for m in self.metrics) else None


type Results = dict[tuple[str, str], Group]


def summarize(groups: Results, names: tuple[str, ...], arms: tuple[str, ...]) -> dict[str, object]:
    """统计同题胜负变化，只对结论已知的任务配对。"""
    rows: dict[str, object] = {}
    for arm in arms:
        current = [g for (key, a), g in groups.items() if a == arm]
        members = [m for g in current for m in g.metrics]
        paired = [
            (groups[n, arms[0]].passed(), groups[n, arm].passed())
            for n in names
            if (n, arms[0]) in groups and (n, arm) in groups
        ]
        known = [(a, b) for a, b in paired if a is not None and b is not None]
        rows[arm] = {
            'passed': sum(g.passed() is True for g in current),
            'known': sum(g.passed() is not None for g in current),
            'posts': sum(m.published for m in members),
            'peer_receipts': sum(len(m.peer_bodies) for m in members),
            'paid_actions': sum(m.paid_forum for m in members),
            'probes': sum(m.probes_completed for m in members),
            'paired': len(known),
            'gained': known.count((False, True)),
            'lost': known.count((True, False)),
            'missing_scores': sum(m.score is None for m in members),
            'unpaired': len(names) - len(known),
        }
    return {'reference': arms[0], 'tasks': names, 'conditions': rows}


def _read(root: Path, suite: str) -> Result[dict[str, object]]:
    """按任务和条件识别记录，重复项或成员缺失时明确报错。"""
    groups: Results = {}
    for folder in sorted(root.glob('*--*')):
        if not folder.is_dir():
            continue
        task, arm = folder.name.rsplit('--', 1)
        if arm not in ARMS[suite]:
            continue
        path = folder / 'summary.json'
        if not path.is_file():
            return Failure('summary', f'Incomplete group: {folder.name}')
        g = Group.model_validate_json(path.read_bytes())
        if (
            (g.task, g.condition) != (task, arm)
            or len(g.metrics) != 4
            or {m.actor for m in g.metrics}
            != {
                'a0',
                'a1',
                'a2',
                'a3',
            }
        ):
            return Failure('summary', f'Invalid group: {folder.name}')
        groups[task, arm] = g
    if not groups:
        return Failure('summary', 'No matching summaries')
    return Success(summarize(groups, tuple(sorted({t for t, _ in groups})), ARMS[suite]))


def read(root: Path, suite: str) -> Result[dict[str, object]]:
    """把记录缺失和反序列化失败转成诊断。"""
    return capture_result('summary', lambda: _read(root, suite), OSError, ValueError, KeyError)


def main() -> int:
    """将配对统计写到标准输出。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--suite', choices=tuple(ARMS), default='strategy')
    args = parser.parse_args()
    result = read(args.root, args.suite)
    if isinstance(result, Failure):
        print(result.detail, file=sys.stderr)
        return 1
    print(json.dumps(result.value, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
