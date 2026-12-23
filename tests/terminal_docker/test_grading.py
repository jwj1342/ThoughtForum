"""用替身测试原评分结果和评分阶段隔离。"""

import asyncio
import json
from pathlib import Path

import pytest

from benchmark.terminal.dependencies import Bundle
from benchmark.terminal.docker import Reply
from benchmark.terminal.grading import grade
from forum.terminal.result import Failure, Result, Success


class Scorer:
    """提供退出码、原始分数与测试报告。"""

    def __init__(self, code: int, reward: str | None, report: str | None = None) -> None:
        """设置容器内评分和文件读取的返回值。"""
        self.code = code
        self.reward = reward
        self.report = report
        self.calls: list[tuple[str, ...]] = []

    async def run(self, args: tuple[str, ...], seconds: float, *, output_limit: int = 8192) -> Result[Reply]:
        """记录命令并模拟原脚本退出和文件读取。"""
        self.calls.append(args)
        if args[-1] in ('/tests/test.sh', '/tests/offline.sh') and args[0] == 'exec':
            assert seconds == 15 and '10s' in args
            return Success(Reply(self.code, 'grading stdout', 'grading stderr'))
        if '/logs/verifier/reward.txt' in args or '/logs/verifier/ctrf.json' in args:
            text = self.reward if '/logs/verifier/reward.txt' in args else self.report
            return Success(Reply(1 if text is None else 0, text or '', ''))
        return Success(Reply(0, '', ''))


def _tests(root: Path, option: str = '# --ctrf is optional') -> Path:
    """写入评分目录和用于识别报告选项的脚本文本。"""
    tests = root / 'tests'
    tests.mkdir()
    (tests / 'test.sh').write_text(f'#!/bin/bash\n{option}\n', encoding='utf8')
    return tests


@pytest.mark.parametrize(('code', 'reward', 'passed'), [(0, '1\n', True), (2, '0', False), (0, '0.5', False)])
def test_preserves_scoring(tmp_path: Path, code: int, reward: str, passed: bool) -> None:
    """评分在重启和复制后执行，按分数文件而不是退出码判定。"""
    directory = _tests(tmp_path)
    scorer = Scorer(code, reward)
    result = asyncio.run(grade(scorer.run, tmp_path, 'container', 10))
    assert isinstance(result, Success) and result.value.passed == passed
    assert 'grading stdout' in result.value.output and 'grading stderr' in result.value.output
    assert f'[reward {reward.strip()}]' in result.value.output
    assert [args[0] for args in scorer.calls] == ['restart', 'exec', 'cp', 'exec', 'exec']
    assert scorer.calls[2] == ('cp', f'{directory}/.', 'container:/tests')


@pytest.mark.parametrize(('code', 'reward'), [(0, None), (0, ''), (0, 'NaN'), (0, '2'), (0, '0\n1'), (124, '1')])
def test_missing_invalid_or_timed_out_score(tmp_path: Path, code: int, reward: str | None) -> None:
    """缺分、非法分数和超时不会被记为普通失败。"""
    _tests(tmp_path)
    scorer = Scorer(code, reward)
    result = asyncio.run(grade(scorer.run, tmp_path, 'container', 10))
    assert isinstance(result, Failure) and result.operation == 'grading'


@pytest.mark.parametrize('report', [
    None, '', '{junk}', '{}', '{"results":{"summary":{"tests":0},"tests":[]}}',
    '{"results":{"summary":{"tests":2},"tests":[{"name":"only_one","status":"failed"}]}}',
])
def test_ctrf_required(tmp_path: Path, report: str | None) -> None:
    """要求报告的脚本缺少有效报告时不采信零分。"""
    _tests(tmp_path, 'pytest --ctrf /logs/verifier/ctrf.json')
    result = asyncio.run(grade(Scorer(1, '0', report).run, tmp_path, 'container', 10))
    assert isinstance(result, Failure) and 'ctrf.json' in result.detail


def test_ctrf_allows_valid_failed_run(tmp_path: Path) -> None:
    """测试失败且报告有效时保留原来的零分。"""
    _tests(tmp_path, 'pytest --ctrf=/logs/verifier/ctrf.json')
    report = json.dumps({'results': {'summary': {'tests': 1}, 'tests': [{'name': 'test_answer', 'status': 'failed'}]}})
    result = asyncio.run(grade(Scorer(1, '0', report).run, tmp_path, 'container', 10))
    assert isinstance(result, Success) and not result.value.passed


def test_rejects_link_before_copying(tmp_path: Path) -> None:
    """评分目录出现链接时，在接触容器前拒绝。"""
    tests = _tests(tmp_path)
    (tests / 'linked').symlink_to(tests / 'test.sh')
    scorer = Scorer(0, '1')
    result = asyncio.run(grade(scorer.run, tmp_path, 'container', 10))
    assert isinstance(result, Failure) and result.operation == 'tests'
    assert not scorer.calls


def test_offline_entry(tmp_path: Path) -> None:
    """解题进程结束后依次复制原测试和依赖，再运行离线评分入口。"""
    tests = _tests(tmp_path)
    bundle = Bundle(tmp_path / 'export', 'digest')
    scorer = Scorer(0, '1')
    result = asyncio.run(grade(scorer.run, tmp_path, 'container', 10, bundle))
    assert isinstance(result, Success) and result.value.passed
    assert scorer.calls[0][0] == 'restart'
    assert scorer.calls[2:4] == [('cp', f'{p}/.', 'container:/tests') for p in (tests, bundle.path)]
    assert scorer.calls[4][-1] == '/tests/offline.sh'
