"""在解题结束后注入原评分脚本，仅按其分数文件判定。"""

import json
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path

from forum.terminal.result import Failure, Result, Success, capture
from forum.terminal.workflow.workspace import Score

from .dependencies import Bundle
from .docker import Reply, Run, checked
from .task import tests_directory

_RESET = ('set -eu; test ! -L /logs; rm -rf -- /tests /logs/verifier; mkdir -p /tests /logs/verifier')
_READ = 'test ! -L "$1" && test -f "$1" && head -c "$2" -- "$1"'
_REPORT_LIMIT = 4 * 1024 * 1024
_NUMBER = re.compile(r'[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?')
_CTRF_OPTION = re.compile(r"(?<![\w-])--ctrf(?=[=\s'\"]|$)")


def _uses_ctrf(tests: Path) -> bool:
    """识别原脚本是否要求生成 CTRF 测试报告。"""
    return any(_CTRF_OPTION.search(line) for line in (tests / 'test.sh').read_text(encoding='utf8').splitlines()
               if not line.lstrip().startswith('#'))


def _valid_report(text: str) -> bool:
    """确认 CTRF 是含测试汇总与测试记录的非空 JSON 报告。"""
    if not 0 < len(text) <= _REPORT_LIMIT:
        return False
    report: object = json.loads(text)
    results: object = report.get('results') if isinstance(report, dict) else None
    summary: object = results.get('summary') if isinstance(results, dict) else None
    tests: object = results.get('tests') if isinstance(results, dict) else None
    count: object = summary.get('tests') if isinstance(summary, dict) else None
    return type(count) is int and count > 0 and isinstance(tests, list) and len(tests) == count and all(
        isinstance(test, dict) and isinstance(test.get('name'), str) and isinstance(test.get('status'), str)
        for test in tests
    )


async def _check_report(run: Run, as_root: tuple[str, ...], output: str) -> Result[None]:
    """读取并核验标准报告，未完成测试时不采信分数。"""
    report = await run((*as_root, '/bin/sh', '-c', _READ, 'sh', '/logs/verifier/ctrf.json', str(_REPORT_LIMIT + 1)),
                       10, output_limit=_REPORT_LIMIT + 1)
    if isinstance(report, Success) and report.value.code == 0:
        valid = capture('grading', lambda: _valid_report(report.value.stdout), ValueError, RecursionError)
        if isinstance(valid, Success) and valid.value:
            return Success(None)
    return Failure('grading', f'Missing or invalid /logs/verifier/ctrf.json\n{output}')


def _output(reply: Reply) -> str:
    """保留原评分进程的输出和非零退出码。"""
    code = f'\n[exit code {reply.code}]' if reply.code else ''
    err = f'\n[stderr]\n{reply.stderr}' if reply.stderr else ''
    return reply.stdout + err + code


def _score(text: str, output: str) -> Result[Score]:
    """把原评分的一分视为通过，并在输出中保留有效原始分数。"""
    try:
        if 0 < len(text) <= 256 and _NUMBER.fullmatch(text.strip()):
            value = Decimal(text.strip())
            if value.is_finite() and 0 <= value <= 1:
                return Success(Score(value == 1, f'{output}\n[reward {text.strip()}]'.lstrip('\n')))
    except InvalidOperation:
        pass
    return Failure('grading', f'Invalid /logs/verifier/reward.txt\n{output}')


async def grade(run: Run, task: Path, container: str, seconds: int,
                bundle: Bundle | None = None) -> Result[Score]:
    """重启以结束解题进程，复制原测试，按需使用离线依赖入口。"""
    tests = tests_directory(task)
    if isinstance(tests, Failure):
        return tests
    ctrf = capture('tests', lambda: _uses_ctrf(tests.value), OSError, ValueError)
    if isinstance(ctrf, Failure):
        return ctrf
    as_root = ('exec', '--user', '0:0', container)
    setup = (
        ('restart', '--time', '0', container),
        (*as_root, '/bin/sh', '-c', _RESET),
        ('cp', f'{tests.value}/.', f'{container}:/tests'),
    )
    for args in setup:
        status = checked(await run(args, 30), 'grading_setup')
        if isinstance(status, Failure):
            return status
    entry = '/tests/test.sh'
    if bundle is not None:
        installed = checked(await run(('cp', f'{bundle.path}/.', f'{container}:/tests'), 600), 'dependencies')
        if isinstance(installed, Failure):
            return installed
        entry = '/tests/offline.sh'
    result = await run((*as_root, '/usr/bin/timeout', '-k', '2s', f'{seconds}s',
                        '/bin/bash', entry), seconds + 5)
    if isinstance(result, Failure):
        return Failure('grading', result.detail)
    output = _output(result.value)
    if result.value.code in (124, 137):
        return Failure('grading', f'Verifier timed out or was killed\n{output}')
    if ctrf.value:
        report = await _check_report(run, as_root, output)
        if isinstance(report, Failure):
            return report
    reward = await run((*as_root, '/bin/sh', '-c', _READ, 'sh', '/logs/verifier/reward.txt', '257'), 10)
    status = checked(reward, 'grading')
    if isinstance(status, Failure):
        return Failure('grading', f'Could not read /logs/verifier/reward.txt ({status.detail})\n{output}')
    if isinstance(reward, Failure):
        return reward
    return _score(reward.value.stdout, output)
