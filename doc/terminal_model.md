# 终端实验的模型服务

[终端实验](terminal.md)通过 OpenAI 兼容的对话接口发送题面、历史消息和工具说明。模型返回调用请求，实验程序在对应的独立终端执行命令。使用外部服务时，题面、论坛内容和命令输出都会发送给服务方。

## 接入配置

将[示例配置](../experiments/terminal/model.example.toml)复制为 `experiments/terminal/model.local.toml`。普通服务需要修改前三项。

- `base_url` 是接口根地址，通常以 `/v1` 结尾。程序追加 `/chat/completions`。远程服务应使用 HTTPS，客户端不读取代理环境变量。
- `model` 是服务公布的模型名。
- `api_key_env` 是当前环境中存放密钥的变量名。文件只填名称，密钥在启动前另行设置。

服务应支持工具调用，返回一条候选回复，并在 `usage` 中提供 `prompt_tokens` 和 `completion_tokens`。`window` 是上下文总长度，`max_tokens` 是给回复预留的词元数。程序保留完整对话，不截断输入。

`temperature` 和 `top_p` 控制采样。服务支持时可设置 `reasoning_effort` 指定推理强度，或设置 `enable_thinking` 向聊天模板传递思考开关。普通服务保留 `render = false`，由生成结果报告输入长度。只有服务提供 `/chat/completions/render` 并返回 `token_ids` 时才启用 `render`，从而在生成前检查长度。

## 本机服务示例

在另一个环境安装支持工具调用的 vLLM。启动前将 `TERMINAL_MODEL_API_KEY` 设为本地服务和客户端共用的密钥。下面的模型名和地址对应示例配置，不是先导结果使用的模型。

```bash
vllm serve Qwen/Qwen3-4B --host 127.0.0.1 --port 8000 \
  --api-key "$TERMINAL_MODEL_API_KEY" --max-model-len 32768 \
  --enable-auto-tool-choice --tool-call-parser hermes --reasoning-parser qwen3
```

在已安装终端依赖且能访问 Docker 的客户端环境中运行例题，检查工具调用和评分。与模拟示例不同，真实模型可能答错。

```bash
bash experiments/terminal.sh --model experiments/terminal/model.local.toml \
  --docker --out runs/model-example
```
