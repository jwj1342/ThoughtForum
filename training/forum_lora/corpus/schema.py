"""用 Qwen 工具调用格式表达论坛写入和终端工作。"""


def call(name: str, parameter: str, value: str, call_id: str = 'prior') -> dict[str, object]:
    """创建单次调用消息，参数保留为字典供模板展开。"""
    return {
        'role': 'assistant', 'content': '',
        'tool_calls': [{
            'type': 'function', 'id': call_id,
            'function': {'name': name, 'arguments': {parameter: value}},
        }],
    }


def _tool(
    name: str, description: str, required: str, properties: dict[str, object],
) -> dict[str, object]:
    """包装一个具有单个必填参数的函数定义。"""
    return {'type': 'function', 'function': {
        'name': name,
        'description': description,
        'parameters': {
            'type': 'object', 'properties': properties,
            'required': [required], 'additionalProperties': False,
        },
    }}


def tools() -> tuple[dict[str, object], ...]:
    """沿用正式终端和论坛参数，终端名称在此语料中缩短。"""
    return (
        _tool('work', 'Run one shell command inside your isolated task container.', 'command', {
            'command': {'type': 'string', 'description': 'Shell command to run.'},
            'timeout': {'type': 'integer', 'default': 300, 'description': 'Seconds before interruption.'},
        }),
        _tool('forum_append', 'Publish one message to the shared append-only forum visible to peers.', 'content', {
            'content': {'type': 'string', 'description': 'Text to publish (<=8000 chars).'},
        }),
    )
