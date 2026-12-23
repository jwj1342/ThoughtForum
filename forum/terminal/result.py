"""定义可组合的成功与失败值；外部异常只在调用边界转换。"""

from collections.abc import Callable, Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Success[T]:
    """携带成功执行的操作返回值。"""

    value: T


@dataclass(frozen=True)
class Failure:
    """携带失败类别及英文诊断信息。"""

    operation: str
    detail: str


type Result[T] = Success[T] | Failure


def bind[T, U](result: Result[T], step: Callable[[T], Result[U]]) -> Result[U]:
    """仅在成功时运行下一步，并原样传播失败。"""
    return result if isinstance(result, Failure) else step(result.value)


def map_result[T, U](result: Result[T], transform: Callable[[T], U]) -> Result[U]:
    """仅映射成功值，保留原始失败。"""
    return bind(result, lambda value: Success(transform(value)))


def traverse[T, U](items: Iterable[T], step: Callable[[T], Result[U]]) -> Result[tuple[U, ...]]:
    """按顺序执行操作并在第一处失败时停止。"""
    values: list[U] = []
    for item in items:
        result = step(item)
        if isinstance(result, Failure):
            return result
        values.append(result.value)
    return Success(tuple(values))


def capture[T](operation: str, effect: Callable[[], T], *expected: type[Exception]) -> Result[T]:
    """只把明确列出的第三方或 I/O 异常转换为结果值。"""
    try:
        return Success(effect())
    except expected as exc:
        return Failure(operation, str(exc) or type(exc).__name__)


def capture_result[T](operation: str, effect: Callable[[], Result[T]], *expected: type[Exception]) -> Result[T]:
    """解释返回结果的外部操作，避免嵌套结果层。"""
    return bind(capture(operation, effect, *expected), lambda result: result)
