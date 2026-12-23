"""根据会话历史返回可复现的工具调用，不访问网络。"""

from pydantic import BaseModel

from forum.terminal.behavior import Model
from forum.terminal.result import Failure, Result, capture, map_result

from .config import Endpoint
from .response import Call, Choice, Function, Message, Reply, Usage


class HistoryItem(BaseModel):
    """从会话消息中提取工具调用。"""

    role: str
    tool_calls: tuple[Call, ...] | None = None


class ToolName(BaseModel):
    """读取工具描述中的函数名。"""

    name: str


class Tool(BaseModel):
    """读取本轮可用工具名称，不处理工具说明。"""

    function: ToolName


class Dialog(BaseModel):
    """读取模型请求中决定下一步的字段。"""

    messages: tuple[HistoryItem, ...]
    tools: tuple[Tool, ...]


def _dialog(body: bytes) -> Result[Dialog]:
    """将无效模拟输入转换为固定错误。"""
    dialog = capture('provider_error', lambda: Dialog.model_validate_json(body, strict=True), ValueError)
    return Failure('provider_error', 'Invalid demo request') if isinstance(dialog, Failure) else dialog


def _action(dialog: Dialog) -> Function | None:
    """先执行可用命令，按要求发布问题并读取论坛，随后结束。"""
    offered = tuple(tool.function.name for tool in dialog.tools)
    if offered == ('forum_append',):
        return Function(name='forum_append', arguments='{"content":"Could someone verify the sample answer format?"}')
    if offered == ('forum_read',):
        return Function(name='forum_read', arguments='{}')
    previous = tuple(call.function.name for msg in dialog.messages if msg.role == 'assistant'
                     for call in msg.tool_calls or ())
    if 'forum_append' in previous or sum(name in ('work', 'hand') for name in previous) >= 5:
        return None
    command = next((name for name in ('work', 'hand') if name in offered), None)
    if command is None:
        return None
    return Function(name=command, arguments=r'''{"command":"printf '42\\n' > /app/answer.txt"}''')


def _length(dialog: Dialog) -> int:
    """用非零会话消息数模拟输入词元数。"""
    return max(1, len(dialog.messages))


def _reply(dialog: Dialog) -> bytes:
    """生成与普通模型同形的 JSON 回复。"""
    action = _action(dialog)
    if action is None:
        message, reason = Message(content='Done.'), 'stop'
    else:
        call = Call(id=f'demo-{len(dialog.messages)}', function=action)
        message, reason = Message(reasoning_content='Simulated response.', tool_calls=(call,)), 'tool_calls'
    return Reply(choices=(Choice(message=message, finish_reason=reason),),
                 usage=Usage(prompt_tokens=_length(dialog), completion_tokens=1)).model_dump_json().encode()


class DemoService:
    """按每个请求携带的历史独立计算结果，不保存会话状态。"""

    async def render(self, body: bytes) -> Result[int | None]:
        """返回与模拟生成回复一致的输入长度。"""
        size = map_result(_dialog(body), _length)
        return size

    async def generate(self, body: bytes) -> Result[bytes]:
        """返回合成的会话回复，不执行其中的工具调用。"""
        return map_result(_dialog(body), _reply)


def demo() -> Endpoint:
    """构建不需要密钥的模型服务。"""
    model = Model(name='demo', temperature=0.7, top_p=0.95, enable_thinking=True,
                  compaction=False, window=32768, max_tokens=4096)
    return Endpoint(model, DemoService(), 'demo', preflight=True)
