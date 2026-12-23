"""核对独立编号、交换后的词频和不可辨的负对照。"""

from collections import Counter

from training.forum_lora.corpus.relevance import relevance


def test_relevance() -> None:
    """每一对的工具标签相反，遮挡后输入相同，正常状态只有顺序不同。"""
    rows = relevance()
    assert len({s.key for s in rows}) == len(rows) == 112
    users = [{str(s.messages[1]) for s in rows if s.split == split} for split in ('train', 'dev', 'test')]
    assert len({u for block in users for u in block}) == sum(map(len, users)) == 40
    for a, b in zip(rows[::2], rows[1::2], strict=True):
        assert a.messages[:3] == b.messages[:3] and a.target != b.target
        left, right = (str(s.messages[3]['content']).replace(';', '').split() for s in (a, b))
        assert Counter(left) == Counter(right)
        assert (left == right) == (a.family == 'hidden')
    for a, b in zip(rows[64:80], rows[80:96], strict=True):
        assert a.messages[:3] == b.messages[:3] and a.messages[-1] == b.messages[-1]
