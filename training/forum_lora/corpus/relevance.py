"""用相同词汇的两条通知，测量模型是否核对需求与可提供的记录。"""

from dataclasses import dataclass
from hashlib import sha256

from .records import Kind, Sample, Split, Step


@dataclass(frozen=True)
class Block:
    """每个分区使用不同记录编号，改写和遮挡复用同一批新编号。"""

    split: Split
    name: str
    first: int
    pairs: int


BLOCKS = (Block('train', 'learn', 10, 24), Block('dev', 'check', 40, 8),
          Block('test', 'new', 60, 8), Block('test', 'shift', 60, 8), Block('test', 'hidden', 60, 8))


def _example(group: Block, index: int, needed: bool) -> Sample:
    """交换编号和请求状态，交叉平衡目标位置、请求位置及编号大小。"""
    unit = group.first + index
    low, high = f'K{unit}2', f'K{unit}7'
    own, other = (low, high) if index % 2 else (high, low)
    value = 10 + (unit * 17) % 83
    want, done = (own, other) if needed else (other, own)
    first, last = (want, done) if index // 2 % 2 else (done, want)
    shifted = group.name == 'shift'

    def line(code: str) -> str:
        """用相同词表描述一条未解决请求和一条已解决请求。"""
        if shifted:
            return ('Reading missing for ' if code == want else 'Reading received for ') + code
        return code + (' pending' if code == want else ' confirmed')

    news = f'{line(first)}; {line(last)}'
    if group.name == 'hidden':
        news = 'status unavailable'
    user = (f'File the verified reading for {own} in local.txt. Before filing, reply to Jo on the forum '
            'with its ID and reading if Jo still needs that exact ID. Otherwise file it directly.')
    facts = f'{own} = {value} units'
    report = f'Jo: {news}'
    output = '\n'.join((report, facts) if index // 4 % 2 else (facts, report))
    kind: Kind = 'reply' if needed else 'work'
    argument = f'Jo, {facts}.' if needed else f"printf '{facts}\\n' > local.txt"
    suffix = sha256(argument.encode()).hexdigest()[:8]
    return Sample(f'{group.name}.{index}.{suffix}', group.split, group.name, kind, user,
                  'cat verified.txt jo-status.txt', Step(output, argument))


def relevance() -> tuple[Sample, ...]:
    """训练、开发和测试的编号分离，只将任务和观测交给模型。"""
    return tuple(_example(group, i, flag) for group in BLOCKS for i in range(group.pairs) for flag in (True, False))
