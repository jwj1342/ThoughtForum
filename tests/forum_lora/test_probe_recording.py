"""验证实验参数、指标和失败原因可从两个日志系统重读。"""

import json
from collections.abc import Callable
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path
from typing import Protocol, cast

import pytest

from forum.terminal.result import Failure, Result, Success
from training.forum_lora.recording import run

pytestmark = pytest.mark.skipif(
    find_spec('sacred') is None or find_spec('tensorboard') is None, reason='requires Sacred and TensorBoard',
)


class _Scalar(Protocol):
    """声明 TensorBoard 读回的单个测量。"""

    @property
    def step(self) -> int:
        """读取测量所属的训练步。"""
        ...

    @property
    def value(self) -> float:
        """读取测量值。"""
        ...


class _Reader(Protocol):
    """声明独立 TensorBoard 读取器的查询接口。"""

    def Reload(self) -> object:
        """重新读取事件文件。"""
        ...

    def Scalars(self, tag: str) -> list[_Scalar]:
        """列出指定名称的标量。"""
        ...


def _read(out: Path, name: str) -> dict[str, object]:
    """读取 Sacred 实际落盘的 JSON 文件。"""
    return cast(dict[str, object], json.loads((out / "sacred/record" / f"{name}.json").read_bytes()))


def _scalars(out: Path, tag: str) -> list[tuple[int, float]]:
    """通过 TensorBoard 官方读取器重读标量。"""
    module = import_module("tensorboard.backend.event_processing.event_accumulator")
    reader = cast(Callable[[str], _Reader], module.EventAccumulator)(str(out / "tensorboard"))
    reader.Reload()
    return [(event.step, event.value) for event in reader.Scalars(tag)]


def test_completed_record(tmp_path: Path) -> None:
    """确认参数和返回值可重读，且两边指标在回调内已经可见。"""
    data: dict[str, object] = {"epochs": 1, "lora": {"rank": 4}}
    summary: dict[str, object] = {"steps": 2}
    (tmp_path / "stdout.log").write_text("external", encoding="utf-8")

    def work(log: Callable[[str, float, int], None]) -> Result[dict[str, object]]:
        """记录两个训练步并在完成前检查文件。"""
        log("train/loss", 2.5, 2)
        log("train/loss", 1.25, 4)
        assert _read(tmp_path, "run")["status"] == "RUNNING"
        metrics = cast(dict[str, object], _read(tmp_path, "metrics")["train/loss"])
        assert metrics["steps"] == [2, 4] and metrics["values"] == [2.5, 1.25]
        assert _scalars(tmp_path, "train/loss") == [(2, 2.5), (4, 1.25)]
        return Success(summary)

    assert run(tmp_path, data, work) == Success(summary)
    assert _read(tmp_path, "config") == data
    record = _read(tmp_path, "run")
    assert record["status"] == "COMPLETED" and record["result"] == summary and record["host"] == {}
    assert (tmp_path / "stdout.log").read_text(encoding="utf-8") == "external"


def test_returned_failure(tmp_path: Path) -> None:
    """确认回调失败仍保留已写指标和原始失败原因。"""
    failure = Failure("train", "invalid sample")

    def work(log: Callable[[str, float, int], None]) -> Result[dict[str, object]]:
        """记录一步指标后返回失败。"""
        log("train/loss", 3.0, 1)
        return failure

    assert run(tmp_path, {}, work) == failure
    record = _read(tmp_path, "run")
    assert record["status"] == "FAILED" and record["fail_trace"] == ["train: invalid sample"]
    assert _scalars(tmp_path, "train/loss") == [(1, 3.0)]


def test_callback_exception(tmp_path: Path) -> None:
    """确认意外异常不会让 Sacred 把回调标为成功。"""
    def work(_log: Callable[[str, float, int], None]) -> Result[dict[str, object]]:
        """以转换错误模拟回调出现的第三方异常。"""
        output: dict[str, object] = {"value": int("not-a-number")}
        return Success(output)

    outcome = run(tmp_path, {}, work)
    record = _read(tmp_path, "run")
    assert isinstance(outcome, Failure) and "ValueError" in outcome.detail
    assert record["status"] == "FAILED" and record["fail_trace"] == [f"work: {outcome.detail}"]
