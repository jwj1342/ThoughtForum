"""在没有模型服务、容器和基准题库时验证真实的八种交互路径。"""

import json
from pathlib import Path

import pytest

from analysis.terminal.__main__ import read
from forum.terminal.__main__ import run
from forum.terminal.plan import ARMS, tasks
from forum.terminal.result import Failure, Success


@pytest.mark.parametrize(('suite', 'size'), [('strategy', 16), ('delivery', 20)])
def test_end_to_end(tmp_path: Path, suite: str, size: int) -> None:
    """四条轨迹独立写入，例题触发指定的免费发帖，输出不可重复覆盖。"""
    plan = tasks(suite, 'all')
    assert isinstance(plan, Success) and len(plan.value) == size
    out = tmp_path / suite
    assert run(suite, 'example', out, None, None, False) == Success(4)
    assert isinstance(run(suite, 'example', out, None, None, False), Failure)
    for arm in ARMS[suite]:
        group = out / f'example--{arm}'
        sacred = group / 'sacred/record'
        assert json.loads((sacred / 'run.json').read_text())['status'] == 'COMPLETED'
        assert json.loads((sacred / 'config.json').read_text())['prompts']['messages']
        summary = json.loads((group / 'summary.json').read_bytes())
        assert summary['group_pass'] and len(summary['posts']) == (4 if arm in ('A', 'G3') else 0)
        for i in range(4):
            actor = json.loads((group / f'a{i}.json').read_bytes())
            assert actor['turn']['actor'] == f'a{i}' and actor['verdict']['score']
    assert isinstance(read(out, suite), Success)


def test_explicit_benchmark(tmp_path: Path) -> None:
    """题名出错或未指定模型时不启动正式任务。"""
    assert isinstance(tasks('strategy', 'unknown'), Failure)
    assert isinstance(run('delivery', 'all', tmp_path / 'out', None, None, True), Failure)
