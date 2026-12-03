# Phase 3：Agent 与可取消语音链路

本文保留该阶段的实现边界；当前情绪、人格及动作调度以 [Phase 4](phase4.md) 为准。

## 当前交付

默认仍使用 Mock。文本开始经过 Agent，音频经过标准设备适配层进入以下链路：

`浏览器 PCM / 测试夹具 → 带 Turn ID 的二进制帧 → EventBus → 有界录音缓冲 → 能量 VAD → ASR → Agent → 流式文本 → 分句队列 → 流式 TTS → PCM 播放窗口 → 浏览器 Web Audio → 播放确认`

新增模块不依赖 FFmpeg、音频驱动安装或本地大模型。PCM 是当前软件联调格式；原有小智 Opus 帧工具保留，未把 PCM 冒充 Opus 或宣称真实 ESP32 已兼容。

## Agent Harness

`agent/harness.py` 将输入标准化为 AgentInput，采用明确规则区分日常陪伴、普通知识、私人知识、历史记忆、实时查询、动作和提醒。触摸在会话规则处理器直接反应，不进入 LLM。

规则路由适合本轮小规模验证，不代表经过语义分类准确率评测。知识问句“为什么小狗会摇尾巴”不会因出现动作词而直接触发动作；明确的“摇摇尾巴”经高层动作工具发出请求，再经过设备安全闸门和白名单。

- 注入温柔、好奇、严谨回答及不以情感施压的稳定 System Prompt；这不是 Phase 4 人格引擎。
- 工作上下文仅在连接内存保留，最多 12 条消息，组装上限 5000 字符；保留完整问答对，预算不足时拒绝过长输入。只有成功完成的回复进入上下文，取消和失败轮次不保存。
- 工具注册具有 Pydantic Schema、权限、2 s 超时及有限调用预算。LLM 仅获只读权限；明确动作请求由专用路由调用高层行为工具。底层 GPIO/PWM 不是可注册设备动作。
- 当前时间是真实本地时间；知识库、长期记忆、实时天气/搜索和持久提醒尚未实现，返回明确未接入信息，没有伪造来源、记忆或调度成功。
- 回复按 text_delta 流式下发，最终结果校验为 BehaviorPlan。工具结果同样纳入响应长度预算；Trace 记录路由和执行阶段。

## 语音与播放

输入只接受已协商 Mochi PCM 的客户端，当前为 16 kHz、单声道、16-bit little-endian、每帧最多 60 ms。每次录音最多 15 s / 480000 字节；原始声音只在本轮内存存在。

VAD 是简单 RMS 阈值 0.015：累计有效声音至少 120 ms 后，连续 600 ms 静音结束输入。只有静音时不调用 ASR。这是基础端点检测，不等于神经 VAD、AEC、唤醒词或复杂噪声下的识别保证。

LLM 生成与 TTS 消费由 asyncio.TaskGroup 并发运行。按中文句末、问号/感叹号、换行或 100 字符上限切句，最多积压 4 句。TTS 风格先映射为 neutral，与 Provider 支持能力一致。

输出帧最多约 100 ms，且不超过 6400 字节。每轮最多 8 帧在途；浏览器完成每帧播放后回 audio_ack，才释放一个窗口名额。浏览器限制排队节点数和缓冲时长；静音 Mock 仍走 AudioBufferSourceNode 的实际调度和 ended 回调，不能仅靠定时器假装播放结束。

每个网络 PCM 帧显式携带 Turn ID、序号和长度。输入、输出、播放确认均按活跃轮次核对。新输入、用户打断、断线和安全停止会取消旧任务；浏览器同时停止当前 AudioBufferSourceNode，清除待播节点，丢弃旧 Turn ID 数据。

单轮回复任务最多 30 s（ASR 另受 Provider 时限约束）；音频窗口等待确认最多 5 s。TTS 或播放确认失败时，取消本轮声音并继续完整文字回复。ASR 失败提示改用文字；LLM 失败不把已生成的片段冒充完整成功答案。

## 网页操作

1. 普通文本默认只显示文字；可以观察逐段文本和当前意图。
2. 勾选“语音输出”后，后续文本也运行分句 TTS 和播放。取消勾选会打断当前轮次。
3. “测试语音夹具”发送合成 PCM，不请求麦克风权限；默认 Mock ASR 固定转写，Mock TTS 输出静音。该按钮用于检验状态和传输，不用于评估识别或音色。
4. “麦克风录音”仅在点击后调用 getUserMedia，结束、静音端点、15 s 上限、取消、断线时释放音轨。浏览器询问权限时由用户决定。Mock 模式仍返回固定转写；HTTP 模式会发送到用户显式配置的 ASR 服务。
5. 生成或播放中点击“停止回复”，检查取消回执及旧轮次隔离。

录音 Worklet 做单声道帧封装及基础箱式降采样，禁止把麦克风信号直接监听到扬声器。浏览器请求 echoCancellation / noiseSuppression / autoGainControl，但本轮没有将这些约束视为经过验证的实际声学效果。

## 真实 API 扩展

新增显式选择的 HTTP 适配器，分别支持 Chat Completions SSE、WAV multipart ASR 和 24 kHz raw PCM TTS。三类服务可使用不同地址、模型和密钥，没有默认付费供应商；配置与合同见 [Provider 说明](providers.md)。Embedding / Rerank / Search 仍为 Phase 1 的 Mock，后续阶段再接入。

当前 HTTP 测试由 httpx.MockTransport 返回合成数据，只证明请求构造、协议解析、错误分类和脱敏。未配置密钥，未发送真实付费请求，也没有执行真人麦克风收音或真实 TTS 音色验收。

## 指标的含义

ASR 耗时是 Provider 调用观测；首段文本和首 PCM 从本轮输入开始计算；首 PCM 指进入发送链路，不能代表用户已经听见声音。总回复耗时含录音阶段和播放确认；Mock delay 属于人为夹具延迟。这些值用于定位软件链路，不是模型或声学性能承诺。

参考：[MDN AudioWorklet](https://developer.mozilla.org/en-US/docs/Web/API/AudioWorklet)、[getUserMedia](https://developer.mozilla.org/en-US/docs/Web/API/MediaDevices/getUserMedia)、[HTTPX 异步流管理](https://www.python-httpx.org/async/)。
