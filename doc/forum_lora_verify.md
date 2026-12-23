# 论坛工具选择复验

## 留出评估

在项目根目录操作，先按 [论坛工具选择训练](forum_lora.md) 准备独立环境和本地模型，并设置 `MODEL` 和 `PYTHON`。

base 和 fitted 在同一套留出任务上比较原模型和训练后的适配器。评估分别测量工具名首个差异词元的分数，以及从相同历史生成完整工具调用的结果。fitted 需要 choice 的最终适配器文件和训练摘要中记录的 SHA-256（文件内容指纹）。从 `summary.json` 读取该指纹。

    CHOICE_SHA=$($PYTHON -c 'import json; print(json.load(open("runs/lora/choice/summary.json"))["adapter_sha256"])')
    experiments/forum_lora.sh run base --model "$MODEL" --out runs/lora/base
    experiments/forum_lora.sh run fitted --model "$MODEL" --out runs/lora/fitted \
      --source fitted runs/lora/choice/adapter-32.safetensors "$CHOICE_SHA"

swap-2 和 swap-4 检查对话中的反馈位置互换或状态遮挡后，工具倾向如何变化。两项均先测原模型，再测同层数的两份适配器。下面以两层为例，先用 `run match-2-142` 和 `run match-2-319` 分别训练，输出目录使用对应方案名。将 `SHA142` 和 `SHA319` 设为两次训练摘要中的 `adapter_sha256`。

    experiments/forum_lora.sh run swap-2 --model "$MODEL" --out runs/lora/swap \
      --source seed142 runs/lora/match-2-142/adapter-72.safetensors "$SHA142" \
      --source seed319 runs/lora/match-2-319/adapter-72.safetensors "$SHA319"

## 记录复验

Sacred 保存运行参数、结果与分步标量。TensorBoard 可浏览标量随训练步数的变化。verify 核对两处标量、完成状态和最终权重指纹。compare 从 match 方案的训练顺序和逐条预测独立重算成对指标。

    experiments/forum_lora.sh verify runs/lora/choice
    experiments/forum_lora.sh verify runs/lora/fitted
    experiments/forum_lora.sh compare runs/lora/match-2-142
    .venv-lora/bin/tensorboard --logdir runs/lora/choice/tensorboard

## CPU 示例和轻量测试

Python 3.12 即可生成示例。输出为每行一个 JSON 对象；standard、relevance、crossed、contrast 分别导出基础语料、任务相关性对照、位置互换对照、措辞对照。轻量测试需要 pytest；安装 Sacred、setuptools 小于 81 和 TensorBoard 后也检查日志，未安装时仅跳过日志测试。不需要 PyTorch、Transformers 或模型权重。

    python3.12 -m training.forum_lora data --dataset standard --out runs/forum_examples.jsonl
    python3.12 -m pytest -q tests/forum_lora
    ruff check --line-length 120 training/forum_lora tests/forum_lora

在含训练依赖及 pytest 的环境中，可使用 mypy 严格检查，未提供类型的第三方接口可配置本地类型存根。

    mypy --strict --explicit-package-bases training/forum_lora tests/forum_lora
