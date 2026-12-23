"""使用 Sacred 本地观察器保存配置、指标和运行状态。"""

from datetime import UTC, datetime
from pathlib import Path
from typing import Protocol, TypedDict, cast

from forum.terminal.result import Failure, Result, capture


class MetricSeries(TypedDict):
    """声明 Sacred 指标文件所用的三列数据。"""

    values: list[float]
    steps: list[int]
    timestamps: list[datetime]


class Observer(Protocol):
    """声明 Sacred 本地观察器所用的记录接口。"""

    def started_event(
        self, ex_info: dict[str, object], command: str, host_info: dict[str, object],
        start_time: datetime, config: dict[str, object], meta_info: dict[str, object], _id: str,
    ) -> str:
        """登记配置并创建运行记录。"""
        ...

    def log_metrics(self, metrics_by_name: dict[str, MetricSeries], info: dict[str, object]) -> None:
        """写入一批带时间的指标值。"""
        ...

    def completed_event(self, stop_time: datetime, result: object) -> None:
        """保存成功状态和返回值。"""
        ...

    def failed_event(self, fail_time: datetime, fail_trace: list[str]) -> None:
        """保存失败状态和原因。"""
        ...


def _allocate(directory: Path) -> Observer:
    """为单次运行独占 Sacred 日志目录。"""
    from sacred.observers import FileStorageObserver

    directory.mkdir()
    return cast(Observer, FileStorageObserver(directory, copy_sources=False))


def start(directory: Path, config: dict[str, object], name: str) -> Result[Observer]:
    """登记本次运行，不搜集环境信息或重设随机种子。"""
    allocated = capture("sacred.start", lambda: _allocate(directory), Exception)
    if isinstance(allocated, Failure):
        return allocated
    observer = allocated.value
    experiment: dict[str, object] = {
        "name": name, "base_dir": ".", "sources": [],
        "dependencies": [], "repositories": [], "mainfile": None,
    }
    started = capture(
        "sacred.start",
        lambda: observer.started_event(experiment, "work", {}, datetime.now(UTC), config, {}, "record"),
        Exception,
    )
    return _failed(observer, started) if isinstance(started, Failure) else allocated


def scalar(observer: Observer, tag: str, value: float, step: int, stamp: datetime) -> None:
    """将单个指标立即追加到 Sacred 指标文件。"""
    series: MetricSeries = {"values": [value], "steps": [step], "timestamps": [stamp]}
    observer.log_metrics({tag: series}, {})


def _failed(observer: Observer, failure: Failure) -> Failure:
    """登记失败原因；若 Sacred 写入也失败，则同时返回两项原因。"""
    reason = f"{failure.operation}: {failure.detail}"
    saved = capture("sacred.fail", lambda: observer.failed_event(datetime.now(UTC), [reason]), Exception)
    if isinstance(saved, Failure):
        return Failure(saved.operation, f"{saved.detail}; original failure: {reason}")
    return failure


def finish(observer: Observer, outcome: Result[dict[str, object]]) -> Result[dict[str, object]]:
    """仅在回调与日志都成功时保存完成状态。"""
    if isinstance(outcome, Failure):
        return _failed(observer, outcome)
    completed = capture(
        "sacred.complete", lambda: observer.completed_event(datetime.now(UTC), outcome.value), Exception,
    )
    return _failed(observer, completed) if isinstance(completed, Failure) else outcome
