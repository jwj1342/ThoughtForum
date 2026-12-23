"""使用临时文件检查本地入口、参数和来源摘要。"""

import json
from collections import Counter
from hashlib import sha256
from pathlib import Path

from forum.terminal.result import Failure, Success
from training.forum_lora.__main__ import main
from training.forum_lora.entry import dataset
from training.forum_lora.learning.profiles import PROFILES
from training.forum_lora.sources import AdapterSource, select_sources, verified


def test_cpu_export(tmp_path: Path) -> None:
    """导出合成数据并拒绝覆盖同名文件。"""
    output = tmp_path / 'samples.jsonl'
    args = ['data', '--out', str(output)]
    assert main(args) == 0
    before = output.read_bytes()
    assert main(args) == 1 and output.read_bytes() == before
    rows = tuple(json.loads(line) for line in before.splitlines())
    assert Counter(row['split'] for row in rows) == {'train': 32, 'dev': 8, 'test': 8}


def test_profiles_data() -> None:
    """训练与两种评估正确选取互不混用的数据。"""
    assert len({cfg.name for cfg in PROFILES}) == len(PROFILES) == 21
    for cfg in PROFILES:
        rows = dataset(cfg)
        if cfg.mode == 'swap':
            assert len(rows) == 144
        elif cfg.test:
            assert len(rows) == 24 and all(row.split == 'test' for row in rows)
        elif cfg.relevance:
            assert len(rows) == 112
        else:
            assert len(rows) == 40 and all(row.split != 'test' for row in rows)


def test_local_sources(tmp_path: Path) -> None:
    """拒绝缺失、重复、误标的来源，并让配置决定测量顺序。"""
    weight = tmp_path / 'example.safetensors'
    weight.write_bytes(b'synthetic')
    digest = sha256(b'synthetic').hexdigest()
    path = str(weight)
    sources = select_sources(('first', 'last'), [('last', path, digest), ('first', path, digest.upper())])
    assert sources == Success((AdapterSource('first', weight, digest), AdapterSource('last', weight, digest)))
    assert isinstance(select_sources(('first',), []), Failure)
    assert isinstance(select_sources(('first',), [('extra', path, digest)]), Failure)
    assert isinstance(select_sources(('first',), [('first', path, digest)] * 2), Failure)
    assert isinstance(select_sources(('first',), [('first', path, '0' * 64)]), Failure)
    weight.write_bytes(b'different')
    assert isinstance(verified(AdapterSource('first', weight, digest)), Failure)
