"""核对 Sacred、TensorBoard 和训练权重是否与摘要一致。"""

import json
from importlib import import_module
from math import isclose
from pathlib import Path
from typing import Protocol, TypedDict, cast

from forum.terminal.result import Failure, Result, Success, capture_result

from ..sources import digest


class Point(Protocol):
    """读取一个标量的步数与数值。"""

    step: int
    value: float


class Events(Protocol):
    """声明 TensorBoard 的标量查询接口。"""

    def Scalars(self, tag: str) -> list[Point]:
        """读取指定名称下的全部测量。"""
        ...

    def Tags(self) -> dict[str, list[str]]:
        """读取按类型分组的指标名称。"""
        ...


class Series(TypedDict):
    """读取 Sacred 中用于比对的步数与数值列。"""

    values: list[float]
    steps: list[int]


def _load(path: Path) -> dict[str, object]:
    """读取本地记录中的 JSON 对象。"""
    return cast(dict[str, object], json.loads(path.read_bytes()))


def _metrics(folder: Path, metrics: dict[str, Series]) -> Result[int]:
    """比较两份标量记录的标签、顺序和数值。"""
    reader = import_module('tensorboard.backend.event_processing.event_accumulator')
    events = cast(Events, reader.EventAccumulator(str(folder / 'tensorboard'), size_guidance={'scalars': 0}).Reload())
    if not metrics or set(events.Tags()['scalars']) != set(metrics):
        return Failure('tags', 'Sacred and TensorBoard tags differ')
    count = 0
    for tag, series in metrics.items():
        for event, step, value in zip(events.Scalars(tag), series['steps'], series['values'], strict=True):
            if event.step != step or not isclose(value, event.value, rel_tol=1e-6, abs_tol=1e-8):
                return Failure('metric', f'{tag} at step {step}')
            count += 1
    return Success(count)


def _verify(folder: Path) -> Result[str]:
    """核对运行终态与最终权重，报告已核对的指标数。"""
    record = folder / 'sacred/record'
    run = _load(record / 'run.json')
    summary = _load(folder / 'summary.json')
    if run['status'] != 'COMPLETED' or run['result'] != summary:
        return Failure('run', 'completed Sacred result does not match summary')
    metrics = cast(dict[str, Series], _load(record / 'metrics.json'))
    checked = _metrics(folder, metrics)
    if isinstance(checked, Failure):
        return checked
    cfg = _load(record / 'config.json').get('training')
    if isinstance(cfg, dict) and cfg['mode'] == 'train':
        steps = int(str(cfg['steps']))
        hashed = digest(folder / f'adapter-{steps}.safetensors')
        if isinstance(hashed, Failure):
            return hashed
        if summary['reloaded'] is not True or hashed.value != summary['adapter_sha256']:
            return Failure('adapter', 'final digest or reload record differs')
        if metrics['train/nll']['steps'] != list(range(1, steps + 1)):
            return Failure('steps', 'incomplete training step sequence')
    return Success(f'{len(metrics)} tags, {checked.value} values')


def verify(folder: Path) -> Result[str]:
    """只读检查指定目录并报告缺失、解析错误或不一致。"""
    return capture_result('records', lambda: _verify(folder), OSError, KeyError, ValueError, TypeError,
                          ImportError, RuntimeError, AttributeError)
