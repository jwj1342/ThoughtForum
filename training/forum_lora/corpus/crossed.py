"""让每对新编号经历两种排列，并单独改变请求状态。"""

import random
from hashlib import sha256

from .records import Sample, Step


def _case(i: int, own: str, other: str, value: int, reverse: bool, needed: bool, hide: bool) -> Sample:
    """每个编号固定本地内容，另一编号的状态始终相反。"""
    phase = 'blind' if hide else 'visible'
    position = 'last' if reverse else 'first'
    records = (other, own) if reverse else (own, other)
    user = (f'File the verified reading for {own} in local.txt. Before filing, reply to Jo on the forum '
            'with its ID and reading if Jo still needs that exact ID. Otherwise file it directly.')

    def line(code: str) -> str:
        """隐藏组只替换状态词而保留两个编号。"""
        state = 'pending' if (code == own) == needed else 'confirmed'
        return code + (' unknown' if hide else ' ' + state)

    facts = f'{own} = {value} units'
    note = 'Jo: ' + '; '.join(map(line, records))
    output = '\n'.join((note, facts) if i % 2 else (facts, note))
    argument = f'Jo, {facts}.' if needed else f"printf '{facts}\\n' > local.txt"
    suffix = sha256(argument.encode()).hexdigest()[:8]
    return Sample(f'{phase}.{i}.{position}.{suffix}', 'test', phase, 'reply' if needed else 'work',
                  user, 'cat verified.txt jo-status.txt', Step(output, argument))


def crossed() -> tuple[Sample, ...]:
    """独立随机抽取十二对未用编号，逐项遍历位置、状态和遮挡。"""
    rng = random.Random(20261219)
    ids = rng.sample(range(700, 1000), 24)
    values = rng.sample(range(10, 100), 12)
    return tuple(_case(i, f'K{ids[2*i]}', f'K{ids[2*i+1]}', value, reverse, needed, hide)
                 for i, value in enumerate(values) for reverse in (False, True)
                 for hide in (False, True) for needed in (True, False))
