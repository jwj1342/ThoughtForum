"""声明适配器的本地来源并核对文件摘要。"""

from collections.abc import Sequence
from dataclasses import dataclass
from hashlib import file_digest
from pathlib import Path
from string import hexdigits

from forum.terminal.result import Failure, Result, Success, capture, traverse


@dataclass(frozen=True)
class AdapterSource:
    """以标签、显式文件及预期 SHA-256 指定权重。"""

    label: str
    path: Path
    sha256: str


def digest(path: Path) -> Result[str]:
    """流式计算本地文件摘要，不将文件整体读入内存。"""
    def read() -> str:
        """以二进制方式读取文件内容。"""
        with path.open('rb') as stream:
            return file_digest(stream, 'sha256').hexdigest()

    return capture('file_digest', read, OSError)


def verified(source: AdapterSource) -> Result[Path]:
    """只返回内容与预期摘要一致的来源。"""
    actual = digest(source.path)
    if isinstance(actual, Failure):
        return actual
    if actual.value != source.sha256:
        return Failure('source', f'unexpected digest for {source.label}')
    return Success(source.path)


def select_sources(labels: tuple[str, ...], entries: Sequence[Sequence[str]]) -> Result[tuple[AdapterSource, ...]]:
    """拒绝重名、额外或缺少的来源，并按方案顺序返回。"""
    sources: dict[str, AdapterSource] = {}
    for entry in entries:
        if len(entry) != 3:
            return Failure('source', 'expected LABEL FILE SHA256')
        label, path, sha = entry
        valid_digest = len(sha) == 64 and all(c in hexdigits for c in sha)
        if label not in labels or label in sources or not path or not valid_digest:
            return Failure('source', f'invalid or duplicate source {label}')
        sources[label] = AdapterSource(label, Path(path), sha.lower())
    if set(labels) != set(sources):
        return Failure('source', f'expected source labels: {", ".join(labels)}')
    ordered = tuple(sources[label] for label in labels)
    checked = traverse(ordered, verified)
    return checked if isinstance(checked, Failure) else Success(ordered)
