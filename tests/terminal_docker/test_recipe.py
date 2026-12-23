"""使用自建小型脚本核对构建输入和离线执行参数。"""

from pathlib import Path
from subprocess import CompletedProcess

import pytest

from benchmark.terminal.dependencies import Bundle, with_bundle
from benchmark.terminal.recipe import recipe
from forum.terminal.result import Failure, Result, Success

_TEST = 'pytest --ctrf /logs/verifier/ctrf.json /tests/t.py -rA\nexit $?\n'
_SOURCE = ('apt-get install -y curl\nif [ "$PWD" = / ]; then exit 1; fi\n'
           'uvx -p 3.13 -w pytest==8.4.1 ' + _TEST)


def test_recipe() -> None:
    """离线入口保留参数和计分脚本，构建时不读取测试。"""
    result = recipe(_SOURCE)
    assert isinstance(result, Success)
    assert result.value.script.endswith(_TEST) and 'UV_OFFLINE=1' in result.value.script
    assert 'apt-get' not in result.value.script and '/tests/t.py' not in result.value.dockerfile('local')
    assert isinstance(recipe('unknown'), Failure)


def test_bundle(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """构建与运行之间只传递临时依赖，使用完毕后清理。"""
    (tmp_path / 'tests').mkdir()
    (tmp_path / 'tests/test.sh').write_text(_SOURCE)
    paths: list[Path] = []

    def build(args: tuple[str, ...], **kwargs: object) -> CompletedProcess[bytes]:
        """确认构建上下文与测试目录分离。"""
        context = Path(args[-1])
        assert [p.name for p in context.iterdir()] == ['Dockerfile']
        assert kwargs['timeout'] == 3600
        (context.parent / 'export/.runtime').mkdir(parents=True)
        return CompletedProcess(args, 0)

    def run(bundle: Bundle) -> Result[int]:
        """读取临时评分入口，确认原脚本未变。"""
        paths.append(bundle.path)
        assert (bundle.path / 'offline.sh').read_text().endswith(_TEST)
        assert (tmp_path / 'tests/test.sh').read_text() == _SOURCE
        return Success(4)

    monkeypatch.setattr('benchmark.terminal.dependencies.subprocess.run', build)
    assert with_bundle(tmp_path, 'local', run) == Success(4)
    assert not paths[0].exists()


def test_system_packages() -> None:
    """构建时准备系统软件包，评分时仅安装本地文件。"""
    adapted = recipe(_SOURCE.replace('curl', 'curl python3-pillow'))
    assert isinstance(adapted, Success)
    build = adapted.value.dockerfile('task')
    assert '--download-only install -y python3-pillow' in build
    assert 'RUN --network=none' in build
    assert 'dpkg -i' in adapted.value.script and 'apt-get' not in adapted.value.script
    assert isinstance(recipe(_SOURCE.replace('curl', 'curl unknown')), Failure)


def test_system_python() -> None:
    """系统解释器在评分阶段直接加载临时依赖目录。"""
    source = 'pip install pytest==8.4.1 pytest-json-ctrf==0.3.5 --break-system-packages\npython -m ' + _TEST
    adapted = recipe(source)
    assert isinstance(adapted, Success)
    assert 'pip install --target' in adapted.value.dockerfile('task')
    assert adapted.value.script.endswith('python -m ' + _TEST)
    assert 'PYTHONPATH=' in adapted.value.script and 'pip install' not in adapted.value.script
