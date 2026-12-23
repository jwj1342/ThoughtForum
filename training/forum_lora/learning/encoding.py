"""只监督最后一次工具调用，逐条确认推理前缀与完整消息的词元边界。"""

import importlib
import json
from dataclasses import asdict
from pathlib import Path
from typing import Protocol, cast

from forum.terminal.result import Failure, Result, Success, capture, capture_result

from ..corpus import Sample
from .history import messages
from .schema import Record, Row, Trial


class Tokenizer(Protocol):
    """描述分词器在本实验使用的两个接口。"""

    def apply_chat_template(self, messages: list[Row], *, tools: list[Row], tokenize: bool,
                            add_generation_prompt: bool, enable_thinking: bool) -> str:
        """按模型文件中的模板拼接历史。"""
        ...

    def decode(self, tokens: list[int], *, skip_special_tokens: bool, clean_up_tokenization_spaces: bool) -> str:
        """还原含消息结束标记的精确生成文本。"""
        ...

    def encode(self, text: str, *, add_special_tokens: bool) -> list[int]:
        """转换文本且不额外补开头或结尾符号。"""
        ...


def _tokenizer(model: Path) -> Tokenizer:
    """使用模型原目录的模板和分词表。"""
    factory = importlib.import_module('transformers').AutoTokenizer
    return cast(Tokenizer, factory.from_pretrained(str(model), local_files_only=True, trust_remote_code=False))


def tokenizer(model: Path) -> Result[Tokenizer]:
    """只使用本地分词文件并报告读取失败。"""
    return capture('tokenizer', lambda: _tokenizer(model), ImportError, OSError, ValueError, RuntimeError, TypeError)


def _encode(t: Tokenizer, s: Sample, limit: int, extra: int = 0) -> Result[Record]:
    """通过替换工具名定位动作分歧，拒绝截断与多余的监督内容。"""
    def text(prefix: bool) -> str:
        """仅在没有目标动作的输入端使用生成提示。"""
        turns = messages(s, extra)
        history = turns[:-1] if prefix else turns
        return t.apply_chat_template(list(history), tools=list(s.tools), tokenize=False,
                                     add_generation_prompt=prefix, enable_thinking=False)

    def tokens(value: str) -> tuple[int, ...]:
        """在整段文本上分词并核对共同前缀。"""
        return tuple(t.encode(value, add_special_tokens=False))

    before, whole = text(True), text(False)
    marker = '<tool_call>\n<function='
    name = before + marker + s.target
    if not whole.startswith(name + '>\n') or not whole.endswith('</tool_call><|im_end|>\n'):
        return Failure('template', s.key)
    ids, prefix = tokens(whole.rstrip('\n')), tokens(before)
    if ids[:len(prefix)] != prefix or not 0 < len(prefix) < len(ids) <= limit:
        return Failure('mask', f'{s.key} prefix={len(prefix)} total={len(ids)}')
    suffix = whole[len(name):].rstrip('\n')
    a, b = (tokens(before + marker + tool + suffix) for tool in ('forum_append', 'work'))
    diff = next((i for i, (x, y) in enumerate(zip(a, b, strict=False)) if x != y), -1)
    if not len(prefix) <= diff < len(tokens(name)) or ids != (a if s.target == 'forum_append' else b):
        return Failure('choice', s.key)
    return Success(Record(s.key, s.split, s.kind, s.family, s.target, ids, len(prefix), diff, a[diff], b[diff]))


def encode_all(trial: Trial, data: tuple[Sample, ...]) -> Result[tuple[Record, ...]]:
    """保留可独立核读的输入、分词结果及监督起点。"""
    def work() -> Result[tuple[Record, ...]]:
        """只编码当前方案指定的样本，保留实际输入和每次决策的边界。"""
        loaded = tokenizer(trial.model)
        if isinstance(loaded, Failure):
            return loaded
        rows: list[Record] = []
        with (trial.out / 'examples.jsonl').open('x') as stream:
            for s in data:
                extra = trial.cfg.extra_history if s.split == 'train' else 0
                encoded = encode(loaded.value, s, trial.cfg.max_length, extra)
                if isinstance(encoded, Failure):
                    return encoded
                rows.append(encoded.value)
                raw = dict(asdict(encoded.value), messages=messages(s, extra), tools=s.tools)
                stream.write(json.dumps(raw, ensure_ascii=False) + '\n')
        return Success(tuple(rows))

    return capture_result('encode', work, OSError, ValueError, TypeError, RuntimeError, ImportError)


def encode(t: Tokenizer, s: Sample, limit: int, extra: int = 0) -> Result[Record]:
    """转换分词器读取或模板错误。"""
    return capture_result(
        'encode', lambda: _encode(t, s, limit, extra),
        ValueError, TypeError, RuntimeError, AttributeError, KeyError,
    )
