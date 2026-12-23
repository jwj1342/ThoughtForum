"""核对历史长度比较的干预位置。"""

from training.forum_lora.corpus import samples
from training.forum_lora.learning.history import messages


def test_context_only() -> None:
    """长输入仅多一条命令和一条终端返回，其后全部保留。"""
    for s in samples():
        original = messages(s, 0)
        assert original == s.messages
        for size in (1400, 3450):
            long = messages(s, size)
            assert long[:2] + long[4:] == original
            assert long[2]['role'] == 'assistant' and long[3]['role'] == 'tool'
            assert str(long[3]['content']).count(' x') == size
