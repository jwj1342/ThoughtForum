"""将固定版本评分脚本中的安装步骤移入单独的构建阶段。"""

import re
import shlex
from dataclasses import dataclass

from forum.terminal.result import Failure, Result, Success

_PREFIX = '/tests/.runtime'
_ENV = (f'UV_CACHE_DIR={_PREFIX}/cache UV_PYTHON_INSTALL_DIR={_PREFIX}/python '
        'UV_PYTHON_PREFERENCE=only-managed UV_LINK_MODE=copy')
_START = 'COPY --from=ghcr.io/astral-sh/uv:0.9.5 /uv /uvx /tests/.runtime/'


@dataclass(frozen=True)
class Recipe:
    """构建指令只准备依赖，评分入口保留原测试参数和奖励分支。"""

    setup: tuple[str, ...]
    script: str

    def dockerfile(self, image: str) -> str:
        """使用本题的原始镜像构建，仅导出评分依赖。"""
        lines = (f'FROM {image} AS deps', 'USER 0:0', f'RUN mkdir -p {_PREFIX}', *self.setup,
                 'FROM scratch', f'COPY --from=deps {_PREFIX}/ /.runtime/')
        return '\n'.join(lines) + '\n'


def _uv(source: str) -> Result[Recipe]:
    """预装与原命令相同的 Python 环境，运行时只读本地依赖。"""
    script = source[source.index('if [ "$PWD"'):]
    before, command = script.split('uvx ', 1)
    flags, tests = command.split('pytest --ctrf ', 1)
    args = shlex.split(flags.replace('\\\n', ' '))
    setup = [_START, f'ENV {_ENV}']
    runtime = [f'export {_ENV} UV_OFFLINE=1']
    packages = next(line.split()[4:] for line in source.splitlines() if line.startswith('apt-get install -y curl'))
    if packages:
        if packages not in (['python3-pillow'], ['git', 'libgl1']):
            return Failure('dependencies', 'Unknown system packages')
        deb = f'{_PREFIX}/deb'
        install = f'if ls {deb}/*.deb >/dev/null 2>&1; then dpkg -i {deb}/*.deb || exit 1; fi'
        setup.append(f'RUN mkdir -p {deb}/partial && apt-get update '
                     f'&& apt-get -o Dir::Cache::archives={deb} --download-only install -y {shlex.join(packages)} '
                     f'&& {install}')
        runtime.append(install)
    if 'mobile_sam.pt' in before:
        commit = re.search(r"COMMIT_HASH='([0-9a-f]{40})'", before)
        if not commit:
            return Failure('dependencies', 'Missing MobileSAM revision')
        args = [s.replace('${COMMIT_HASH}', commit[1]) for s in args]
        url = 'https://github.com/ChaoningZhang/MobileSAM/raw/master/weights/mobile_sam.pt'
        setup.append(f'ADD {url} {_PREFIX}/mobile_sam.pt')
        before = before.replace(f'curl -L -o mobile_sam.pt {url}', f'cp {_PREFIX}/mobile_sam.pt . || exit 1')
    call = f'{_PREFIX}/uvx {shlex.join(args)} pytest'
    setup.extend((f'RUN {call} --version', f'RUN --network=none UV_OFFLINE=1 {call} --version'))
    runtime.append(before + call + ' --ctrf ' + tests)
    return Success(Recipe(tuple(setup), '\n'.join(runtime)))


def recipe(source: str) -> Result[Recipe]:
    """仅支持题单已核对的 uvx 和系统 Python 两种评分入口。"""
    pip = 'pip install pytest==8.4.1 pytest-json-ctrf==0.3.5 --break-system-packages'
    if pip in source and "python -m pytest --ctrf " in source:
        setup = (f'RUN {pip.replace("pip install", "pip install --target " + _PREFIX + "/site")}',)
        return Success(Recipe(setup, source.replace(pip, f'export PYTHONPATH={_PREFIX}/site:$PYTHONPATH')))
    try:
        return _uv(source)
    except (ValueError, StopIteration):
        return Failure('dependencies', 'Unsupported verifier installer')
