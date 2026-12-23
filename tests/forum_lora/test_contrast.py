"""验证改写对照只更换终端反馈文字，不改变决策目标。"""

from collections import Counter

from training.forum_lora.corpus import samples
from training.forum_lora.corpus.contrast import contrast


def test_contrast_layout() -> None:
    """验证新任务域、测试标签数量和稳定的一对一编号。"""
    rows = contrast()
    assert rows == contrast()
    assert len(rows) == len({row.key for row in rows}) == 16
    original, rewritten = rows[:8], rows[8:]
    originals = {row.family for row in original}
    assert len(originals) == 4 and originals.isdisjoint(row.family for row in samples())
    assert {row.family for row in rewritten} == {f'{family}-rewrite' for family in originals}
    assert {row.split for row in rows} == {'test'}
    for group in (original, rewritten):
        assert Counter(row.target for row in group) == {'forum_append': 4, 'work': 4}
        assert {row.kind for row in group} == {'ask', 'share', 'reply', 'work'}
    for left, right in zip(original, rewritten, strict=True):
        assert left.key.split('.')[0] == left.family
        assert right.key == f'{left.family}-rewrite.{left.key.split(".", 1)[1]}'
        assert len(left.key.split('.')) == len(right.key.split('.')) == 3


def test_contrast_only_tool_text_changes() -> None:
    """检查原话与改写的角色、命令、退出码、工具和目标一致。"""
    rows = contrast()
    for left, right in zip(rows[:8], rows[8:], strict=True):
        assert left.tools == right.tools
        assert (left.kind, left.target) == (right.kind, right.target)
        assert left.messages[:3] == right.messages[:3]
        assert left.messages[-1] == right.messages[-1]
        first, second = left.messages[3], right.messages[3]
        old, new = first.get('content'), second.get('content')
        assert isinstance(old, str) and isinstance(new, str)
        assert old.splitlines()[0] == new.splitlines()[0]
        assert old != new
        assert {k: v for k, v in first.items() if k != 'content'} == {k: v for k, v in second.items() if k != 'content'}


def test_contrast_collaboration_pairs() -> None:
    """检查两种措辞下各任务都有同前缀、相反目标的对照。"""
    rows = contrast()
    for family in {row.family for row in rows}:
        left, right = tuple(row for row in rows if row.family == family)
        assert left.key.rsplit('.', 1)[0] == right.key.rsplit('.', 1)[0]
        assert left.messages[:3] == right.messages[:3]
        assert left.messages[3] != right.messages[3]
        assert {left.target, right.target} == {'forum_append', 'work'}
