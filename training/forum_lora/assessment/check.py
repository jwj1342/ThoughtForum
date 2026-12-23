"""独立加载开发集选定的最终权重，分别测量三份留出数据。"""

from forum.terminal.result import Failure, Result, Success, capture_result

from ..adapter import load
from ..corpus import Sample
from ..learning.encoding import encode_all, tokenizer
from ..learning.measure import evaluate
from ..learning.schema import Row, Trial
from ..sources import verified
from .rollout import score


def _assess(trial: Trial, data: tuple[Sample, ...]) -> Result[Row]:
    """每次只记录基座或一个适配器的结果，两者使用相同前缀。"""
    cfg = trial.cfg
    features = encode_all(trial, data)
    if isinstance(features, Failure):
        return features
    net = load(trial.model, cfg.dtype, cfg.rank, cfg.alpha, cfg.last, cfg.seed)
    if isinstance(net, Failure):
        return net
    network = net.value
    if trial.sources:
        source = verified(trial.sources[0])
        if isinstance(source, Failure):
            return source
        setup = network.restore(source.value)
    else:
        setup = network.set_enabled(False)
    if isinstance(setup, Failure):
        return setup
    t = tokenizer(trial.model)
    if isinstance(t, Failure):
        return t
    rows = features.value
    outcomes: Row = {}
    if len(rows) != 24 or len({r.key for r in rows}) != 24 or any(r.split != 'test' for r in rows):
        return Failure('assessment', 'unexpected holdout')
    for label, part in (('heldout', rows[:8]), ('original', rows[8:16]), ('rewrite', rows[16:])):
        forced = evaluate(trial, network, part, 0, label)
        if isinstance(forced, Failure):
            return forced
        generated = score(trial, network, t.value, part, label, cfg.limit)
        if isinstance(generated, Failure):
            return generated
        outcomes[label] = {'decision': forced.value, 'generation': generated.value}
    return Success(outcomes)


def assess(trial: Trial, data: tuple[Sample, ...]) -> Result[Row]:
    """将评估外部操作错误转换为结果。"""
    return capture_result(
        'assess', lambda: _assess(trial, data),
        RuntimeError, OSError, TypeError, ValueError, ImportError,
    )
