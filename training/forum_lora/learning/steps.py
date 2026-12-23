"""按固定种子对完整任务域内的决策进行小批次更新。"""

import json
import math
import time
from statistics import fmean
from typing import Protocol, cast

import torch

from forum.terminal.result import Failure, Result, Success, capture_result

from ..adapter import Network
from .measure import forward
from .schema import Record, Settings, Trial


class Backward(Protocol):
    """本实验反向传播只使用无参数接口。"""

    def backward(self) -> None:
        """计算标量相对适配器参数的梯度。"""
        ...


class Step(Protocol):
    """固定使用无需重新评价损失的优化器接口。"""

    def step(self) -> object:
        """以累积梯度更新参数。"""
        ...


def optimizer(net: Network, cfg: Settings) -> torch.optim.AdamW:
    """只将适配器参数交给优化器。"""
    return torch.optim.AdamW(net.parameters, lr=cfg.lr, weight_decay=cfg.weight_decay, eps=cfg.eps,
                             betas=cfg.betas, foreach=False)


def _update(trial: Trial, net: Network, opt: torch.optim.AdamW, step: int,
           batch: tuple[Record, ...]) -> Result[dict[str, float]]:
    """对所有目标求样本均值，检查反向传播并记录计算时间。"""
    cfg = trial.cfg
    opt.zero_grad(set_to_none=True)
    torch.cuda.synchronize()
    started = time.monotonic()
    nlls: list[float] = []
    choices: list[float] = []
    for row in batch:
        outcome = forward(net, row)
        if isinstance(outcome, Failure):
            return outcome
        loss = outcome.value
        nlls.append(float(loss.nll.detach()))
        choices.append(float(loss.choice.detach()))
        if not math.isfinite(nlls[-1] + choices[-1]):
            return Failure('loss', f'nonfinite loss at {row.key}')
        objective = (loss.nll + cfg.extra_choice * loss.choice) / len(batch)
        cast(Backward, objective).backward()
        del objective, loss, outcome
    if any(p.grad is None for p in net.parameters):
        return Failure('gradient', f'missing gradient at {step}')
    norm = float(torch.nn.utils.clip_grad_norm_(net.parameters, cfg.clip))
    if not math.isfinite(norm) or (step == 1 and norm == 0):
        return Failure('gradient', f'step={step} norm={norm}')
    cast(Step, opt).step()
    torch.cuda.synchronize()
    seconds = time.monotonic() - started
    count = sum(len(row.ids) - 1 for row in batch)
    targets = sum(len(row.ids) - row.start for row in batch)
    values = {'nll': fmean(nlls), 'choice_nll': fmean(choices), 'grad_norm': norm, 'seconds': seconds,
                  'tokens_per_second': count / seconds, 'targets_per_second': targets / seconds,
                  'peak_mib': torch.cuda.max_memory_allocated() / 2**20,
                  'reserved_mib': torch.cuda.max_memory_reserved() / 2**20}
    for name, value in values.items():
        trial.log('train/' + name, value, step)
    item = dict(step=step, keys=[s.key for s in batch], inputs=count, targets=targets, **values)
    with (trial.out / 'steps.jsonl').open('a') as stream:
        stream.write(json.dumps(item, allow_nan=False) + '\n')
    print('step', step, values, flush=True)
    return Success(values)


def update(trial: Trial, net: Network, opt: torch.optim.AdamW, step: int,
           batch: tuple[Record, ...]) -> Result[dict[str, float]]:
    """将梯度更新和写入错误转换为结果。"""
    return capture_result(
        'update', lambda: _update(trial, net, opt, step, batch),
        RuntimeError, OSError, TypeError, ValueError, ZeroDivisionError,
    )
