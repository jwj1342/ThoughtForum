# 四个独立终端上的论坛实验

四个智能体各自在独立终端完成同一道题。它们不能查看同伴的文件，可以按实验条件通过文字论坛交换信息。每组有一个人通过测试，就算小组解出这道题。两套实验分别比较发帖策略和消息送达方式。

## 模拟示例

在仓库根目录使用 Python 3.12。下面的示例使用内存终端和固定回复，不连接模型服务，也不需要 Docker。

```bash
python3.12 -m venv .venv-terminal
source .venv-terminal/bin/activate
python -m pip install -r experiments/terminal/requirements.txt
bash experiments/terminal.sh --suite strategy --out runs/strategy-example
python -m analysis.terminal runs/strategy-example --suite strategy
bash experiments/terminal.sh --suite delivery --out runs/delivery-example
python -m analysis.terminal runs/delivery-example --suite delivery
```

每条启动命令运行四个条件，都会输出四行以 `True` 结尾的结果。模拟模型已知例题答案，不能用这些分数比较方法。每次运行都要指定新的输出目录。

## 一道正式题目

需要支持工具调用的模型服务和本机 Docker。先用[容器例题](terminal_docker.md)检查 Docker。随后获取 Terminal-Bench 2 题库，保持题面、环境和测试文件不变。程序会逐题核对文件摘要。

```bash
git clone https://github.com/harbor-framework/terminal-bench-2.git ../terminal-bench-2
git -C ../terminal-bench-2 checkout --detach 2fd12b88aafdd04a52c298e3940bcb189f9766d6
cp experiments/terminal/model.example.toml experiments/terminal/model.local.toml
```

按[模型服务说明](terminal_model.md)修改副本中的服务地址和模型名。在当前 Bash 会话输入密钥，再运行两套题单都包含的 `bn-fit-modify`。

```bash
read -rs -p 'API key ' TERMINAL_MODEL_API_KEY; echo
export TERMINAL_MODEL_API_KEY
bash experiments/terminal.sh --suite strategy --task bn-fit-modify \
  --tb2 ../terminal-bench-2 --model experiments/terminal/model.local.toml \
  --docker --out runs/strategy-bn
python -m analysis.terminal runs/strategy-bn --suite strategy
```

把 `--task` 的值换成 `all` 可运行整份题单。`strategy` 有 16 题，`delivery` 有 20 题。每题四组依次运行，组内四个终端并行。每个智能体最多使用 40 步和 60 分钟，构建和评分另计。全量运行前请估算服务用量和磁盘空间。

[实验条件和结果字段](terminal_conditions.md)说明如何比较同题结果。[先导结果](terminal_results.md)汇总了已完成的投递实验和工具选择训练。

## 本地测试

在终端实验的虚拟环境中运行。接口测试使用模拟 HTTP 响应，容器测试使用命令替身。真实容器和模型服务需要分别按上面的说明检查。

```bash
python -m pip install pytest mypy ruff
python -m pytest -q tests/terminal tests/terminal_model tests/terminal_docker
mypy --strict --explicit-package-bases forum/terminal model/terminal benchmark/terminal \
  analysis/terminal tests/terminal tests/terminal_model tests/terminal_docker
```
