"""检查各组的终端和论坛选择。"""

from forum.terminal.rules.turn import allowed, charge, goal, initial
from forum.terminal.settings import ARMS, Protocol


def test_common(config: Protocol) -> None:
    """确认共同预算与无强制的对照组。"""
    for arm in ARMS:
        t = initial('a0', arm, config)
        assert 'at least one' in goal(t, 'bn-fit-modify')
        for _ in range(40):
            if arm == 'free':
                assert allowed(t, config) == ('work', 'forum_read', 'forum_append')
            t = charge(t, config)
        assert t.stop == 'step_limit' and not allowed(t, config)
