# 论坛工具选择训练

实验用合成任务比较 Qwen3.5 何时选择本地工作工具，何时选择论坛发帖工具。LoRA（低秩适配）固定模型原权重，只训练少量附加矩阵。评估程序解析模型生成的调用，核对工具名和参数格式。

## 本地模型和环境

在项目根目录使用独立的 Python 3.12 环境。训练需要 Transformers 5 和支持 CUDA 的 PyTorch。只想检查数据时，可以直接运行[CPU 示例](forum_lora_verify.md)。

```bash
python3.12 -m venv .venv-lora
export PYTHON=.venv-lora/bin/python
"$PYTHON" -m pip install -r training/forum_lora/requirements.txt
experiments/forum_lora.sh device --out runs/lora/device
```

下载指定版本的 Qwen3.5-9B，或将 `MODEL` 改为已下载的完整模型目录。程序从视觉语言模型中只加载文本部分，使用首张可见显卡。每次指定新的输出目录。

```bash
export MODEL="$PWD/../Qwen3.5-9B"
.venv-lora/bin/hf download Qwen/Qwen3.5-9B --local-dir "$MODEL" \
  --revision c202236235762e1c871ad0ccb60c8ee5ba337b9a
experiments/forum_lora.sh run smoke --model "$MODEL" --out runs/lora/smoke
experiments/forum_lora.sh verify runs/lora/smoke
experiments/forum_lora.sh run choice --model "$MODEL" --out runs/lora/choice
```

## 训练方案

用 `experiments/forum_lora.sh run --help` 查看全部名称。参数见[训练方案定义](../training/forum_lora/learning/profiles.py)。

- smoke 执行两步，检查最小训练流程。
- plain、choice、lower 比较标准损失、额外监督工具名的首个差异词元及较低学习率。shallow 只改最后一层注意力，deeper 将配对方案扩大到最后四层。repeat、paired-repeat、deeper-repeat 使用第二个随机种子。
- paired 将同一任务的相反目标放进同一批；context-short、context-mid、context-long 比较输入历史的长度。
- match-2-142、match-2-319、match-4-142、match-4-319 比较反馈与任务相关性，名称末尾两段分别是适配层数和随机种子。

留出数据指训练未使用的任务。独立评估及记录检查见 [论坛工具选择复验](forum_lora_verify.md)。
