# 系统架构与分阶段设计

## 范围与原则

Brain 是本地单进程、模块化的 Python 单体服务。Body 独立负责机械、ESP32 固件、渲染、即时触摸反馈及硬件安全。本项目不产生 GPIO/PWM 控制接口。

FastAPI 管理进程生命周期、HTTP 与 WebSocket 入口；asyncio 管理事件和可取消轮次；Pydantic 统一验证边界。Phase 4 已用标准库 SQLite 保存情绪/人格/偏好标量；Phase 5 已扩展独立 library.sqlite3，使用 FTS5、FAISS、PyMuPDF 和 python-docx。没有引入额外数据库服务或大型模型。

## 目标数据流

```mermaid
flowchart LR
  V[网页虚拟设备] --> G[设备适配层 / WebSocket]
  B[ESP32 Body] --> G
  G --> E[规范事件入口]
  E --> H[Agent Harness / 意图路由]
  E --> T[非语言互动 / 安全事件]
  H --> M[记忆与 RAG / 工具注册]
  H --> P[Provider 策略层 / 六类接口]
  H --> O[行为编排 / 白名单 / 设备校验]
  T --> O
  O --> G
  S[情绪 / 人格 / 自主行为 / 调度] --> H
  S --> O
```

以上是目标架构。**Phase 1 实际流**是 `VirtualDevice.send → Pydantic JSON 往返 → EventBus → foundation.py 回调 → Providers → 下行 Pydantic 校验 → VirtualDevice.receive`。该探针作为回归保留。Phase 2 的实际网页链路见 [Phase 2 设计](phase2.md)，已实现同源 `/ws/device` 和网页模拟器。

## 模块契约与状态

| 模块 | 边界 | 阶段 / 当前状态 |
|---|---|---|
| config / observability | 显式加载配置；无导入时 I/O；结构化元数据日志 | Phase 1 已实现 |
| events | 每订阅一个有界队列、顺序处理、超时、背压 | Phase 1 已实现 |
| gateway | 上下行模型、虚拟内存适配器、Opus 帧格式 | Phase 1–2 已实现；Phase 7 加入独立 Body 认证、能力、遥测与取消适配 |
| providers | 模型协议、Mock、统一调用策略和用量记录 | 已实现 Mock 与可选 HTTP 合同；真实服务尚未联调 |
| agent | 标准事件→意图→上下文→受约束输出；注册工具 | Phase 3 已实现软件链路；真实服务/声学需单独验收 |
| speech | VAD→ASR→流式 LLM→分句→TTS→播放队列 | Phase 3 已实现软件链路；真实服务/声学需单独验收 |
| emotion / persona | 连续变量与衰减 / 稳定配置与场景约束 | Phase 4 已实现 |
| behavior / scheduler | 状态机、低打扰调度、勿扰及提醒 | Phase 4 会话调度 + Phase 5 确认式持久提醒已实现 |
| orchestrator | 高层行为白名单、优先级、资源互斥、结果确认 | Phase 4 已实现优先队列、超时、抢占与分范围取消 |
| memory / storage | 原始消息与结构化候选记忆、冲突更新、删除 | Phase 5 已实现原文、摘录摘要、候选审核、冲突、检索与删除 |
| rag | 文档解析→版本化切块→FTS5 / FAISS→RRF→引用 | Phase 5 已实现，默认本机摘录/哈希向量 |
| tools | Schema、权限、超时和执行日志；后续 MCP 适配 | Phase 5 已绑定记忆/知识/提醒及可选搜索接口；MCP 只读工具桥 |

`foundation.py` 是可移除的基础探针，不冒充 Agent、情感或完整行为编排器。不存在尚未实现却返回成功的业务 API。

## 关键决策

