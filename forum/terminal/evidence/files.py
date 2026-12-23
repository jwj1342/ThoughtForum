"""在限定目录内按显式许可清单读取候选文件。"""

import hashlib
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class File:
    """空内容与缺失文件分别记录。"""

    path: str
    data: bytes | None

    def summary(self) -> dict[str, str | int | None]:
        """将文件状态和摘要写入可复核清单。"""
        if self.data is None:
            return {'path': self.path, 'bytes': None, 'sha256': None}
        return {'path': self.path, 'bytes': len(self.data), 'sha256': hashlib.sha256(self.data).hexdigest()}


def valid(name: str) -> bool:
    """许可路径必须为规范的相对文件名。"""
    item = Path(name)
    return bool(item.parts and not item.is_absolute() and item.as_posix() == name
                and all(not part.startswith('.') for part in item.parts) and '\0' not in name)
