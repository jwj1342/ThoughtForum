"""默认使用模拟模型与内存终端，显式选择 Docker 和外部模型。"""

import argparse
import sys
from pathlib import Path

from model.terminal import demo, load

from .plan import ARMS, ROOT, tasks
from .result import Failure, Result, Success, capture
from .runtime import run_task


def run(suite: str, task: str, out: Path, tb2: Path | None, config: Path | None, docker: bool) -> Result[int]:
    """区分免密示例、容器示例和正式任务，独占每次输出目录。"""
    selected = tasks(suite, task)
    if isinstance(selected, Failure):
        return selected
    if task != 'example' and not (tb2 and config and docker):
        return Failure('options', 'Benchmark tasks require --tb2, --model and --docker')
    if config and not docker:
        return Failure('options', 'An API model requires --docker')
    endpoint = load(config) if config else Success(demo())
    if isinstance(endpoint, Failure):
        return endpoint
    claimed = capture('output', lambda: out.mkdir(parents=True, exist_ok=False, mode=0o700), OSError)
    if isinstance(claimed, Failure):
        return claimed
    root = ROOT / 'benchmark/terminal' if task == 'example' else tb2
    if root is None:
        return Failure('options', 'Missing --tb2')
    total = 0
    for item in selected.value:
        result = run_task(item, root / item.name, out, endpoint.value, docker)
        if isinstance(result, Failure):
            return result
        total += result.value
    return Success(total)


def main() -> int:
    """把参数错误和运行失败转换为非零退出状态。"""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--suite', choices=tuple(ARMS), default='strategy')
    parser.add_argument('--task', default='example', help='example, a task name, or all')
    parser.add_argument('--tb2', type=Path, help='path to the pinned Terminal-Bench 2 checkout')
    parser.add_argument('--model', dest='config', type=Path, help='model TOML; defaults to the simulated model')
    parser.add_argument('--docker', action='store_true', help='build the task image and run isolated containers')
    parser.add_argument('--out', type=Path, required=True, help='new results directory')
    result = run(**vars(parser.parse_args()))
    if isinstance(result, Failure):
        print(f'{result.operation}: {result.detail}', file=sys.stderr)
        return 1
    print(f'Completed {result.value} groups')
    return 0


if __name__ == '__main__':
    sys.exit(main())
