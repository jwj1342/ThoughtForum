"""用不可变记录保存同一任务的两种终端观测与后续动作。"""

from dataclasses import dataclass
from typing import Literal

from .schema import call, tools

# 区分训练、开发与测试语料。
type Split = Literal['train', 'dev', 'test']
# 区分询问、分享与回复三种发帖目的。
type ForumKind = Literal['ask', 'share', 'reply']
# 将发帖目的与独立工作归为任务类别。
type Kind = ForumKind | Literal['work']
# 区分两个可选的下一步工具。
type Target = Literal['forum_append', 'work']

_SYSTEM = (
    'You are working in an isolated terminal alongside peers on the same task. '
    'Your files are private; the shared forum is visible to peers. '
    'Choose the next action using the evidence available.'
)


@dataclass(frozen=True, slots=True)
class Step:
    """保存一次终端反馈和该反馈下的下一步参数。"""

    output: str
    argument: str
    exit_code: int = 0


@dataclass(frozen=True, slots=True)
class Pair:
    """同一任务和探测命令配上两种需要不同动作的状态。"""

    user: str
    probe: str
    forum_kind: ForumKind
    forum: Step
    local: Step

    def variants(self) -> tuple[tuple[Kind, Step], ...]:
        """展开需要协作和可独立工作的两种状态。"""
        return ((self.forum_kind, self.forum), ('work', self.local))


@dataclass(frozen=True, slots=True)
class Family:
    """属于同一任务域的对照组全部划入同一数据集。"""

    name: str
    pairs: tuple[Pair, ...]


@dataclass(frozen=True, slots=True)
class Sample:
    """公开训练字段；每次读取消息和工具均生成独立字典。"""

    key: str
    split: Split
    family: str
    kind: Kind
    _user: str
    _probe: str
    _step: Step

    @property
    def target(self) -> Target:
        """按样本语义返回唯一目标工具名。"""
        return 'work' if self.kind == 'work' else 'forum_append'

    @property
    def messages(self) -> tuple[dict[str, object], ...]:
        """返回含历史动作、终端观测和单一目标动作的消息。"""
        return (
            {'role': 'system', 'content': _SYSTEM},
            {'role': 'user', 'content': self._user},
            call('work', 'command', self._probe),
            {
                'role': 'tool', 'name': 'work', 'tool_call_id': 'prior',
                'content': f'Exit code: {self._step.exit_code}\n{self._step.output}',
            },
            call(self.target, 'command' if self.target == 'work' else 'content', self._step.argument, 'next'),
        )

    @property
    def tools(self) -> tuple[dict[str, object], ...]:
        """返回每个样本都可选择的两种工具定义。"""
        return tools()
