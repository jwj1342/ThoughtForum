"""验证同题配对和未知结果的统计口径。"""

from analysis.terminal.__main__ import Group, Member, summarize


def _group(task: str, arm: str, score: bool | None) -> Group:
    """固定后三条轨迹为零分，单独设置第一条轨迹的成绩。"""
    return Group(task=task, condition=arm, metrics=[
        Member(actor=f'a{i}', score=score if i == 0 else False, published=0, peer_bodies={},
               paid_forum=0, probes_completed=0) for i in range(4)
    ])


def test_paired_results() -> None:
    """相同的通过数可对应不同题目，未运行或缺分的题不参与胜负比较。"""
    groups = {
        ('one', 'free'): _group('one', 'free', True), ('one', 'A'): _group('one', 'A', False),
        ('two', 'free'): _group('two', 'free', False), ('two', 'A'): _group('two', 'A', True),
        ('three', 'free'): _group('three', 'free', False), ('three', 'A'): _group('three', 'A', None),
        ('four', 'free'): _group('four', 'free', False),
    }
    result = summarize(groups, ('one', 'two', 'three', 'four'), ('free', 'A'))
    rows = result['conditions']
    assert isinstance(rows, dict)
    assert rows['free']['passed'] == rows['A']['passed'] == 1
    assert rows['A']['paired'] == rows['A']['unpaired'] == 2
    assert rows['A']['gained'] == rows['A']['lost'] == rows['A']['missing_scores'] == 1


def test_pass_with_missing_score() -> None:
    """一条轨迹通过、另一条缺分时，小组结果为通过。"""
    group = _group('one', 'A', None)
    assert group.passed() is None
    group.metrics[1].score = True
    assert group.passed() is True
