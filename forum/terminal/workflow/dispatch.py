"""将论坛批次绑定到具体模型请求并记录未送达原因。"""

from dataclasses import dataclass

from forum.terminal.interaction.inbox import Room
from forum.terminal.prompts import Catalog
from forum.terminal.result import Failure, Result, Success
from model.terminal.request import Object, Transport, request
from model.terminal.response import Reply, exchange

from ..rules.turn import Turn
from ..settings import Runtime
from ..wording.prompts import DEFAULT
from ..wording.tools import tools
from .queue import acknowledge, batch


@dataclass(frozen=True)
class Response:
    """保存供下一轮复用的历史及本次输入证明。"""

    history: tuple[Object, ...]
    proof: Object
    outcome: Result[Reply]


async def dispatch(room: Room, t: Turn, p: Runtime, history: tuple[Object, ...], index: int,
                   service: Transport, prompts: Catalog = DEFAULT) -> Response:
    """同一接收者请求串行提交，不跨请求复用投递确认。"""
    pending = batch(t, room.boxes[t.actor], prompts, p)
    messages = history + pending.messages
    available = tools(t, p, prompts)
    wire = request(p.model, messages, available)
    proof: Object = {'turn': index, 'actor': t.actor, 'step': t.spent, 'credit': t.credit, 'probe': t.probe,
                     'requested_at': room.clock(), 'tools': available, 'enable_thinking': p.model.enable_thinking,
                     'notice': [x.number for x in pending.notices],
                     'body': [x.number for x in pending.bodies + pending.pushed]}
    if isinstance(wire, Failure):
        return Response(history, proof, wire)
    proof['wire_sha256'] = wire.value.digest
    baseline: int | None = None
    if pending.pushed:
        plain = request(p.model, history, available)
        if isinstance(plain, Success):
            measured = await service.render(plain.value.body)
            if isinstance(measured, Success):
                baseline = measured.value
            else:
                proof['measurement_error'] = measured.detail
    result = await exchange(service, wire.value)
    proof.update(input_tokens=result.tokens, received_at=room.clock())
    if baseline is not None and result.tokens is not None:
        proof['delivery_tokens'] = result.tokens - baseline
    if isinstance(result.reply, Failure):
        proof.update(error=result.reply.operation, detail=result.reply.detail)
        return Response(history, proof, result.reply)
    acknowledge(room, t.actor, index, pending)
    reply = result.reply.value
    choice = reply.choices[0]
    proof.update(output_tokens=reply.usage.completion_tokens, thought=choice.message.thought(),
                 finish=choice.finish_reason)
    return Response((*messages, choice.message.history()), proof, result.reply)
