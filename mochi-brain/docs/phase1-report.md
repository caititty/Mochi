# Phase 1 真实测试报告

执行日期：2026-11-27（Asia/Shanghai）。范围：本机 Python 3.12.13 / macOS arm64；未连接硬件、付费 API 或真实模型。

## 结果

| 检查 | 实际结果 |
|---|---|
| `pytest --junitxml=evaluation/phase1-junit.xml` | **82 passed，0 failed，0 warning**；终端报告 0.63 s |
| `ruff check app tests evaluation` | All checks passed |
| `ruff format --check app tests evaluation` | 格式检查通过 |
| `mochi smoke --config config/default.yaml` | 两条模拟下行消息；Provider 调用 1 次；触摸调用 Provider 0 次；处理失败 0 次 |
| 独立 Uvicorn 进程 /health | 真实本地 HTTP 200，status=ok，phase=1，provider_mode=mock |
| 独立 Uvicorn 进程 /openapi.json | 真实本地 HTTP 200，包含 /health |
| HTTP 检查进程清理 | 日志确认正常关闭；测试进程已停止 |
| 锁文件与环境 | `uv sync --locked --offline` 可用，无需追加下载 |

HTTP 启动及两次检查合计约 **456.44 ms**，仅是一轮本机服务启动观测，不能用作模型或语音性能结论。

## 测试覆盖

- 配置 10 项：默认值、覆盖顺序、未知字段、非法模式/时限、缺失显式文件、密钥不进入公开配置。
- 事件总线 5 项：顺序、Trace 传播、订阅失败隔离、队列背压、处理超时、关闭及生命周期限制（单项可含多个断言）。
- 基础闭环 5 项：虚拟设备文本/触摸、会话不匹配拒绝、ASGI lifespan、并发 Trace 隔离、结构化日志。
- 协议 51 项：全部 10 类上行和 6 类下行、动作白名单、越界/未知字段、turn 必填、Schema 同步、小智二进制黄金字节及错误长度处理。
- Provider 11 项：六类 Mock、TTS 能力限制、有限重试、流式首块后不重放、总 deadline、外部取消/提前关闭、消费者工作不被悬挂流取消、非瞬态错误与 ASR 不重放。

详见 [JUnit 原始记录](../evaluation/phase1-junit.xml) 与 [评测运行说明](../evaluation/README.md)。

## 实际修正与执行限制

首轮 81 项已通过，但新版 Starlette 的 TestClient 提示 httpx 接口弃用；随后改为 httpx ASGITransport + 显式 lifespan，并显式设置 pytest-asyncio fixture scope。审查流式 deadline 时还修正了跨 `yield` 持有取消上下文可能影响消费者任务的问题，新增回归测试后最终 82 项全部通过且无警告。

受限沙箱最初禁止 PyPI DNS 与 localhost bind。依赖下载和 HTTP 检查均在获得相应执行权限后成功；没有把失败尝试描述为通过。CPU/内存 `sysctl` 被禁止，未作独立核验。

## 尚未验证或实现

本报告没有验证真实 ASR 准确率、LLM 质量、TTS 音色、语义向量效果、实时搜索、麦克风/扬声器、Opus 编解码、AEC、唤醒词或 ESP32 互操作。Python 3.11/3.13 未执行兼容性测试。

WebSocket/网页模拟器、Agent Harness、真正的语音轮次隔离、情感人格、长期记忆、RAG、自主行为调度、设备安全状态闸门和真实 API 适配器均属于后续阶段。`0.1-draft` 协议未与 Body 冻结。预留目录没有被计作已实现模块。
