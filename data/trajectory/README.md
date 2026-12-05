# ThoughtForum 实验轨迹

数据包含 Qwen3.5-9B 在 Terminal-Bench 2 和 Terminal-Bench 3 上的 8 组实验。每组 15 题，每题 4 次尝试，共 480 份 UTF-8 JSON。文件名由题目简称、轮次和 agent 序号组成，例如 fix-git__r00__a00.json。manifest.json 提供分组、源批次和文件校验值，trajectory.schema.json 定义统一格式。

## Terminal-Bench 2

1. 四个 agent 并发作答，共享论坛。该批次的模型侧工具回传字段为空；原始转录保留运行时的工具记录。
2. 四个 agent 并发作答，共享论坛并自主读写。工具回传包含终端输出、退出码和论坛回执。
3. 四个 agent 并发作答，共享论坛。开场提示鼓励 agent 交流进展、协作解题。
4. 每题进行四次独立作答，每次由一个 agent 完成。

## Terminal-Bench 3

1. 四个 agent 并发作答，共享论坛。开场提示鼓励协作，回合数或上下文用量达到 25%、50%、75% 时触发预算提醒。
2. 每题进行四次独立作答，每次由一个 agent 完成。
3. 四个 agent 并发作答，共享论坛并自主读写。
4. 四个 agent 并发作答，共享论坛。工具网关默认将工具调用参数发布为论坛帖子。其他 agent 在后续模型请求中收到新帖通知，通过读帖取得正文。

独立作答和自主读写论坛两组采用相同的题目来源：9 题取自原始批次，6 题取自配对补测。预算提醒和工具网关广播两组同样按题目配对：8 题取自原始批次，7 题取自配对重跑。后两组的 120 次尝试均有成功模型响应，其中 117 次有可靠评分，另外 3 次的评分记为 null。

## 轨迹字段

- events 保存原始 OpenHands 事件的顺序、字段和文本。reasoning_segments 汇集从模型输出中识别的思考段，通过从零开始的 event_index 和 source_field 定位原文。提取不到思考段时，该字段为 []。
- forum_events 保存当前 agent 的论坛操作。按 source.forum_log.path 汇合同题同轮的四份记录，再依 line 排序，即可还原共享论坛日志。Terminal-Bench 2 的论坛组和 Terminal-Bench 3 的自主读写论坛组在共享日志中记录帖子编号等元数据；已记录的帖文正文可在 events 中查找。forum_status 通过 captured、no_log_file、disabled 区分有日志、无日志文件和论坛关闭。forum_events 的 [] 代表有日志且当前 agent 的操作数为零；null 对应无日志文件或论坛关闭。
- request_audit 保存预算提醒组和工具网关广播组的逐请求审计，包括注入提示、读帖记录和响应状态。新帖通知和正文读取在审计中分别记录。
- result.score 保存最终评分，0 代表有效零分，null 代表缺少可靠评分。grading_record 保存该次尝试的原始评分记录，attempt_error 单列运行错误。source 记录来源与 SHA-256，路径以 manifest.json 中的 source_root 为基准。
