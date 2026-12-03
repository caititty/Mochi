# Phase 3 真实测试报告

日期：2026-11-28（Asia/Shanghai）。范围：Agent 与 Mock 语音软件链路、可选 HTTP 适配合同。当前不包含真实模型质量、麦克风声学或实体设备验收。

## 结果

| 检查 | 实际结果 |
|---|---|
| Python pytest | **140 passed，0 failed，0 warning**，最终一次 2.55 s |
| Node 录音 Worklet 测试 | **2 passed**，覆盖 16 kHz / 48 kHz 输入的分帧、基础重采样、静音监听输出及停止刷新 |
| TypeScript noEmit / Vite build | 通过，Worklet 独立构建为本地 JS 资源 |
| Ruff check / format check | 通过 |
| uv sync --locked --offline | 通过；复用现有依赖，没有增加模型或音频基础设施 |
| 基础 smoke | 文本与触摸闭环仍通过；触摸不调用模型 |
| 真实 TCP HTTP / WebSocket | 页面可访问，health phase=3，带 Turn ID 的 PCM / ASR / Agent / TTS / ACK 闭环通过 |

最终 JUnit 为 `evaluation/phase3-junit.xml`，包含原有 102 项和本轮 38 项新增测试：Agent/语音基础 23 项、HTTP 合同 7 项、语音 WebSocket 8 项。前端 2 项使用 Node VM 运行 Worklet 代码；它们不等于浏览器实际麦克风测试。

## 重点验证

- 陪伴、知识、私人知识、记忆、实时、动作及提醒规则路由；“为什么小狗会摇尾巴”不触发动作。
- 工作上下文预算及成功后显式提交，工具 Schema/权限拒绝 GPIO 和未经确认的外部动作。
- VAD 有声门槛、静音端点和纯静音不调用 ASR；跨块分句，LLM 与 TTS 并发。
- PCM 长度、字节序、Turn ID 与序号；16 kHz / 48 kHz 输出均保持 8 帧窗口上限，错误 ACK 不增加额度。
- 取消时关闭正在生成的文字和 TTS 流；播放中断后不发送旧轮声音，取消轮不进入工作上下文。
- 迟到输入帧不混入新 ASR；ASR 失败提示文字降级，TTS 失败继续完整文字；最后播放确认超时同样保留已完成文字。
- HTTP SSE 文字/工具参数分片、供应商 usage、WAV multipart、PCM 输出、错误分类与秘密排除。全部由 MockTransport 返回合成响应。

## 真实网络与浏览器

`evaluation/phase3_smoke.py` 启动独立 Uvicorn 子进程，经真实 localhost HTTP/WS 验证：合成 PCM 输入、固定 Mock ASR、6 段流式文本、两句 TTS 共 6 帧静音 PCM、按序 ACK，以及不调用 LLM 的本地时间工具。原始记录在 `evaluation/phase3-smoke.json`，过程日志在 `evaluation/phase3-server.log`。客户端立即确认接收，因此该脚本不是播放或声学延迟测量。

浏览器实际点击“测试语音夹具”，观察到 LISTENING → THINKING / SPEAKING → IDLE，固定 Mock 转写和回复显示正常。Web Audio 真实调度静音节点，通过 ended 回调确认播放；该轮 Provider 计数为 4（ASR、LLM、两次分句 TTS）。

另外实际启用语音输出，在 PCM 播放中点击停止，页面显示“本轮已打断”并停止播放节点。关闭语音输出后查询当前时间，返回本地来源且 Provider 计数不增加。最终页面截图在 `evaluation/phase3-preview.jpg`。

## 修正及边界

回归期间修正了两个边界：48 kHz 输出需同时遵守每帧 6400 字节上限；最后播放确认超时时应保留已完成文字，而非替换为整轮失败。对应测试已加入最终 140 项。

本轮未使用真实 API 密钥或发送付费模型请求。HTTP MockTransport 只验证适配合同，不能代表供应商已联调成功。麦克风入口已实现且仅点击后申请权限，但本轮没有采集真人声音；浏览器降噪/AEC 约束、噪声环境、真实 ASR、TTS 音色和实际扬声器表现仍需独立验证。

情感连续变量、人格编辑、长期记忆、RAG、自主调度、MCP 与真实 Body 联调仍属于后续阶段。协议仍是 0.1-draft，未冻结；当前网络音频为协商式 Mochi PCM，未宣称小智 Opus 端点或 ESP32 即插即用兼容。

本轮临时验证服务结束后关闭。使用时按 README 在终端启动本地服务，再打开模拟器。
