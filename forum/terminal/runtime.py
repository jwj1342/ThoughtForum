"""把模型配置与两套实验的规则和提示词组合成一次独立运行。"""

from functools import partial
from pathlib import Path

from benchmark.terminal import prepare, workspace
from benchmark.terminal.dependencies import Bundle, with_bundle
from model.terminal import Endpoint

from . import conditions, prompts, settings
from .example import Example
from .plan import CONFIG, REVISION, Task, instruction
from .result import Failure, Result, Success
from .wording.prompts import DEFAULT
from .workflow.actor import Case
from .workflow.record import observe
from .workflow.workspace import Workspace


def _case(task: Task, arm: str, text: str, model: Endpoint, out: Path) -> Result[Case]:
    """固定每个条件的工具和消息，模型生成参数由指定端点提供。"""
    cfg: settings.Runtime
    if arm in settings.ARMS:
        delivery = settings.load(CONFIG / 'delivery.toml', model.model)
        if isinstance(delivery, Failure):
            return delivery
        cfg, catalog = delivery.value, DEFAULT
    else:
        strategy = conditions.configuration(arm, model.model)
        if isinstance(strategy, Failure):
            return strategy
        profile = prompts.load(DEFAULT, CONFIG / 'prompts' / f'{arm.lower()}.toml')
        if isinstance(profile, Failure):
            return profile
        cfg, catalog = strategy.value, profile.value
    return Success(Case(task.name, arm, text, cfg, model.transport, out, catalog))


def run_task(task: Task, folder: Path, out: Path, model: Endpoint, docker: bool) -> Result[int]:
    """每题只准备一次镜像，按题单顺序运行，遇到缺分保留已有结果。"""
    text = instruction(task, folder)
    if isinstance(text, Failure):
        return text
    if not docker and (task.name != 'example' or model.kind != 'demo'):
        return Failure('runtime', 'Only the built-in demo can use in-memory workspaces')
    image = prepare(folder) if docker else Success('memory')
    if isinstance(image, Failure):
        return image
    group = partial(_groups, task, folder, out, model, docker, image.value, text.value)
    return with_bundle(folder, image.value, group) if task.digest else group(None)


def _groups(
    task: Task,
    folder: Path,
    out: Path,
    model: Endpoint,
    docker: bool,
    image: str,
    instruction_text: str,
    bundle: Bundle | None,
) -> Result[int]:
    """每组重新创建终端和论坛，复用相同的题目镜像和评分依赖。"""
    for arm in task.arms:
        case = _case(task, arm, instruction_text, model, out / f'{task.name}--{arm}')
        if isinstance(case, Failure):
            return case
        workers: tuple[Workspace, ...] = tuple(
            workspace(folder, image, task.seconds, bundle) if docker else Example() for _ in range(4)
        )
        metadata: dict[str, object] = {
            'endpoint': model.snapshot(),
            'image': image,
            'task_hash': task.digest,
            'revision': REVISION if task.digest else 'example',
            'offline_sha256': bundle.script_sha256 if bundle else None,
            'verifier_seconds': task.seconds,
            'order': list(task.arms),
        }
        result = observe(case.value, workers, metadata)
        if isinstance(result, Failure):
            return result
        print(f'{task.name} {arm}: {result.value.passed()}', flush=True)
    return Success(len(task.arms))
