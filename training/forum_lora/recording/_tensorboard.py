"""使用 TensorBoard 写入可独立读取的标量事件。"""

from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from typing import Protocol, cast


class _Writer(Protocol):
    """声明 TensorBoard 事件写入器所用的接口。"""

    def add_event(self, event: object) -> None:
        """提交一个事件。"""
        ...

    def flush(self) -> None:
        """等待已提交事件写入文件。"""
        ...

    def close(self) -> None:
        """关闭事件文件。"""
        ...


class _WriterModule(Protocol):
    """声明创建事件写入器的入口。"""

    def EventFileWriter(self, logdir: str) -> _Writer:
        """打开指定目录中的事件文件。"""
        ...


class _Events(Protocol):
    """声明创建 TensorBoard 事件消息的入口。"""

    def Event(self, *, wall_time: float, step: int, summary: object) -> object:
        """构造带时间和步数的指标事件。"""
        ...


class _Summaries(Protocol):
    """声明创建单个指标消息的入口。"""

    def Summary(self, *, value: list[dict[str, str | float]]) -> object:
        """构造包含名称和数值的指标。"""
        ...


@dataclass(frozen=True)
class TensorBoard:
    """保存单次运行的事件写入器与消息构造函数。"""

    writer: _Writer
    events: _Events
    summaries: _Summaries

    def scalar(self, tag: str, value: float, step: int, stamp: float) -> None:
        """写入一个标量并同步等待写入完成。"""
        summary = self.summaries.Summary(value=[{"tag": tag, "simple_value": value}])
        self.writer.add_event(self.events.Event(wall_time=stamp, step=step, summary=summary))
        self.writer.flush()

    def close(self) -> None:
        """关闭写入器并等待最后一次写入完成。"""
        self.writer.close()


def start(directory: Path) -> TensorBoard:
    """按需载入 TensorBoard 并创建独占日志目录。"""
    events = cast(_Events, import_module("tensorboard.compat.proto.event_pb2"))
    summaries = cast(_Summaries, import_module("tensorboard.compat.proto.summary_pb2"))
    module = cast(_WriterModule, import_module("tensorboard.summary.writer.event_file_writer"))
    directory.mkdir()
    return TensorBoard(module.EventFileWriter(str(directory)), events, summaries)
