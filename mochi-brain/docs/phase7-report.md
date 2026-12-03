# Phase 7 软件联测报告

日期：2026-11-29，Asia/Shanghai；项目版本0.7.0。范围为 Brain 设备接口准备、只读 Body 契约核对与合成 Body 联测。协议保持草案，硬件未验证。

## 最终完整运行

命令：`.venv/bin/mochi evaluate --suite full`，实际退出码0。

运行ID：`20261129-211007-2b2ca02e`。

[自动报告](../evaluation/runs/20261129-211007-2b2ca02e/report.md) · [JSON与输入指纹](../evaluation/runs/20261129-211007-2b2ca02e/report.json) · [JUnit](../evaluation/runs/20261129-211007-2b2ca02e/junit.xml) · [原生Body网络结果](../evaluation/runs/20261129-211007-2b2ca02e/body-network/body-network.json)

| 检查 | 实测结果 |
|---|---|
| Python | **352 passed，0 failed/error/skipped，5 warnings**；pytest 7.68秒 |
| 本阶段新增 | 45项原生Body合同与隔离测试 |
| Ruff | check与format --check通过；101个Python文件 |
| 前端 | TypeScript/Vite生产构建通过；Node 2项通过 |
| 原固定合成集 | 路由、检索、记忆轨迹与5000步状态游走通过；仍为本机哈希/摘录夹具 |
| 虚拟设备网络 | Phase3/4/5合同、4设备32轮、3次语音取消、安全重连、进程重启通过 |
| 原生Body软件网络 | 真实loopback TCP，鉴权、保留身份、PCM帧上限与播放ACK、动作限幅、取消ACK屏障、取消超时断开、新session重连、上下文变化断开通过 |
| 模式与隔离 | Mock；临时凭据/数据库；自建服务进程退出；未调用真实模型或固件 |
| 输入一致性 | 运行前后源码、协议JSON、夹具、配置和锁文件指纹一致 |

源码输入SHA-256：`d82ceb9e0e89be36d3b53ffe067e8aaa7b36c058fc99684152a7e0f5ea977538`。报告的source.files保存逐文件哈希。5条第三方SWIG DeprecationWarning沿用原样，没有隐藏。没有新增运行依赖；项目和锁记录从0.6.0更新至0.7.0，本机离线uv同步成功。

## 关键验证与修复

新增测试覆盖错误密钥/身份、禁用入口、浏览器Origin/明文远程/query拒绝、重复设备、无效能力与严格遥测类型、保留未知值、拒绝模拟器与管理事件、文件上传隔离、动作限幅/不支持点头、实际动作回执与遥测区分、错误取消ACK、ACK超时、重连旧session、epoch/时钟/模式变化、遥测过期/充电/安全锁、PCM拆帧、无屏幕和超大下行、文字与合成内容一致、TTS采样率不支持时文字降级、动作开关与latched事件。

早期TCP语音联测暴露了小帧播放ACK超过统一30帧/秒限制的问题。Body入口现保留每秒400总帧上限，并对非audio_ack的JSON控制单独限制30条；模拟器仍保留原限制。最终完整运行中的Body语音与播放ACK链路通过。

首次新增测试有一处AudioChunk夹具缺少必填codec/simulated，补齐后通过。接入期间原快照JSON往返与严格tuple类型冲突，修复为内部保留Python模型类型、出站统一JSON序列化，并重跑全部原307项测试。最终报告记录当前完整352项结果。

## Body只读核对

命令：`.venv/bin/python evaluation/body_audit.py --output evaluation/phase7-body-audit.json`，退出码0。

[核对结果](../evaluation/phase7-body-audit.json) 表明status/command Schema与示例、gatt.json五份快照与当前Body原件逐字节一致；两份示例通过原Schema，状态示例也通过Brain独立模型。测试直接使用Brain内快照，因此正常回归无需相邻Body目录。

这个passed仅代表文件比对和示例校验通过。报告显式保留protocol_frozen=false、joint_confirmation=false、hardware_tested=false，不将只读审核或合成客户端称为固件兼容性证据。Body的来源鉴权、seq/epoch/本地deadline、动作映射、未审核本地电机限值等仍在交接矩阵中。

## 未完成项

- 双方评审、确认记录与协议冻结；当前Phase7仅完成Brain侧软件准备。
- Body端实际WSS/播放/取消适配及设备所有者管理绑定。
- 可信远程WSS部署、上游小智commit锁定与在线Opus互通。
- 实际麦克风、扬声器、网络切换、硬件动作和安全试验。
- 真实模型质量与声学评测、此次网页GUI交互复核。

具体交接步骤见 [Body契约](../protocol/body-integration.md) 和 [待确认清单](../protocol/body-readiness.json)。本轮没有修改Body源文件或运行其环境，没有向其他开发会话发送消息，没有代签确认。
