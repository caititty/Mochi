# Brain 独立交付验收矩阵 · 0.8.0

2026-11-30。按原始需求核对；「软件完成」表示代码、可运行链路与指定范围测试完成，不把模型效果或实体联调包含在内。本次只修改 Mochi Brain。

| 原始范围 | Brain 交付内容与证据 | 状态与剩余边界 |
|---|---|---|
| 4.1 Provider | 六类接口、Mock、HTTP、时限/重试/取消/用量；test_http_providers、test_library_providers、test_brain_delivery；independent_services 网络夹具 | 软件完成；真实 LLM 文字已验证。ASR/TTS 等用户提供独立配置，检索服务按需配置，其他供应商需符合当前合同 |
| 4.2 Agent | 八类意图、上下文预算/人格、检索、工具校验/权限、异常降级；test_agent_speech、test_phase6、test_library_websocket | 软件完成；规则路由与有限单轮工具调用，未做开放域模型质量验收 |
| 4.3 语音 | VAD→WAV ASR→Agent→分句 TTS→PCM 播放；取消旧轮、ACK 窗口、表情同步；test_speech_websocket、independent_services | 软件链路完成；真人 Mac 收音/放音、识别与音质在真实 ASR/TTS 配置后验收。AEC/唤醒词后续集成 |
| 4.4 情绪 | 五变量、限幅、自然衰减、离散映射、持久化；test_companion | 规则引擎完成；语音线索使用明确人工事件，未实现从声音自动识别情绪 |
| 4.5 人格 | 稳定配置/恢复、长度与主动频率、临时场景、用户偏好；test_companion_websocket | 软件完成；实际模型是否持续遵守人格需单独质量评测 |
| 4.6 记忆 | 工作上下文、会话/摘取式摘要、事件/语义候选、确认/冲突/去重、时间/重要性/向量检索、编辑删除；test_memory、test_library_websocket | 软件完成；默认本机哈希向量，真实语义质量未评测；不长期保存原始语音 |
| 4.7 自主行为 | 状态优先级、问候、眨眼、触摸、休息、学习提示、冷却、勿扰；test_companion、状态遍历 | 软件完成；只发高层意图，Body 本地渲染与控制独立 |
| 4.8 编排 | 白名单、优先队列、资源、TTL/超时、动作回执、动作/轮次分离取消；test_body、test_transport | Brain 完成；实体限值/映射/真实执行由 Body 实现并最终裁决 |
| 4.9 RAG | 四格式隔离解析、切块、FTS5/FAISS/RRF、可选远程检索/生成、引用版本与失效、三道外发许可；test_rag、test_library_providers | 软件完成；默认摘取式回答。固定哈希测试集不代表语义检索/生成忠实性 |
| 4.10 Tools/MCP | 时间、天气/搜索接口、提醒提案、记忆/知识、行为工具；Schema/权限/超时/元数据；test_reminders、test_brain_delivery | 工具完成；提醒确认后生效。MCP 为只读嵌入桥，未声称独立标准 Server；天气需搜索配置 |
| 网页模拟器 | React/SVG、文字、按需麦克风/PCM、触摸/摇尾、状态、打断、情绪/人格、记忆/知识/提醒、Trace/耗时/用量 | 构建及 Node/协议测试通过；当前环境无浏览器自动化，未验真人麦克风和文件选择器 |
| 通信与 Body | 统一消息/ID/Schema、PCM、设备鉴权/重连、独立 Body 身份/遥测、取消屏障、TLS/所有者管理；4 类网络夹具与契约向量 | Brain 接口完成，协议仍 0.1-draft；双方冻结、真实 Body WSS/取消队列与硬件互测未完成 |
| 小智/Opus/FFmpeg | 已调研，小智 v1/v2/v3 帧封装工具保留；实际采用 mochi-pcm-v1 | 未完成原版小智 Opus 编解码/网络互通；不能把封装测试当成兼容。按双方最终音频方案后续处理，当前 PCM 模拟器不依赖 FFmpeg |
| 本机交付 | 完整代码/文档/测试、API 模板、doctor、打包网页 wheel、源码 ZIP；临时环境源码目录外独立验收 | 软件交付完成，实际版本与结果见本次报告 |

Phase 1–6 的独立软件交付已具备；Phase 7 的双方冻结与设备端验收不能由 Brain 单方完成。尚待外部条件的内容明确保留，原始项目整体不据此标为 100%。

用户已说明稍后提供独立 ASR/TTS 配置。收到后只需核对服务合同、填写私有环境配置并选择服务，再进行真实转写、发声、打断和延迟验收；若服务协议不同，需补对应适配器。当前没有为此复用 LLM 密钥或启用不明语音端点。
