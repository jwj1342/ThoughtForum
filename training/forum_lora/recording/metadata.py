"""记录足以核对设置的依赖版本、语料与模型文件摘要。"""

import json
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import version

from forum.terminal.result import Failure, Result, Success, capture_result

from ..corpus import Sample
from ..learning.schema import Row, Trial
from ..sources import digest

_PACKAGES = ('torch', 'transformers', 'tokenizers', 'safetensors', 'sacred', 'tensorboard', 'numpy')
_FILES = ('config.json', 'model.safetensors.index.json', 'tokenizer.json', 'tokenizer_config.json')


def _collect(trial: Trial, data: tuple[Sample, ...]) -> Result[Row]:
    """计算输入摘要和分组计数，不收集主机或绝对路径。"""
    records = [dict(asdict(s), tools=s.tools, messages=s.messages) for s in data]
    body = json.dumps(records, sort_keys=True, ensure_ascii=False).encode()
    fingerprints = {}
    template = 'chat_template.jinja'
    files = (*_FILES, template) if (trial.model / template).is_file() else _FILES
    for filename in files:
        result = digest(trial.model / filename)
        if isinstance(result, Failure):
            return result
        fingerprints[filename] = result.value
    return Success({
        'training': dict(asdict(trial.cfg), test=trial.cfg.test),
        'packages': {name: version(name) for name in _PACKAGES},
        'dataset_sha256': sha256(body).hexdigest(),
        'source_sha256': fingerprints,
        'adapters': {source.label: source.sha256 for source in trial.sources},
        'data_file': 'examples.jsonl',
        'sizes': {split: sum(row.split == split for row in data) for split in ('train', 'dev', 'test')},
    })


def collect(trial: Trial, data: tuple[Sample, ...]) -> Result[Row]:
    """将模型文件或依赖元数据不可读转换为失败。"""
    return capture_result('configuration', lambda: _collect(trial, data), OSError, ValueError, TypeError, ImportError)
