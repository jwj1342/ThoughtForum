"""加载题目文件，分开构建材料与评分文件。"""

import math
import tomllib
from dataclasses import dataclass
from pathlib import Path
from stat import S_ISDIR, S_ISREG
from uuid import uuid4

from forum.terminal.result import Failure, Result, Success, bind, capture_result

from .docker import build


@dataclass(frozen=True, slots=True)
class Environment:
    """记录 Docker 构建目录与配置时限。"""

    context: Path
    build_seconds: float


def _environment(task: Path) -> Result[Environment]:
    """检查题面与配置，并确认环境目录和 Dockerfile 不是链接。"""
    instruction = (task / 'instruction.md').read_text(encoding='utf8')
    with (task / 'task.toml').open('rb') as source:
        config: object = tomllib.load(source).get('environment', {})
    if not isinstance(config, dict):
        return Failure('task', 'Expected an [environment] table')
    seconds: object = config.get('build_timeout_sec', 1800)
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)) or not math.isfinite(seconds) or seconds <= 0:
        return Failure('task', 'Expected a finite positive build_timeout_sec')
    context = (task / 'environment').absolute()
    if not instruction.strip():
        return Failure('task', 'Empty instruction.md')
    if not S_ISDIR(context.lstat().st_mode) or not S_ISREG((context / 'Dockerfile').lstat().st_mode):
        return Failure('task', 'Expected an environment directory and a regular Dockerfile')
    return Success(Environment(context, float(seconds)))


def prepare(task: Path) -> Result[str]:
    """读取题面与配置，仅以环境目录构建本地镜像。"""
    context = capture_result('task', lambda: _environment(task), OSError, ValueError, OverflowError)
    return bind(context, lambda env: build(env.context, f'thoughtforum-tb2:{uuid4().hex}', env.build_seconds))


def _tests(task: Path) -> Result[Path]:
    """检查评分目录只含常规文件和目录，防止复制链接或特殊文件。"""
    directory = (task / 'tests').absolute()
    if not S_ISDIR(directory.lstat().st_mode) or not S_ISREG((directory / 'test.sh').lstat().st_mode):
        return Failure('tests', 'Expected a tests directory and a regular test.sh')

    def files(path: Path) -> Result[None]:
        """逐层检查评分文件，遇到不支持的类型即停止。"""
        pending = [path]
        while pending:
            for child in pending.pop().iterdir():
                mode = child.lstat().st_mode
                if S_ISDIR(mode):
                    pending.append(child)
                elif not S_ISREG(mode):
                    return Failure('tests', 'Tests must not contain links or special files')
        return Success(None)

    return bind(files(directory), lambda _: Success(directory))


def tests_directory(task: Path) -> Result[Path]:
    """在评分前检查 tests，文件访问错误作为结果返回。"""
    return capture_result('tests', lambda: _tests(task), OSError, ValueError)
