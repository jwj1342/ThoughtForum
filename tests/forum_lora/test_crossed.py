"""确认状态互换不移动编号，遮挡仅删去状态信息。"""

from training.forum_lora.corpus.crossed import crossed


def test_swap() -> None:
    """逐条检查两个位置、两种状态与相同的遮挡输入。"""
    data = crossed()
    assert len({r.key for r in data}) == len(data) == 96
    for i in range(0, len(data), 4):
        a, b, x, y = data[i:i+4]
        assert x.messages[:-1] == y.messages[:-1] and a.target == x.target != b.target == y.target
        for r in (a, b):
            news = str(r.messages[3]['content'])
            assert news.replace('pending', 'unknown').replace('confirmed', 'unknown') == x.messages[3]['content']
        assert a.messages[3] != b.messages[3]
        if i % 8 == 0:
            assert a.messages[:3] == data[i+4].messages[:3] and a.messages[3] != data[i+4].messages[3]


def test_repeat() -> None:
    """新编号全对、改写全反、遮挡始终发帖时应独立计数。"""
    from training.forum_lora.assessment.prefix import repeat

    assert repeat((1., -1.) * 8 + (-1., 1.) * 8 + (1.,) * 16) == {
        'new': 8, 'shift': 0, 'hidden': 0, 'hidden_delta': 0.,
    }
