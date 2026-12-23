"""提供数据、训练、评估和复验命令。"""

import argparse
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from forum.terminal.result import Failure, Result, bind, capture

from .corpus.export import export
from .entry import launch
from .learning.profiles import PROFILES, select
from .sources import select_sources


class Options(argparse.Namespace):
    """声明各子命令解析后的参数。"""

    action: str
    profile: str
    model: Path
    output: Path
    source: list[list[str]]
    dataset: str
    folder: Path


def _parser() -> argparse.ArgumentParser:
    """只接受明确指定的本地路径及已知方案。"""
    parser = argparse.ArgumentParser(description='Qwen3.5 论坛决策训练和评估')
    actions = parser.add_subparsers(dest='action', required=True)
    data = actions.add_parser('data', help='导出合成数据，不加载模型')
    data.add_argument('--dataset', default='standard', choices=('standard', 'relevance', 'crossed', 'contrast'))
    data.add_argument('--out', dest='output', required=True, type=Path)
    run = actions.add_parser('run', help='运行一种训练或评估方案')
    run.add_argument('profile', choices=tuple(cfg.name for cfg in PROFILES))
    run.add_argument('--model', required=True, type=Path)
    run.add_argument('--out', dest='output', required=True, type=Path)
    run.add_argument('--source', action='append', nargs=3, default=[], metavar=('LABEL', 'FILE', 'SHA256'))
    device = actions.add_parser('device', help='检查显卡和计算依赖')
    device.add_argument('--out', dest='output', required=True, type=Path)
    actions.add_parser('verify', help='复验记录和权重摘要').add_argument('folder', type=Path)
    actions.add_parser('compare', help='复算匹配训练的成对指标').add_argument('folder', type=Path)
    return parser


def _execute(opts: Options) -> Result[object]:
    """按子命令解释参数，且仅在需要时导入记录与模型模块。"""
    match opts.action:
        case 'data':
            return export(opts.dataset, opts.output)
        case 'run':
            return bind(select(opts.profile), lambda cfg: bind(
                select_sources(cfg.source_labels, opts.source),
                lambda sources: launch(cfg, opts.model, opts.output, sources),
            ))
        case 'device':
            from .capability import check

            return check(opts.output)
        case 'verify':
            from .recording.verify import verify

            return verify(opts.folder)
        case 'compare':
            from .assessment.match_report import compare

            return compare(opts.folder, {})
        case _:
            return Failure('command', 'unknown action')


def main(argv: Sequence[str] | None = None) -> int:
    """输出结果摘要或失败原因，返回对应的退出码。"""
    opts = Options()
    _parser().parse_args(argv, namespace=opts)
    result = _execute(opts)
    if isinstance(result, Failure):
        capture('stderr', lambda: print(f'{result.operation}: {result.detail}', file=sys.stderr), OSError)
        return 1
    written = capture('stdout', lambda: print(json.dumps(result.value, ensure_ascii=False)), OSError, TypeError)
    return int(isinstance(written, Failure))


if __name__ == '__main__':
    sys.exit(main())
