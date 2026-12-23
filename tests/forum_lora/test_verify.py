"""用合成权重和真实日志验证复验和篡改检测。"""

import json
from hashlib import sha256
from importlib.util import find_spec
from pathlib import Path

import pytest

from forum.terminal.result import Failure, Result, Success
from training.forum_lora.learning.schema import Log, Row
from training.forum_lora.recording import run
from training.forum_lora.recording.verify import verify

pytestmark = pytest.mark.skipif(
    find_spec('sacred') is None or find_spec('tensorboard') is None, reason='requires Sacred and TensorBoard',
)


def test_verify_checks_metrics_and_weight(tmp_path: Path) -> None:
    """训练步完整且摘要相符时复验通过，权重变更后失败。"""
    payload = b'synthetic weight'
    weight = tmp_path / 'adapter-1.safetensors'
    weight.write_bytes(payload)
    info: Row = {'reloaded': True, 'adapter_sha256': sha256(payload).hexdigest()}

    def work(log: Log) -> Result[Row]:
        """写下一个训练步和相同的摘要内容。"""
        log('train/nll', 0.125, 1)
        (tmp_path / 'summary.json').write_text(json.dumps(info), encoding='utf-8')
        return Success(info)

    assert run(tmp_path, {'training': {'mode': 'train', 'steps': 1}}, work) == Success(info)
    assert verify(tmp_path) == Success('1 tags, 1 values')
    weight.write_bytes(b'changed')
    assert isinstance(verify(tmp_path), Failure)
