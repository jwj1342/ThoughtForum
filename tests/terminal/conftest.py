"""载入实验的实际参数。"""

from pathlib import Path

import pytest

from forum.terminal.result import Success
from forum.terminal.settings import Protocol, load
from model.terminal import demo


@pytest.fixture
def config() -> Protocol:
    """为离线测试读取即将使用的规则。"""
    result = load(Path(__file__).resolve().parents[2] / 'experiments/terminal/delivery.toml', demo().model)
    assert isinstance(result, Success)
    return result.value
