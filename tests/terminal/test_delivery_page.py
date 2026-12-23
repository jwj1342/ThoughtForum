"""检验按编号阅读时的未读数量。"""

from forum.terminal.interaction.mailbox import Page, Post, page, publish
from forum.terminal.result import Failure, Success


def test_page() -> None:
    """未读分页、越界、并发新增及空读不产生重复。"""
    posts = tuple(Post(n, 'a0', str(n), n) for n in range(9))
    assert page(posts, 0, 4, 8) == Success(Page(posts[:4], 5, 4))
    for limit in (False, '2', 1.5, 0, 9, None):
        assert isinstance(page(posts, 4, limit, 8), Failure)
    more = publish(posts, 'a1', 'next', 10)
    assert isinstance(more, Success)
    assert page(more.value, 4, 8, 8) == Success(Page(more.value[4:], 0, 10))
    assert page(more.value, 10, 1, 8) == Success(Page((), 0, 10))
    assert isinstance(publish(posts, 'a1', ' ', 11), Failure)