1. **环境隔离**：`mochi-brain/.venv` 与上层 CAD `.venv` 分开；只新增 Brain 子目录。使用现有 Python 3.12，uv 锁定全部依赖。
2. **适配而不绑定**：领域代码只依赖六个 Provider Protocol；`Providers` 包装层应用 deadline、重试和统计。工厂默认 mock；http 必须显式配置独立服务合同，缺失配置启动失败，避免静默外发。
3. **流式安全**：使用总 deadline，首块输出后禁止重放；取消传播并关闭流。调用者提前退出流时必须 `async with aclosing(...)`。调用记录只保留最近 1000 条，`total_calls` 独立累计。当前使用内存记录，不是持久化账单。
4. **事件总线语义**：`publish` 仅确认入队，`drain` 才等待执行。多订阅入队不具备事务性，超时可能已有部分订阅收到消息，禁止盲目重试整个事件。失败计数并保留固定事件名日志；关闭取消工作器并丢弃待处理临时事件。需要持久化的提醒另用 SQLite。
5. **不把流式生成放进长时间事件回调**：Phase 1 短 Mock 回调有处理时限。Phase 2 已由回调登记可取消的会话任务后迅速返回，Phase 3 已接入 Harness 与可取消语音管线；不能靠无限增大总线队列解决实时性。
6. **安全优先级**：目标顺序 `Body 安全停止 > 取消/用户打断 > 主动对话 > 自主行为`。当前实现结构校验、动作白名单、模拟设备状态闸门与单动作互斥，尚无物理设备动作执行；Phase 4 已实现有界优先动作队列与分范围取消。Body 无论收到什么消息都应自行拒绝危险动作。
7. **隐私默认**：不长期保存原始语音；日志不写入提示词、原始音频、Provider 响应或密钥。后续记忆仅保存明确事实与用户确认，推断作为候选；敏感知识库默认禁止外发，且必须同时约束 embedding、rerank、LLM 三处。
8. **情绪不是事实来源**：模拟状态影响表达和行为，不修改检索证据与事实准确性。不使用孤独、痛苦或内疚驱动用户互动。

## 后续验收门槛

- Phase 2（已完成，见测试报告）：同一 WS 入口支持虚拟设备连接、文本与触摸；断开/重连产生新会话；身份和消息限长；网页表情可观察。
- Phase 3（Mock 软件链路已完成）：轮次任务取消、分句播放缓冲、过期音频丢弃、故障降级；真实 API 与麦克风测试单独记录。AEC/唤醒词不以 Mock 结果验收。
- Phase 4（已完成，见 phase4-report.md）：情绪边界与时间衰减测试、人格恢复、状态机安全停止、勿扰与冷却、动作队列冲突测试。
- Phase 5（本机闭环已完成，见 phase5-report.md）：记忆冲突与删除、上下文预算、文档版本索引失效、引用可追溯、敏感文档零外发测试。
- Phase 6（Mock 软件评测已完成，见 phase6-report.md）：固定回归集与可复跑评测，分列 Mock 正确性、真实模型质量与真实音频延迟。
- Phase 7：与 Body 确认协议、能力协商、取消应答、设备限值和断线策略后冻结版本；真实 ESP32 取代虚拟适配器。

## Phase 7 的实际设备链路

本机票据→SimulatorAdapter 与设备凭据/hello→BodyAdapter，均进入同一个有界读写器、EventBus 和 DeviceHub。DeviceProfile 保存广告能力与执行模式；BodyCoordinator 校验上下文、保留未知遥测并处理取消屏障；CompanionCoordinator/编排器按能力与最新设备状态做最终下发检查。没有第二套 Agent 或硬件驱动。

相邻 Body 管理协议的只读快照用于校验和交接，Brain 不产生 BLE/角度/PWM命令。原版小智入口、在线Opus、可信WSS部署与Body本地映射仍未完成；架构图中的实体通路目前只有合成客户端证据。详见 [Phase 7](phase7.md)。

## 本机所有者资料管理（0.7.1）

Owner凭据经loopback、Origin与精确设备身份校验，进入有界的OwnerManager，再复用LibraryRuntime和同一SQLite存储；不创建虚拟Body会话。它是资料管理入口，设备事件仍经过原适配器与EventBus。涉及资料有效性的修改会取消目标设备轮次并清理Agent上下文，管理期间阻止新轮次；安全事件与取消回执继续处理。无新增运行依赖。

## 可选TLS传输（0.7.2）

app.transport在CLI监听前校验证书/密钥，构造最低TLS1.2的SSLContext并传给已锁定的Uvicorn；Owner客户端构造强制验证链和主机名的上下文。默认loopback HTTP保留，非loopback监听需显式TLS。代理头解析关闭，所有本机入口同时校验真实来源及Host/Origin；Body WSS仍走独立设备鉴权和原事件总线。新增真实TLS夹具与回归报告，未部署外部服务。
