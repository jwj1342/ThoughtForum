"""检查等待的唤醒来源和计时边界。"""

import asyncio
from dataclasses import replace

from forum.terminal.interaction.inbox import Inbox, Room
from forum.terminal.result import Failure, Success
from forum.terminal.rules.turn import Turn
from forum.terminal.settings import Protocol
from forum.terminal.workflow.wait import Waiting


def group() -> Waiting:
    """为测试提供独立的单调时钟和四个接收者。"""
    return Waiting(Room({f'a{i}': Inbox() for i in range(4)}, asyncio.get_running_loop().time))


def test_wakeup(config: Protocol) -> None:
    """确认新帖唤醒不会提前读帖，结束后无需持续等待。"""
    async def run() -> None:
        """覆盖新帖、未读、时限与其余成员退出。"""
        waits = group()
        room = waits.room
        t = Turn('a0', 'C', credit=0)
        end = room.clock() + 1
        job = asyncio.create_task(waits.wait(t, config, end))
        await asyncio.sleep(0)
        room.append('a1', 'news', 1)
        for result in (await job, await waits.wait(t, config, end)):
            assert isinstance(result, Success) and result.value.reason == 'unread'
        assert room.boxes['a0'].cursor == 0
        room.read('a0', 1, 1, 2)
        result = await waits.wait(t, config, room.clock() + .003)
        assert isinstance(result, Success) and result.value.reason == 'deadline'
        assert isinstance(await waits.wait(replace(t, arm='free'), config, end), Failure)
        job = asyncio.create_task(waits.wait(t, config, end))
        await asyncio.sleep(0)
        for peer in ('a1', 'a2', 'a3'):
            room.close(peer, 'finished')
        result = await job
        assert isinstance(result, Success) and result.value.reason == 'peers_finished'

    asyncio.run(run())


def test_all_waiting(config: Protocol) -> None:
    """覆盖反复等待、部分退出、全部等待、取消和累计限额。"""
    async def run() -> None:
        """在等待期限外设置硬性测试时限。"""
        waits = group()
        room = waits.room
        t = Turn('a0', 'C', credit=0)
        end = room.clock() + 10
        for n in (4, 3):
            jobs = (waits.wait(replace(t, actor=f'a{i}'), config, end) for i in range(n))
            results = await asyncio.wait_for(asyncio.gather(*jobs), .5)
            assert all(isinstance(r, Success) and r.value.reason == 'all_waiting' for r in results)
            assert not waits.released and not waits.active
            room.close('a3', 'finished')
        job = asyncio.create_task(waits.wait(t, config, end))
        await asyncio.sleep(0)
        job.cancel()
        await asyncio.gather(job, return_exceptions=True)
        assert job.cancelled() and not waits.active and not waits.released
        near = replace(t, elapsed_wait=config.trial.wait_total - .01)
        result = await waits.wait(near, config, end)
        assert isinstance(result, Success) and result.value.reason == 'timeout'
        assert isinstance(await waits.wait(replace(t, waits=config.trial.wait_calls), config, end), Failure)
        assert isinstance(await waits.wait(replace(t, elapsed_wait=config.trial.wait_total), config, end), Failure)

    asyncio.run(run())
