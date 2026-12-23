"""只为资源测量插入一轮较长的合成终端记录。"""

from ..corpus import Sample
from ..corpus.schema import call
from .schema import Row


def messages(sample: Sample, extra: int) -> tuple[Row, ...]:
    """在原探测命令之前加入重复标记，保留任务、观测和参考答案。"""
    original = sample.messages
    if not extra:
        return original
    command = call('work', 'command', 'cat old-status.txt', 'history')
    result: Row = {'role': 'tool', 'name': 'work', 'tool_call_id': 'history',
                   'content': 'Exit code: 0\nArchived status entries:' + ' x' * extra}
    return (*original[:2], command, result, *original[2:])
