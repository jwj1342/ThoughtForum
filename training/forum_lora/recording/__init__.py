"""记录本次训练的参数、标量和实际完成状态。"""

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from forum.terminal import tracking as _sacred
from forum.terminal.result import Failure, Result, capture

from ..learning.schema import Log, Row
from . import _tensorboard

__all__ = ["run"]

# 统一记录回调的成功结果与失败。
type Outcome = Result[Row]
# 把接受标量记录函数的计算交给记录器。
type Work = Callable[[Log], Outcome]


def _scalar(observer: _sacred.Observer, tb: _tensorboard.TensorBoard, tag: str, value: float, step: int) -> None:
    """将同一次测量的数值和时间写入两种记录。"""
    stamp = datetime.now(UTC)
    _sacred.scalar(observer, tag, value, step, stamp)
    tb.scalar(tag, value, step, stamp.timestamp())


def _invoke(work: Work, log: Log) -> Outcome:
    """把回调异常和主动中断转为可保存的失败原因。"""
    try:
        return work(log)
    except (Exception, KeyboardInterrupt, SystemExit) as exc:  # noqa: BLE001
        return Failure("work", f"{type(exc).__name__}: {exc}")


def _record(out: Path, observer: _sacred.Observer, work: Work) -> Outcome:
    """运行回调并先关闭事件文件，再判断整次记录是否成功。"""
    result = capture("tensorboard.start", lambda: _tensorboard.start(out / "tensorboard"), Exception)
    if isinstance(result, Failure):
        return result
    tb = result.value
    log_failure: Failure | None = None

    def log(tag: str, value: float, step: int) -> None:
        """保留第一个写入错误，不让回调忽略错误后被记录为成功。"""
        nonlocal log_failure
        if log_failure is None:
            written = capture("recording.scalar", lambda: _scalar(observer, tb, tag, value, step), Exception)
            if isinstance(written, Failure):
                log_failure = written

    try:
        outcome = _invoke(work, log)
    finally:
        closed = capture("tensorboard.close", tb.close, Exception)
    if isinstance(outcome, Failure):
        return outcome
    if log_failure is not None:
        return log_failure
    return closed if isinstance(closed, Failure) else outcome


def run(out: Path, config: dict[str, object], work: Work) -> Outcome:
    """在已有输出目录内执行回调，并以 Sacred 和 TensorBoard 保存记录。"""
    observer = _sacred.start(out / "sacred", config, "forum-lora")
    if isinstance(observer, Failure):
        return observer
    return _sacred.finish(observer.value, _record(out, observer.value, work))
