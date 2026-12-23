"""在干净镜像内准备离线评分包，只在终端结束解题后复制进去。"""

import hashlib
import subprocess
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

from forum.terminal.result import Failure, Result, Success, capture_result

from .docker import _argv, _env
from .recipe import recipe


@dataclass(frozen=True)
class Bundle:
    """临时目录仅包含依赖和离线入口，整个任务共用，结束后删除。"""

    path: Path
    script_sha256: str


def _prepare(task: Path, image: str, temp: Path) -> Result[Bundle]:
    """构建上下文只含生成的 Dockerfile，导出目录与题面目录隔离。"""
    adapted = recipe((task / 'tests/test.sh').read_text(encoding='utf8'))
    if isinstance(adapted, Failure):
        return adapted
    context, dest = temp / 'build', temp / 'export'
    context.mkdir()
    (context / 'Dockerfile').write_text(adapted.value.dockerfile(image), encoding='utf8')
    args = ('build', '--output', f'type=local,dest={dest}', str(context))
    built = subprocess.run(_argv(str(temp), args), env={**_env(), 'DOCKER_BUILDKIT': '1'},
                           stdin=subprocess.DEVNULL, timeout=3600, check=False)
    if built.returncode or not (dest / '.runtime').is_dir():
        return Failure('dependencies', f'Docker could not export verifier dependencies for {task.name}')
    script = adapted.value.script.encode()
    (dest / 'offline.sh').write_bytes(script)
    return Success(Bundle(dest, hashlib.sha256(script).hexdigest()))


def with_bundle(task: Path, image: str, run: Callable[[Bundle], Result[int]]) -> Result[int]:
    """只在依赖齐备后运行四个条件，并在成功或失败时回收本地副本。"""
    def execute() -> Result[int]:
        """管理构建与评分共用的临时目录。"""
        with TemporaryDirectory() as tmp:
            result = _prepare(task, image, Path(tmp))
            if isinstance(result, Failure):
                return result
            return run(result.value)

    return capture_result('dependencies', execute, OSError, ValueError, subprocess.TimeoutExpired)
