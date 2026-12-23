"""验证实际生成比较的分母、配对和无效输出归类。"""

from training.forum_lora.assessment.rollout import counts
from training.forum_lora.learning.schema import Row


def test_pair_denominator() -> None:
    """未完成的一条工具调用应使所在对失败，仍计入总数。"""
    examples: list[Row] = [
        {'key': f'test.{i // 2}.{i % 2}', 'call': {} if i else None, 'ended': i > 0, 'post': i in (1, 2),
         'correct_tool': i > 0}
        for i in range(4)
    ]
    assert counts(examples) == {
        'n': 4, 'parsed': 3, 'ended': 3, 'correct_tool': 3, 'posts': 2, 'pairs': 2, 'both_correct': 1,
        'correct_post': 2, 'correct_work': 1,
    }
