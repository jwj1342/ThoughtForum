"""组内共享的不可变帖子序列及独立阅读位置。"""

from dataclasses import dataclass

from forum.terminal.result import Failure, Result, Success


@dataclass(frozen=True, slots=True)
class Post:
    """帖子编号只在当前小组中有效。"""

    number: int
    author: str
    content: str
    published: float


@dataclass(frozen=True, slots=True)
class Page:
    """一次返回的帖子、尚未读到的篇数及更新后的位置。"""

    posts: tuple[Post, ...]
    remaining: int
    cursor: int


def publish(posts: tuple[Post, ...], actor: str, body: str, now: float) -> Result[tuple[Post, ...]]:
    """在尾部追加一帖，空白内容不产生新编号。"""
    if not body.strip() or len(body) > 8000:
        return Failure('invalid_action', 'Expected 1 to 8000 characters with nonblank content')
    return Success((*posts, Post(len(posts), actor, body, now)))


def page(posts: tuple[Post, ...], cursor: int, limit: object, maximum: int) -> Result[Page]:
    """按编号返回未读正文，越界请求不移动阅读位置。"""
    if type(limit) is not int or not 1 <= limit <= maximum or not 0 <= cursor <= len(posts):
        return Failure('invalid_action', 'Invalid page size or cursor')
    end = min(cursor + limit, len(posts))
    return Success(Page(posts[cursor:end], len(posts) - end, end))
