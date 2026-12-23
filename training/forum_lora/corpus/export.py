"""无需模型即可将合成语料写成逐行 JSON。"""

import json
from dataclasses import asdict
from pathlib import Path

from forum.terminal.result import Failure, Result, Success, capture

from . import Sample, samples
from .contrast import contrast
from .crossed import crossed
from .relevance import relevance


def rows(name: str) -> Result[tuple[Sample, ...]]:
    """按名称选择一个完整语料，不混入外部输入。"""
    match name:
        case 'standard':
            return Success(samples())
        case 'relevance':
            return Success(relevance())
        case 'crossed':
            return Success(crossed())
        case 'contrast':
            return Success(contrast())
        case _:
            return Failure('dataset', name)


def export(name: str, output: Path) -> Result[int]:
    """写入新文件，保留分组、工具定义和参考动作。"""
    data = rows(name)
    if isinstance(data, Failure):
        return data

    def write() -> int:
        """逐条写出任务，不执行其中的任何命令。"""
        with output.open('x', encoding='utf-8') as stream:
            for sample in data.value:
                row = dict(asdict(sample), target=sample.target, messages=sample.messages, tools=sample.tools)
                stream.write(json.dumps(row, ensure_ascii=False) + '\n')
        return len(data.value)

    return capture('export', write, OSError, TypeError, ValueError)
