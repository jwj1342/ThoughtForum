"""定义实验可选工具、投递方式和模型预算，不在此处选择处理条件。"""

from typing import Literal

from pydantic import BaseModel, ConfigDict

# 仅在服务支持时传递推理强度。
type Effort = Literal['none', 'minimal', 'low', 'medium', 'high', 'xhigh']


class Fixed(BaseModel):
    """参数只读且不接受未知字段。"""

    model_config = ConfigDict(frozen=True, extra='forbid', strict=True)


class Model(Fixed):
    """保留完整会话并单独预留本次输出空间。"""

    name: str
    temperature: float
    top_p: float
    enable_thinking: bool | None = None
    reasoning_effort: Effort | None = None
    compaction: bool
    window: int
    max_tokens: int


class Behavior(Fixed):
    """指定普通工具、发帖投递方式及免费探针的工具顺序。"""

    tools: tuple[str, ...]
    delivery: Literal['off', 'push', 'notice']
    probe_tools: tuple[str, ...] = ()
    complete_system: bool = False


class RuntimeConfig(Fixed):
    """运行器共用的资源上限和条件选择接口。"""

    source: str
    agents: int
    repeats: int
    steps: int
    wall_seconds: int
    probes: tuple[int, ...]
    model: Model

    def behavior(self, arm: str) -> Behavior | None:
        """不为未声明的条件开放任何工具。"""
        return None
