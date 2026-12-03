# 0.7.3 真实LLM接入报告

日期：2026-11-30，Asia/Shanghai。请求模型：qwen3.8-omni-flash；请求服务为用户提供的兼容接口。密钥不记入报告、源码或日志，只保存在权限0600、版本控制排除的本机私有配置。

## 真实请求验证

本轮实际进行了三条合成文字请求，没有发送已有记忆、文档或真人音频，没有测试ASR/TTS。

| 验证 | 实际结果 |
|---|---|
| 最小HTTPS/SSE请求 | HTTP200，收到连接成功的文字与[DONE]，19个SSE事件；约1354ms |
| Agent请求 | 携带现有工具描述的普通聊天成功；回复“你好呀，我在这里，安安静静地陪着你。”；LLM调用1次 |
| 完整软件链路 | 本机WebSocket→事件总线→Agent→HTTPS LLM→流式文字→最终行为计划成功；source=api |
| WebSocket实测回复 | “你好呀，今天想和我聊点什么呢？🐾” |
| WebSocket实测耗时 | 1477.79ms，本次观察值，不是模型延迟基准 |
| WebSocket服务用量 | 服务返回input_tokens=1141、output_tokens=48；调用1次 |
| 语音 | 请求虽带speak=true，LLM-only模式仍未调用TTS或产生PCM |

原始本机结果保存在evaluation/live-llm/initial/llm-live.json；该目录排除于版本控制。测试使用临时SQLite，测试服务已停止。这里验证服务按所请求的模型参数提供文字响应，未对底层模型版本、质量或费用作额外推断。

第一条请求的服务用量返回prompt_tokens=59、completion_tokens=36、total_tokens=95；Agent请求返回input_tokens=1048、output_tokens=48。报告使用服务返回值，没有以字符估算替代。没有自动重试这些真实验证请求。

## 最终Mock完整回归

命令：`.venv/bin/mochi evaluate --suite full`，退出码0。

运行ID：`20261130-092711-4ce4f963`。

[自动报告](../evaluation/runs/20261130-092711-4ce4f963/report.md) · [JSON及输入指纹](../evaluation/runs/20261130-092711-4ce4f963/report.json) · [JUnit](../evaluation/runs/20261130-092711-4ce4f963/junit.xml)

| 检查 | 实测 |
|---|---|
| Python | **426 passed，0 failed/error/skipped，5 warnings**；pytest8.96秒 |
| 新增 | 16项LLM-only、私有配置、探针、隐私与语音隔离测试 |
| 前端 | TypeScript/Vite生产构建、Node2项测试通过 |
| Ruff | check与format --check通过，118个Python文件 |
| 网络回归 | 原虚拟设备、Body、Owner与HTTPS/WSS测试均通过 |
| 输入一致性 | 运行前后源码、配置、协议、夹具及锁文件指纹一致；私有配置不进入指纹 |

输入SHA-256：`3e382be2a29a2ce2c156fdd22f1a6da03bc81285cfa516cd1aecebc4342dc411`。5条第三方SWIG DeprecationWarning保留原样。

普通完整回归强制Mock或使用MockTransport，不自动执行真实LLM脚本。真实请求记录与Mock回归分别保存，不能用426项通过来代替真实模型质量评测。

## 实现与运行

- 新增provider.mode=llm，只连接LLM；原http模式仍要求完整ASR/LLM/TTS。
- --env-file显式加载本机私有MOCHI变量，拒绝不安全权限/格式，不执行shell；真实环境优先。
- 页面显示LLM API并禁用未配置的语音，后端同样拒绝录音与合成。
- API失败不切回Mock，私人记忆/文档外发开关保持关闭；私有记忆查询测试没有发出远程模型调用。
- 新增check-llm命令和显式opt-in的llm_live.py，不加入自动回归。
- 密钥扫描确认app/tests/docs/config/protocol/evaluation中没有真实密钥；网页构建未嵌入密钥。

已启动本机使用服务，监听http://127.0.0.1:8000/，provider_mode=llm；该服务用于实际交互，与已清理的临时测试服务区分。它在用户发送文字前不会自动调用模型。重新启动命令与数据范围见 [运行说明](llm-live.md)。

仍未完成：ASR/TTS真实接入、真人音频、此次浏览器GUI交互验证、Opus、小智/实体Body互通、远程部署及双方协议冻结。
