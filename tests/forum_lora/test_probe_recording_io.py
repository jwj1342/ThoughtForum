"""检查日志系统故障不会被 Sacred 标为实验完成。"""

import json
from collections.abc import Callable
from importlib.util import find_spec
from pathlib import Path
from typing import Protocol, cast
from unittest.mock import patch

import pytest

from forum.terminal.result import Failure, Result, Success
from training.forum_lora.recording import run

pytestmark = pytest.mark.skipif(
    find_spec('sacred') is None or find_spec('tensorboard') is None, reason='requires Sacred and TensorBoard',
)


class _Closable(Protocol):
    """声明真实 TensorBoard 写入器的关闭接口。"""

    def close(self) -> None:
        """关闭本次实验的事件文件。"""
        ...


class _TensorBoard(Protocol):
    """声明容纳真实 TensorBoard 写入器的对象。"""

    @property
    def writer(self) -> _Closable:
        """取得真实事件写入器。"""
        ...


def _work(log: Callable[[str, float, int], None]) -> Result[dict[str, object]]:
    """尝试记录指标并返回成功。"""
    log("train/loss", 3.0, 1)
    return Success({})


def _assert_failed(out: Path, operation: str) -> None:
    """读取 Sacred 文件并确认失败状态和原因。"""
    data = (out / "sacred/record/run.json").read_bytes()
    record = cast(dict[str, object], json.loads(data))
    assert record["status"] == "FAILED" and record["fail_trace"] == [f"{operation}: disk full"]


def test_scalar_write_failure(tmp_path: Path) -> None:
    """确认回调返回成功也不能掩盖指标写入失败。"""
    with patch("training.forum_lora.recording._tensorboard.TensorBoard.scalar", side_effect=OSError("disk full")):
        assert run(tmp_path, {}, _work) == Failure("recording.scalar", "disk full")
    _assert_failed(tmp_path, "recording.scalar")


def test_close_failure(tmp_path: Path) -> None:
    """确认 Sacred 不会在 TensorBoard 成功关闭之前记录完成。"""
    def close(tb: _TensorBoard) -> None:
        """关闭真实文件后模拟关闭过程报告的写入故障。"""
        tb.writer.close()
        raise OSError("disk full")

    with patch("training.forum_lora.recording._tensorboard.TensorBoard.close", autospec=True) as mock:
        mock.side_effect = close
        assert run(tmp_path, {}, _work) == Failure("tensorboard.close", "disk full")
    _assert_failed(tmp_path, "tensorboard.close")


def test_completion_failure(tmp_path: Path) -> None:
    """确认 Sacred 完成记录失败时改为保存失败。"""
    with patch("sacred.observers.FileStorageObserver.completed_event", side_effect=OSError("disk full")):
        assert run(tmp_path, {}, _work) == Failure("sacred.complete", "disk full")
    _assert_failed(tmp_path, "sacred.complete")
