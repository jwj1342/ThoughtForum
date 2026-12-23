"""使用合成索引检查文本模型加载规则，不导入 PyTorch。"""

import json
import subprocess
import sys
from pathlib import Path

from forum.terminal.result import Failure, Success
from training.forum_lora.adapter import load
from training.forum_lora.adapter._layout import read, verify_names


def _write_layout(path: Path, weights: dict[str, str]) -> None:
    """写入一个有独立输出权重的合成视觉语言模型索引。"""
    config = {"model_type": "qwen3_5", "text_config": {"model_type": "qwen3_5_text"}, "tie_word_embeddings": False}
    (path / "config.json").write_text(json.dumps(config), encoding="utf-8")
    (path / "model.safetensors.index.json").write_text(json.dumps({"weight_map": weights}), encoding="utf-8")


def test_public_import_without_torch() -> None:
    """验证导入公开接口不会初始化模型依赖。"""
    source = "import sys; from training.forum_lora.adapter import Network, load; assert 'torch' not in sys.modules"
    check = subprocess.run([sys.executable, "-B", "-c", source], check=False, capture_output=True, text=True)
    assert check.returncode == 0, check.stderr


def test_invalid_options_before_import(tmp_path: Path) -> None:
    """拒绝不支持的计算精度、秩、缩放比例和层数。"""
    assert isinstance(load(tmp_path, "float32", 4, 8.0, 2, 0), Failure)
    assert isinstance(load(tmp_path, "float16", 0, 8.0, 2, 0), Failure)
    assert isinstance(load(tmp_path, "float16", 4, float("nan"), 2, 0), Failure)
    assert isinstance(load(tmp_path, "float16", 4, 8.0, 3, 0), Failure)
    assert isinstance(load(tmp_path, "float16", 4, 8.0, 2, -1), Failure)


def test_maps_text_and_ignores_other_branches(tmp_path: Path) -> None:
    """检查语言主干名称转换并保留词汇输出权重。"""
    _write_layout(tmp_path, dict.fromkeys((
        "model.language_model.embed_tokens.weight", "lm_head.weight", "model.visual.x", "mtp.x",
    ), "weights.safetensors"))
    layout = read(tmp_path)
    assert isinstance(layout, Success)
    expected = {"model.embed_tokens.weight", "lm_head.weight"}
    assert {item.target for item in layout.value.weights} == expected
    assert isinstance(verify_names(layout.value.weights, expected, tied=False), Success)
    assert isinstance(verify_names(layout.value.weights, {"lm_head.weight"}, tied=False), Failure)
    assert isinstance(verify_names(layout.value.weights, expected | {"model.norm.weight"}, tied=False), Failure)


def test_only_tied_head_may_be_missing(tmp_path: Path) -> None:
    """独立输出权重必须存在，共用词嵌入权重时可以省略。"""
    _write_layout(tmp_path, {"model.language_model.embed_tokens.weight": "weights.safetensors"})
    layout = read(tmp_path)
    assert isinstance(layout, Success)
    expected = {"model.embed_tokens.weight", "lm_head.weight"}
    assert isinstance(verify_names(layout.value.weights, expected, tied=False), Failure)
    assert isinstance(verify_names(layout.value.weights, expected, tied=True), Success)


def test_bad_shards_and_unknown_keys(tmp_path: Path) -> None:
    """拒绝超出模型目录的文件和无法确定归属的张量。"""
    _write_layout(tmp_path, {"lm_head.weight": "../weights.safetensors"})
    assert isinstance(read(tmp_path), Failure)
    _write_layout(tmp_path, {"unrecognized.weight": "weights.safetensors"})
    assert isinstance(read(tmp_path), Failure)
