# Mochi / Body 通信草案 0.1-draft

**未冻结、未接入真实 ESP32。** Phase 7 已新增独立、默认禁用的凭据鉴权 `/ws/body` 和能力适配；最新硬件交接以 [body-integration.md](body-integration.md) 为准。 Phase 1 提供控制消息模型与小智二进制封装；Phase 2 已实现原生 `/ws/device`，Phase 3 增加协商式带 Turn ID 的 PCM 音频；legacy 小智入口及网络 Opus 仍未接入。下文明确区分已实现的原生消息与待协商的硬件协议。

## 与小智协议的关系

参考 [小智 WebSocket 文档](https://github.com/78/xiaozhi-esp32/blob/main/docs/websocket.md) 及 [实际 C++ 实现](https://github.com/78/xiaozhi-esp32/blob/main/main/protocols/websocket_protocol.cc)。保留 JSON 控制 + 二进制 Opus、hello 协商、listen/abort/stt/tts 的互操作路径。

计划分别提供 legacy 适配入口与 Mochi 扩展入口；它们均转成同一 Brain 领域事件。**当前仅有 Mochi 原生入口，legacy 入口未实现。** 未修改的小智固件不能直接理解下述 Mochi envelope，不能把 JSON Schema 校验通过称作小智兼容性测试。

### 小智握手提案（未实现）

客户端先发小智式 hello：

```json
{
  "type": "hello",
  "version": 1,
  "transport": "websocket",
  "audio_params": {
    "format": "opus", "sample_rate": 16000,
    "channels": 1, "frame_duration": 60
  },
  "features": {"mochi": true},
  "mochi": {"protocol_version": "0.1-draft", "audio_envelope": false}
}
```

`version` / `Protocol-Version` 指小智二进制帧版本（1/2/3），**不是** Mochi 的 `protocol_version`。legacy 原样处理；只有双方明确同意 `features.mochi` 时才启用扩展。服务端 hello 返回新 `session_id` 和各方向的音频参数，不能假定上/下行采样率一致。

硬件身份拟从 `Device-Id` / `Client-Id` 获取，鉴权使用 `Authorization`，不把密钥放 URL。浏览器无法自由设置 WebSocket 请求头，因此浏览器模拟器将使用同源、本地会话票据/首帧设备注册，不能假装自己能发送这些头。Phase 2 已实现本地票据、Origin 检查与身份绑定，具体见下节；硬件鉴权尚待联调。

## Phase 2–3 原生握手（已实现）

1. 同源 `POST /api/device-session`，JSON 为 `{"device_id":"virtual-mochi"}`，返回 device_id、session_id、protocol_version 和 30 s 一次性 token。
2. 连接 `/ws/device`，5 s 内发送 `{"type":"hello", ...票据返回的全部字段}`。Phase 3 客户端可加 `"audio_envelope":"mochi-pcm-v1"` 协商 PCM；省略则仅支持 JSON 控制。token 在正文中使用，不放 URL。
3. 服务端发送 hello（不含 token，含 provider_mode 和协商音频模式），再发送 device_snapshot；开始收发完整 envelope。
4. 浏览器每 20 s 发送 envelope `ping`，Brain 回 `pong`；65 s 无上行断开。

hello 不是业务 envelope，独立 Schema 为 `client-hello.schema.json`；票据请求 Schema 为 `session-request.schema.json`。此流程不是小智原样 hello，不声明固件即插即用。

## Mochi JSON 控制消息

```json
{
  "protocol_version": "0.1-draft",
  "device_id": "virtual-mochi",
  "session_id": "76d47bb1-868e-4bc9-8db1-d83e56c0a870",
  "turn_id": "7242e754-8da5-4f1e-bfdc-a06f5b58c976",
  "message_id": "60ddf548-6906-4319-8ae1-1495f648f6bf",
  "timestamp": "2026-11-27T18:30:00+08:00",
  "type": "text_input",
  "payload": {"text": "你好，麻薯"}
}
```

统一序列化包含这些 envelope 字段。协议版本仅接受 `0.1-draft`；ID 使用 UUID（device_id 为有限字符设备名）；时间必须含时区。当前模型构造时允许自动生成 `message_id`、`timestamp` 和默认协议版本，现有网络网关已强制所有 envelope 字段存在，并校验 device/session 绑定、±120 s 时间窗及最近 256 个 message_id。设备遥测、触摸、唤醒及配置可无 turn，此时序列化为 `null`；其他消息必须显式关联 turn。

所有未知消息类型、未知 payload 字段、越界状态量、NaN、未知动作均拒绝。下行额外含必填 `simulated: boolean` 标明是否为模拟执行。模拟器下行始终为 true。Body 下行取自显式执行配置，不能代表 Provider 来源或硬件验证；hardware_verified 另行固定为 false。

| 上行 type | payload | turn |
|---|---|---|
| text_input（Mochi 扩展） | text，1–4000 字符；speak=false 可选 | 必须 |
| voice_input | state=start/stop；codec；sample_rate；channels=1；frame_duration_ms；source=microphone/fixture | 必须 |
| wakeup | 空对象 | 可空 |
| touch | area=head/back；strength 0–1 | 可空 |
| battery_status | percent 0–100；charging | 可空 |
| temperature_status | celsius -40–125；safety_stop | 可空 |
| device_status | connected；safety_stop | 可空 |
| playback_status | state=started/finished/cancelled | 必须 |
| action_result | command_id；status=completed/rejected/cancelled/timeout | 必须 |
| interrupt | reason=user/new_turn/safety | 必须，标识要终止的轮次 |
| action_request（扩展） | 与 action 相同的白名单高层请求 | 必须 |
| ping（扩展） | 空对象 | 可空 |
| audio_ack（扩展） | 已完成播放帧的 sequence | 必须 |

温度范围仅用于数据合法性，不是硬件安全阈值。真实安全温度、电流及运动范围完全由 Body 约束。

| 下行 type | payload | turn |
|---|---|---|
| speech_audio | state=start/stop/cancelled；codec；sample_rate；channels | 必须 |
| expression | name=neutral/smile/curious/sleepy/thinking/surprised/gentle/playful；intensity 0–1 | 必须 |
| action | name=wag_tail/nod/blink_request/rest；intensity 0–1；duration_ms 1–3000 | 必须 |
| behavior_plan | text；emotion；intensity；voice_style；expression；可空 action | 必须 |
| cancel | reason=user/new_turn/safety；scope=turn/action；动作范围带 command_id | 必须 |
| configuration | do_not_disturb | 可空 |
| device_snapshot（扩展） | 设备状态、模拟遥测、表情、活跃轮次和会话统计 | 可空 |
| event_receipt（扩展） | event_id；status=queued/duplicate | 可空 |
| trace（扩展） | stage；event_id | 可空 |
| error（扩展） | code；message；可空 event_id | 可空 |
| pong（扩展） | 空对象 | 可空 |
| text_delta（扩展） | text；sequence；source=mock/local/api | 必须 |
| transcript（扩展） | text；source=mock/api | 必须 |
| audio_input_status（扩展） | state=listening/ended；reason=start/stop/silence/limit/cancel | 必须 |

这里的 blink_request 是上层意图；具体眨眼节奏和屏幕渲染归 Body。`duration_ms` 仅是行为请求时长上限，不是舵机脉宽。LLM 的原始输出不能发到设备，必须先经过白名单和设备状态闸门；Phase 2 已有模拟安全停止闸门与低电量动作拒绝，实体保护仍由 Body 决定。

单一事实来源是 `app/gateway/messages.py`，Schema 自动导出：

```bash
.venv/bin/mochi schema --output-dir protocol
```

`uplink.schema.json` / `downlink.schema.json` 均是独立 JSON Schema 2020-12 文件，包含 discriminated union 和类型定义；校验器应启用 date-time / uuid 的 format 检查。hello 的独立 Schema 不混入业务 envelope Schema。模型仍允许内部构造时生成 ID；网络层额外要求完整字段。

## 二进制音频

当前 `gateway/audio.py` 已实现以下 **封装/解包**，不包含 Opus 编解码器或音频真实性验证：

| 小智二进制版本 | 格式 | 本地结构 |
|---|---|---|
| v1 | 整个二进制 WebSocket 消息是 Opus payload | 无头部 |
| v2 | version:u16，type:u16，reserved:u32，timestamp_ms:u32，payload_size:u32，payload | `!HHIII`，16 字节头 |
| v3 | type:u8，reserved:u8，payload_size:u16，payload | `!BBH`，4 字节头 |

多字节字段为网络大端序；当前只接受 type=0（Opus）、reserved=0，v2 version=2。一帧一个完整 WS 二进制消息，不拼接多个包；长度必须精确匹配，项目统一限制 payload 1–65535 字节。PCM 只用于内存 Mock 或未来明确协商的扩展，不能伪装成 Opus 发给小智设备。

**过期音频问题**：小智原有头部没有 turn_id，因此仅为 JSON 加 turn_id 不能证明旧二进制帧可被区分。legacy 模式在切换轮次时必须停止发送、清空 Brain/Body 播放队列；无法确认屏障时应重建音频会话，不声称具备逐帧隔离。

Phase 3 已实现独立协商的 `mochi-pcm-v1` 外层：`!4sBBH16sIII`，36 字节头，依次为 magic=`MCHI`、version=1、codec（当前只接受 1=PCM s16le）、reserved=0、16 字节 UUID turn_id、sequence:u32、timestamp_ms:u32、payload_size:u32。每帧可按活跃轮次拒收；不改变未协商设备的 v1/v2/v3 格式。当前仅在虚拟设备中启用；与真实 Body 使用前仍需双方确认和冻结。

## 连接、取消与结果提案

- 小智握手建议 10 s；当前 Mochi 原生握手必须在 5 s 内完成。服务端分配 session；重连建立新 session 并清空旧轮次资源，不恢复旧音频。
- 客户端指数退避 0.5→1→2→4→8 s，加少量抖动；网络 ping/pong 检测失活。具体心跳值由双方联调确定。
- 运行期按连接绑定 device/session；message_id 去重；上行 JSON 最大 64 KiB、音频大小见上。Phase 2 已实施并测试控制消息限长、去重和重连；未协商的二进制输入被拒绝，已协商的 PCM 帧进入同一 EventBus；不接收网络 Opus。
- interrupt 指向当前旧 turn；Brain 取消该轮 LLM/TTS 任务，丢弃待发块，发送 cancel；Body 清播放队列、回报 playback_status=cancelled。新 turn 的音频不能在取消旧轮时一起误删。
- speech_audio.start → 对应 turn 的二进制序列 → speech_audio.stop；播放开始/完成由 Body 回报，而不是 Brain 根据发送结束自行断言。
- action_result.command_id 关联下行 message_id；rejected/timeout 反馈给编排器，不自动重复物理动作。
- SAFETY_STOP 最高优先级，Body 可随时本地终止。Brain 无覆盖安全停止的指令；恢复需要硬件条件满足和明确的新状态。

## 待 Body 会话确认后冻结

1. legacy 与 Mochi 入口、鉴权和能力字段；冻结采用的上游 commit。
2. 上/下行 codec、采样率、帧时长和可支持的二进制版本。
3. 带 turn_id 的音频外层或取消屏障语义，Body 队列清理和 ACK。
4. 表情/动作能力集、执行时限、拒绝原因、硬件安全状态及恢复方式。
5. 重连、去重窗口、音频/JSON 限长和状态同步。

本轮已实现原生软件连接与模拟控制，没有向另一个开发会话发送消息，也没有将草案标为冻结版本。已完成软件 PCM 语音下行及播放回执；硬件执行、网络 Opus 和真实声学验收仍待后续联调。


## Phase 3 PCM 轮次与流控细节

`mochi-pcm-v1` 的固定 36 字节头与 payload 构成一个完整 WS binary 消息；大端头、小端 PCM。输入必须先 voice_input.start，当前仅接收 16 kHz mono、每帧最多 1920 字节；序号从 0 连续递增，最多 15 s。无匹配录音轮次的迟到帧直接丢弃，不能混入新轮次。

输出在 speech_audio.start 声明采样率后发送带同一 Turn ID 的帧；每帧不超过 6400 字节及约 100 ms，序号从 0 连续递增。最多 8 帧在途；浏览器实际 ended 后按顺序 audio_ack，重复、乱序和旧轮 ACK 不增加窗口。speech_audio.stop 表示声音已生成完，客户端在播放节点全部结束后回 playback_status.finished。所有 ACK 释放后才结束活跃回复。

interrupt / 新输入 / 断线 / 安全停止取消生成任务、作废旧轮次；虚拟 Body 同时停止播放节点并清队列。speech_audio.cancelled 只取消声音，用于 TTS 或播放失败后继续文字；cancel 的 scope=turn 取消整轮，scope=action 仅取消指定 command_id。播放回执只记录近期已知轮次，不可改变另一个轮次的状态。

## Phase 4 情绪、人格和编排扩展

仍为 0.1-draft。新增上行消息均使用既有 envelope，turn 可为 null：

| type | payload |
|---|---|
| persona_update | warmth/liveliness/curiosity/playfulness/initiative 各 0…1；response_length=short/balanced/detailed；省略的字段使用配置模型默认值，界面发送完整对象 |
| persona_reset | 空对象，恢复 YAML 中的默认人格 |
| companion_settings | 可选 do_not_disturb/autonomous/night_rest/study_interval_minutes；按字段合并，null 不覆盖 |
| scene_update | name=normal/study/quiet/rest；临时场景，重连归 normal |
| interaction_feedback | signal=feedback_positive/feedback_negative/voice_calm/voice_excited/voice_low；语音线索为人工夹具 |
| idle_advance | seconds 整数 1…3600；仅虚拟调试时钟，活跃对话/动作期间拒绝 |

新增下行 `companion_notice`（turn 可空）含 kind 与 text。提示类型为 boot/greeting/quiet/study/rest/low_battery/offline。它是文字状态提示，不应被设备自动当作 TTS 请求。状态快照新增 `companion`，包括 emotion、mood、persona、persona_defaults、preferences、scene、queued_actions、active_action、last_action_result、last_notice 和 simulated=true。SLEEPING 为有效设备状态。

动作排队最多 8 项，用户优先于自主，可抢占自主动作。队列 TTL=10 s，已发指令等待时长=duration_ms+1.5 s；deadline 到期发送 scope=action 的 cancel，command_id 指向对应 action.message_id。设备只停止这一动作，不清空无关音频/对话。省略 scope 的旧格式默认 turn；scope=action 时 command_id 必填。迟到的近期已知回执被忽略，未知 command_id/turn 返回错误，不重放动作。

Browser 的 device_id 在当前标签页 sessionStorage 保留，SQLite 以此保存情绪/人格/偏好。相同设备已连接时，票据请求返回 409，重复连接握手也会拒绝。原生握手仍是本机调试用途，不能视为真实硬件鉴权。`companion_tick` 是内部事件，不在网络上行 Schema 中。

## Phase 5 记忆、知识与工具扩展

协议继续为 0.1-draft。上行 `library_request` 的 payload 以 `op` 判别，具体字段由 `app/library/models.py` 定义并导出到上行 Schema；turn 可为 null。所有操作只作用于连接绑定的 device_id，不接受 payload 中另一个 owner。

| op | 主要字段 |
|---|---|
| memory_list | status、offset；每页 20 条 |
| memory_add | kind=semantic/event、key、content≤500 字符、importance 0…1；总是候选 |
| memory_decide | id、revision、confirm；冲突确认会替换同主题旧事实 |
| memory_edit / memory_delete | id、revision；编辑另需 content |
| memory_search | query≤1000 字符、可选带时区 since/until |
| history_list / history_read / history_delete | 列表可分页；read/delete 指定会话 UUID；read 每页 5 轮完整原文 |
| document_list | offset，每页 20 文档 |
| document_import | name、UTF-8 text≤12000 字符、allow_external=false、可选 expected_version；仅 MD/TXT |
| document_delete / document_permission | id、version；permission 另需 allow_external |
| document_read | citation，读取当前版本的精确切块 |
| knowledge_query | query、external=false、rerank=false |
| reminder_list / reminder_add | add 指定 title≤200 字符、带时区 due_at；创建 pending |
| reminder_confirm / reminder_cancel / reminder_ack | id；确认后启用，到期接收后 ACK |
| mcp_request | request 为 MCP JSON-RPC 对象，仅支持本机只读工具桥 |

下行 `library_result.payload={request_id,op,data}`，request_id 对应上行 message_id；文件上传对应 HTTP 返回的 request_id。数据按操作返回，不将私人正文写入 Trace。失败使用现有 error envelope，event_id 关联请求；library_busy / library_failed / library_cancelled 说明拒绝、失败或已中止，不返回伪造成功。

大文件使用同源 `POST /api/library/import`，raw binary body 最大 5 MiB，不使用 multipart。请求头包含 `Authorization: Bearer <hello.library_token>`、`X-Session-ID`、URI 编码的 `X-Document-Name`，可选 `X-Document-Version` 和 `X-Allow-External: true/false`。令牌仅在活跃 WS hello 正文中返回，绑定该连接；重连作废，不放 URL 或日志。Origin 校验、活动连接、大小/时限校验后，入口发布内部 `document_file` 事件，再由有界后台任务解析与入库；不能通过上行 JSON 构造这个内部事件。

同设备管理任务整体时限 20 s；解析子进程 10 s；删除和撤权可取消前一任务。最终结果仍从原 WS 返回，客户端须检查 request_id 和当前 session，HTTP 入队不表示导入成功。上行 JSON 最大 64 KiB；分页历史响应可能较大，最多 5 轮、每个问答字段最多 4000 字符。

到期下行 `reminder_due.payload={id,title,due_at}`，只代表文字提醒，不自动合成语音。客户端依据 id 去重，收到后发送 reminder_ack；未 ACK 时约 30 s 后重发。到期状态由 SQLite 保存；勿扰、夜间、离线会延后，不用模拟空闲时钟替代真实时钟。

MCP 桥复用 ToolRegistry 和当前设备身份：协议版本固定 2025-03-26，支持 initialize、notifications/initialized、ping、tools/list、tools/call。这里没有独立标准 HTTP/stdio MCP 监听地址，普通 MCP 客户端需要传输适配；动作和确认写入不开放给只读桥。完整操作和隐私边界见 `docs/phase5.md`。

text_delta 在生成中逐段下发，behavior_plan 为最终完整文本；source 区分 Mock、本地工具与 API。外层 simulated 仍表示虚拟设备行为，不能用它代替模型来源判断。

## Phase 6 评测兼容性

本阶段未新增或冻结设备消息字段，协议仍为 0.1-draft。health.phase=6 表示当前软件阶段；JSON envelope 的 protocol_version 不随项目版本变为 0.6。真实 TCP 评测已覆盖多设备并发、音频轮次取消、安全复位、进程重启及旧会话能力令牌失效；这些软件结果不代表已完成 ESP32 / 小智 Opus 互操作。

## Phase 7 原生 Body 扩展

新增 `body_status`（原样 body-mgmt/0.2-draft 遥测）与 `cancel_ack`（关联原 cancel.message_id、scope、command_id 和 turn）。独立握手 Schema 为 [body-hello.schema.json](body-hello.schema.json)，状态 Schema 为 [body-status.schema.json](body-status.schema.json)。

`/ws/device` 是本机虚拟设备调试入口；`/ws/body` 为可选的设备凭据入口，两者共用领域事件链。body: 身份不能从票据入口取得。原生 Body 不接收管理/模拟遥测/直接动作上行；具体白名单、可空 snapshot、能力约束、取消ACK和双方待确认事项见 [Body 对接契约](body-integration.md)。协议仍为草案。
