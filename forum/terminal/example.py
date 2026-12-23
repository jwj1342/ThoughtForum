"""内存示例只识别写入固定答案的动作，不运行命令。"""

from dataclasses import dataclass

from .evidence.evidence import Origin
from .evidence.files import File
from .result import Result, Success
from .workflow.workspace import Score


@dataclass
class Example:
    """每个示例终端各自保存一份答案。"""

    written: bool = False

    @property
    def origin(self) -> Origin:
        """明确标注结果来自内存示例。"""
        return Origin('example', 'memory', 'equals-42', 'demo', (), '')

    async def start(self) -> Result[None]:
        """开始时尚未交付。"""
        self.written = False
        return Success(None)

    async def execute(self, command: str, remaining: float) -> Result[dict[str, object]]:
        """匹配唯一示例动作，其他输入只返回非零状态。"""
        valid = command == r"printf '42\n' > /app/answer.txt" and remaining > 0
        self.written |= valid
        return Success({'exit_code': 0 if valid else 1, 'output': ''})

    async def snapshot(self) -> Result[tuple[File, ...]]:
        """示例无需复制文件。"""
        return Success(())

    async def grade(self) -> Result[Score]:
        """独立判定当前终端是否写入答案。"""
        return Success(Score(self.written, 'demo'))

    async def cleanup(self) -> Result[None]:
        """清空模拟答案。"""
        self.written = False
        return Success(None)
