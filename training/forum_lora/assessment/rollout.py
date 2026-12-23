"""从对话生成起点解码完整工具调用，保存逐条原文供复查。"""

import json
import time
from dataclasses import asdict

from forum.terminal.result import Failure, Result, Success, capture_result

from ..adapter import Network
from ..decoding import generate, parse
from ..learning.encoding import Tokenizer
from ..learning.schema import Record, Row, Trial


def _response(net: Network, tokenizer: Tokenizer, row: Record, limit: int) -> Result[Row]:
    """只向生成器传入历史，不将正确工具名或参考参数提供给模型。"""
    stop = tokenizer.encode('<|im_end|>', add_special_tokens=False)
    if len(stop) != 1 or row.ids[-1] != stop[0]:
        return Failure('eos', row.key)
    start = time.monotonic()
    result = generate(net, row.ids[:row.start], stop[0], limit)
    if isinstance(result, Failure):
        return result
    tokens = result.value
    text = tokenizer.decode(list(tokens), skip_special_tokens=False, clean_up_tokenization_spaces=False)
    call = parse(text)
    outcome: Row = {
        'key': row.key, 'kind': row.kind, 'target': row.target, 'elapsed': time.monotonic() - start,
        'tokens': list(tokens), 'text': text, 'ended': bool(tokens) and tokens[-1] == stop[0],
        'call': asdict(call.value) if isinstance(call, Success) else None,
        'error': call.detail if isinstance(call, Failure) else None,
        'correct_tool': isinstance(call, Success) and call.value.name == row.target,
        'post': isinstance(call, Success) and call.value.name == 'forum_append',
    }
    return Success(outcome)


def counts(results: list[Row]) -> dict[str, int]:
    """严格解析失败单列，同时保留全部样本作分母。"""
    correct = [r for r in results if r['correct_tool']]
    pairs = {str(r['key']).rsplit('.', 1)[0] for r in results}
    misses = {str(r['key']).rsplit('.', 1)[0] for r in results if not r['correct_tool']}
    return {
        'n': len(results), 'parsed': sum(r['call'] is not None for r in results),
        'ended': sum(bool(r['ended']) for r in results), 'correct_tool': len(correct),
        'posts': sum(bool(r['post']) for r in results), 'pairs': len(pairs), 'both_correct': len(pairs - misses),
        'correct_post': sum(bool(r['post']) for r in correct), 'correct_work': sum(not r['post'] for r in correct),
    }


def _score(trial: Trial, net: Network, tokenizer: Tokenizer, data: tuple[Record, ...],
          label: str, limit: int) -> Result[dict[str, int]]:
    """每条生成完成即记录，避免运行中断丢失此前原文。"""
    readings: list[Row] = []
    for row in data:
        result = response(net, tokenizer, row, limit)
        if isinstance(result, Failure):
            return result
        readings.append(result.value)
        with (trial.out / f'{label}.jsonl').open('a') as stream:
            stream.write(json.dumps(result.value, ensure_ascii=False, allow_nan=False) + '\n')
        print(label, len(readings), row.key, result.value['elapsed'], flush=True)
    summary = counts(readings)
    for key, value in summary.items():
        trial.log(f'{label}/generated_{key}', float(value), 0)
    return Success(summary)


def response(net: Network, tokenizer: Tokenizer, row: Record, limit: int) -> Result[Row]:
    """将分词与生成错误转换为结果。"""
    return capture_result(
        'response', lambda: _response(net, tokenizer, row, limit),
        RuntimeError, TypeError, ValueError, AttributeError,
    )


def score(trial: Trial, net: Network, tokenizer: Tokenizer, data: tuple[Record, ...],
          label: str, limit: int) -> Result[dict[str, int]]:
    """将生成记录写入错误转换为结果。"""
    return capture_result(
        'score', lambda: _score(trial, net, tokenizer, data, label, limit),
        RuntimeError, OSError, TypeError, ValueError,
    )
