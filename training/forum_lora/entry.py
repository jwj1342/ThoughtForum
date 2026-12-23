"""按指定方案在新目录中运行训练或评估。"""

import json
import time
from pathlib import Path

from forum.terminal.result import Failure, Result, Success, capture, capture_result

from .corpus import Sample, samples
from .corpus.contrast import contrast
from .corpus.crossed import crossed
from .corpus.relevance import relevance
from .learning.schema import Log, Row, Settings, Trial
from .sources import AdapterSource


def dataset(cfg: Settings) -> tuple[Sample, ...]:
    """训练、常规留出评估和交换对照分别选择各自的数据。"""
    if cfg.mode == 'swap':
        return crossed() + tuple(row for row in relevance() if row.split == 'test')
    if cfg.relevance:
        return relevance()
    if cfg.test:
        return tuple(row for row in samples() if row.split == 'test') + contrast()
    return tuple(row for row in samples() if row.split != 'test')


def _execute(trial: Trial, data: tuple[Sample, ...]) -> Result[Row]:
    """按方案延迟加载计算依赖，避免影响数据命令。"""
    match trial.cfg.mode:
        case 'swap':
            from .assessment.crossed import examine

            return examine(trial, data)
        case 'base' | 'fitted':
            from .assessment.check import assess

            return assess(trial, data)
        case 'train':
            from .learning.runner import train

            return train(trial, data)


def _ignore_log(_tag: str, _value: float, _step: int) -> None:
    """构建元数据时不发出指标。"""


def _launch(trial: Trial) -> Result[Row]:
    """保留本次参数、耗时和结果，不覆盖既有输出。"""
    from .recording import run
    from .recording.metadata import collect

    data = dataset(trial.cfg)
    metadata = collect(trial, data)
    if isinstance(metadata, Failure):
        return metadata
    created = capture('output', lambda: trial.out.mkdir(parents=True), OSError)
    if isinstance(created, Failure):
        return created

    def work(log: Log) -> Result[Row]:
        """执行指定方案并落盘写入结论。"""
        from dataclasses import replace

        start = time.monotonic()
        result = _execute(replace(trial, log=log), data)
        if isinstance(result, Failure):
            return result
        summary = dict(result.value, seconds=time.monotonic() - start)
        saved = capture('summary', lambda: (trial.out / 'summary.json').write_text(
            json.dumps(summary, indent=2, allow_nan=False), encoding='utf-8'), OSError, TypeError, ValueError)
        return saved if isinstance(saved, Failure) else Success(summary)

    return run(trial.out, metadata.value, work)


def launch(cfg: Settings, model: Path, output: Path, sources: tuple[AdapterSource, ...]) -> Result[Row]:
    """在显式模型目录与输出位置运行实验。"""
    if tuple(source.label for source in sources) != cfg.source_labels:
        return Failure('source', 'adapter labels do not match the selected profile')
    return capture_result('run', lambda: _launch(Trial(cfg, output, model, _ignore_log, sources)),
                          OSError, ImportError, ValueError, TypeError, RuntimeError)
