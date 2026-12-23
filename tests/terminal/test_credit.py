"""验证重复自帖和混合页的实际返分。"""


from forum.terminal.interaction.inbox import Inbox, Room
from forum.terminal.result import Success
from forum.terminal.rules.action import Action
from forum.terminal.rules.credit import end_turn, paid, waited
from forum.terminal.rules.turn import Turn, allowed, initial
from forum.terminal.settings import Protocol
from forum.terminal.workflow.forum import apply


def test_history(config: Protocol) -> None:
    """重放六条自帖，确认不再获得信用。"""
    room = Room({'a0': Inbox(), 'a1': Inbox()}, lambda: 1.0)
    t = initial('a0', 'C', config)
    for _ in range(3):
        t = paid(t, config, 'hand')
    for i in range(6):
        assert isinstance(room.append('a0', str(i), 1), Success)
        t = paid(t, config, 'forum_append')
    assert len(room.posts) == 6 and 'hand' not in allowed(t, config)
    for limit, credit in ((4, 0), (2, 0), (1, 1), (3, 2), (4, 2)):
        if limit == 1:
            room.append('a1', 'same', 2)
            room.append('a1', 'same', 3)
            room.append('a0', 'same', 4)
        result = apply(room, t, Action('forum_read', limit=limit), config, 5)
        assert isinstance(result, Success)
        t = paid(t, config, 'forum_read', result.value.peers)
        assert t.credit == credit
    assert 'hand' in allowed(t, config) and paid(t, config, 'hand').credit == 1


def test_stall(config: Protocol) -> None:
    """两次空转后合法等待会重置计数，三次连续空转才停止。"""
    t = Turn('a0', 'C', credit=0)
    for _ in range(2):
        t = end_turn(t, t, config, False)
    t = end_turn(t, waited(t, 1), config, True)
    assert not t.stalls and not t.spent and t.credit == 0
    for _ in range(3):
        assert not t.stop
        t = end_turn(t, t, config, False)
    assert t.stop == 'zero_confidence_stall'
