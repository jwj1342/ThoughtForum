"""比较初始与训练后适配器，并对重载结果做独立复算。"""

import time
from pathlib import Path

import torch

from forum.terminal.result import Failure, Result, Success, bind, capture_result

from ..adapter import Network, load
from ..corpus import Sample
from ..sources import digest
from .batches import order
from .diagnosis import diagnose
from .encoding import encode_all
from .measure import evaluate
from .schema import Record, Row, Trial
from .steps import optimizer, update


def _reload_check(net: Network, initial: Path, final: Path, row: Record) -> Result[float]:
    """还原初始权重后重载训练权重，比较同一输入的全部下一词元分数。"""
    ids = torch.tensor([row.ids[:row.decision]], device='cuda')
    with torch.no_grad():
        expected = net.logits(ids, 1)
        if isinstance(expected, Failure):
            return expected
        old = bind(net.restore(initial), lambda _: net.logits(ids, 1))
        if isinstance(old, Failure):
            return old
        delta = float((expected.value - old.value).abs().max())
        seen = bind(net.restore(final), lambda _: net.logits(ids, 1))
        if isinstance(seen, Failure):
            return seen
        if not torch.equal(expected.value, seen.value) or not delta > 0:
            return Failure('reload', f'logits mismatch or no update, delta={delta}')
        return Success(delta)


def _fit(trial: Trial, net: Network, rows: tuple[Record, ...]) -> Result[Row]:
    """先测基座，每隔指定步数保存适配器，再测开发集与指定留出集。"""
    cfg = trial.cfg
    initial = trial.out / 'initial.safetensors'
    saved = net.save(initial)
    if isinstance(saved, Failure):
        return saved
    train = order(cfg, tuple(r for r in rows if r.split == 'train'))
    if len(train) != cfg.steps * cfg.accumulation:
        return Failure('batch', 'missing training data or unmatched pair')
    dev = tuple(r for r in rows if r.split == 'dev')
    results: Row = {'parameters': sum(p.numel() for p in net.parameters), 'device': torch.cuda.get_device_name()}
    if cfg.relevance:
        base = diagnose(trial, net, rows, 0)
        if isinstance(base, Failure):
            return base
        results['test_base'] = base.value
    opt = optimizer(net, cfg)
    final = trial.out / f'adapter-{cfg.steps}.safetensors'
    for step in range(cfg.steps + 1):
        if step:
            batch = train[(step - 1) * cfg.accumulation:step * cfg.accumulation]
            result = update(trial, net, opt, step, batch)
            if isinstance(result, Failure):
                return result
        if step % cfg.checkpoint_every == 0 or step == cfg.steps:
            if step:
                saved = net.save(trial.out / f'adapter-{step}.safetensors')
                if isinstance(saved, Failure):
                    return saved
            value = evaluate(trial, net, dev, step, 'dev')
            if isinstance(value, Failure):
                return value
            results[f'dev_{step}'] = value.value
    check = reload_check(net, initial, final, dev[0])
    if isinstance(check, Failure):
        return check
    hashed = digest(final)
    if isinstance(hashed, Failure):
        return hashed
    results.update(reloaded=True, max_delta=check.value, adapter_sha256=hashed.value,
                   peak_mib=torch.cuda.max_memory_allocated() / 2**20)
    if cfg.relevance:
        heldout = diagnose(trial, net, rows, cfg.steps)
        if isinstance(heldout, Failure):
            return heldout
        results['test_final'] = heldout.value
    return Success(results)


def train(trial: Trial, data: tuple[Sample, ...]) -> Result[Row]:
    """模型只从指定本地目录读取，逐项返回数据、设备与存储问题。"""
    def perform() -> Result[Row]:
        """按本次运行的参数解释读写、模型和计时操作。"""
        cfg = trial.cfg
        rows = encode_all(trial, data)
        if isinstance(rows, Failure):
            return rows
        start = time.monotonic()
        net = load(trial.model, cfg.dtype, cfg.rank, cfg.alpha, cfg.last, cfg.seed)
        if isinstance(net, Failure):
            return net
        trial.log('setup/load_seconds', time.monotonic() - start, 0)
        return fit(trial, net.value, rows.value)

    return capture_result('train', perform, RuntimeError, OSError, ValueError, TypeError, ImportError)


def reload_check(net: Network, initial: Path, final: Path, row: Record) -> Result[float]:
    """将重新加载时的张量错误转换为结果。"""
    return capture_result(
        'reload_check', lambda: _reload_check(net, initial, final, row),
        RuntimeError, TypeError, ValueError,
    )


def fit(trial: Trial, net: Network, rows: tuple[Record, ...]) -> Result[Row]:
    """将优化器、设备与写入错误转换为结果。"""
    return capture_result('fit', lambda: _fit(trial, net, rows),
                          RuntimeError, OSError, TypeError, ValueError, IndexError)
