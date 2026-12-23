"""解析模型回复，并区分上下文超限与服务故障。"""

from dataclasses import dataclass

from pydantic import BaseModel, Field

from forum.terminal.result import Failure, Result, Success, capture

from .request import Object, Request, Transport


class Function(BaseModel):
    """保留工具名与原始参数，参数内容交给动作规则验证。"""

    name: str
    arguments: str


class Call(BaseModel):
    """工具调用和回执使用同一编号。"""

    id: str
    function: Function
    type: str = 'function'


class Message(BaseModel):
    """兼容独立思考字段和模板内嵌思考文字。"""

    content: str | None = None
    reasoning: str | None = None
    reasoning_content: str | None = None
    tool_calls: tuple[Call, ...] | None = None

    def history(self) -> Object:
        """保留完整回复供后续请求使用。"""
        return {'role': 'assistant', **self.model_dump(mode='json', exclude_none=True)}

    def thought(self) -> bool:
        """只在收到非空思考文本时返回真。"""
        prefix, tag, _ = (self.content or '').partition('</think>')
        return bool((self.reasoning or '').strip() or (self.reasoning_content or '').strip()
                    or (tag and prefix.split('<think>')[-1].strip()))


class Choice(BaseModel):
    """记录模型消息及生成结束方式。"""

    message: Message
    finish_reason: str


class Usage(BaseModel):
    """保存服务计量的输入和输出词元数。"""

    prompt_tokens: int = Field(gt=0)
    completion_tokens: int = Field(ge=0)


class Reply(BaseModel):
    """只接受单条候选回复和对应词元数。"""

    choices: tuple[Choice] = Field(min_length=1, max_length=1)
    usage: Usage


@dataclass(frozen=True)
class Exchange:
    """合并已知的输入长度和模型结果。"""

    tokens: int | None
    reply: Result[Reply]


async def exchange(service: Transport, wire: Request) -> Exchange:
    """有预检时先拒绝超限请求，否则生成后读取服务计量。"""
    size = await service.render(wire.body)
    if isinstance(size, Failure):
        return Exchange(None, size)
    n = size.value
    if n is not None and n <= 0:
        return Exchange(n, Failure('provider_error', 'Invalid render length'))
    if n is not None and n > wire.limit:
        return Exchange(n, Failure('context_limit', f'{n} > {wire.limit}'))
    raw = await service.generate(wire.body)
    if isinstance(raw, Failure):
        return Exchange(n, raw)
    reply = capture('provider_error', lambda: Reply.model_validate_json(raw.value, strict=True), ValueError)
    if isinstance(reply, Failure):
        return Exchange(n, Failure('provider_error', 'Invalid completion response'))
    usage = reply.value.usage
    prompt = usage.prompt_tokens
    if (n is not None and prompt != n) or usage.completion_tokens > wire.reserve:
        return Exchange(n if n is not None else prompt, Failure('provider_error', 'Inconsistent token usage'))
    if prompt > wire.limit:
        return Exchange(prompt, Failure('context_limit', f'{prompt} > {wire.limit}'))
    return Exchange(prompt, Success(reply.value))
