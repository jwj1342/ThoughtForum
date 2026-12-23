"""核对本地模型的配置和权重索引，不读取张量。"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from forum.terminal.result import Failure, Result, Success, capture_result


@dataclass(frozen=True)
class Weights:
    """标记一个模型参数在权重文件中的原名与目标名。"""

    shard: str
    source: str
    target: str


@dataclass(frozen=True)
class Layout:
    """保存用于构建文本模型的配置和权重位置。"""

    config: dict[str, object]
    weights: tuple[Weights, ...]


def _mapping(value: object) -> Mapping[object, object]:
    """把 JSON 对象限制为只读键值视图，其他值视为空。"""
    return cast(Mapping[object, object], value) if isinstance(value, dict) else {}


def _read(path: Path) -> Result[Layout]:
    """识别文本权重，只跳过视觉和多步预测分支。"""
    root = _mapping(json.loads((path / "config.json").read_text(encoding="utf-8")))
    text = _mapping(root.get("text_config"))
    if root.get("model_type") != "qwen3_5" or text.get("model_type") != "qwen3_5_text":
        return Failure("adapter.layout", "expected a local Qwen3.5 vision-language checkpoint")
    cfg = {key: val for key, val in text.items() if isinstance(key, str)}
    cfg.setdefault("tie_word_embeddings", root.get("tie_word_embeddings", False))
    index = _mapping(json.loads((path / "model.safetensors.index.json").read_text(encoding="utf-8")))
    weights: list[Weights] = []
    for name, shard in _mapping(index.get("weight_map")).items():
        if not isinstance(name, str) or not isinstance(shard, str):
            return Failure("adapter.layout", "weight index entries must pair two strings")
        if name.startswith(("model.visual.", "mtp.")):
            continue
        if name == "lm_head.weight":
            target = name
        elif name.startswith("model.language_model."):
            target = "model." + name.removeprefix("model.language_model.")
        else:
            return Failure("adapter.layout", f"unexpected checkpoint tensor {name}")
        if Path(shard).name != shard or not shard.endswith(".safetensors"):
            return Failure("adapter.layout", f"invalid local shard name {shard}")
        weights.append(Weights(shard, name, target))
    if not weights:
        return Failure("adapter.layout", "checkpoint index has no text tensors")
    return Success(Layout(cfg, tuple(weights)))


def read(path: Path) -> Result[Layout]:
    """读取本地配置与索引，并把文件错误转换为结果。"""
    return capture_result("adapter.layout", lambda: _read(path), OSError, ValueError)


def verify_names(weights: tuple[Weights, ...], expected: set[str], tied: bool) -> Result[None]:
    """要求索引覆盖每个参数，只有共享的输出权重可以省略。"""
    names = {item.target for item in weights}
    if len(names) != len(weights):
        return Failure("adapter.layout", "duplicate text tensor destination")
    missing = expected - names
    if tied and "model.embed_tokens.weight" in names:
        missing.discard("lm_head.weight")
    extra = names - expected
    if missing or extra:
        return Failure("adapter.layout", f"missing={sorted(missing)}; extra={sorted(extra)}")
    return Success(None)
