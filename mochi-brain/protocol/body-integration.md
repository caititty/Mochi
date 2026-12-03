# Body 对接契约与交接单

状态：**提案，未双方确认，未冻结，未做实体测试**。Brain 版本 0.7.4。本文供 Body 端评审，不表示现有 Body 固件已实现这个传输。只读参照 `mochi-body/protocol/body/` 的 `body-mgmt/0.2-draft`；参照文件保存在 [body-reference](body-reference/)，指纹见 [核对报告](../evaluation/phase7-body-audit.json)。冻结条件见 [body-readiness.json](body-readiness.json)。

## 接入与身份

虚拟设备继续使用同源 `/api/device-session` → `/ws/device`。硬件身份固定使用 `body:<设备标识>`，不使用虚拟设备票据。Brain 默认禁用 `/ws/body`；开启时从进程环境加载独立密钥，不在正文和日志中回显。

原生 WebSocket：`/ws/body`，HTTP 请求头：

```text
Authorization: Bearer <per-device-key>
Device-Id: body:<设备标识>
Client-Id: <本次连接的 UUID>
```

拒绝带 Origin、URL query、缺失/错误凭据、非 loopback 明文连接。CLI默认仅监听本机，0.7.2已实现TLS证书加载及[本机验证](../docs/tls.md)；远程WSS部署与Body端证书验证尚未完成，Body必须验证服务端证书。代理头解析默认显式关闭。不要将当前 loopback 测试地址作为设备生产地址。

5 秒内发送 hello。完整合成例子为 [body-hello.json](../evaluation/fixtures/body-hello.json)，对应 [Schema](body-hello.schema.json)：

```json
{
  "type": "hello",
  "protocol_version": "0.1-draft",
  "transport_profile": "mochi-body-v1-draft",
  "device_id": "body:mochi-001",
  "firmware_version": "<firmware-version>",
  "body_context": {
    "boot_nonce": "00000000000000000000000000000000",
    "session_nonce": "11111111111111111111111111111111",
    "session_epoch": 1
  },
  "capabilities": {"cancel_ack": true}
}
```

以上最小例子没有音频、动作或触摸能力，只支持默认 neutral 表情；实际设备必须明确广告可用能力。示例 nonce 仅用于测试，实际由 Body 的会话生命周期产生。

Brain 返回新 `session_id`、绑定的 device_id、能力、body_context、server_time（带时区 UTC）、heartbeat_s=20、音频模式、provider_mode、simulated、hardware_verified=false。不返回 library_token。最多 8 个连接，同身份不抢占旧连接。每次重连生成新 session_id；Client-Id 不作为跨连接授权或恢复凭据。

后续消息使用 [Mochi 上行 Schema](uplink.schema.json) 的完整 envelope，设备/会话 ID 必须匹配，message_id UUID、timestamp 带时区（±120秒）、turn_id 显式填 UUID 或 null。设备应据 hello.server_time 同步时间基准；这不代替 Body 本地单调时钟。最近 256 个 message_id 去重，超过窗口仍不得主动重放旧动作。

## 能力与入口权限

| 能力 | 当前 Brain 原生约束 |
|---|---|
| actions | 只允许 `wag_tail`、`blink_request`；默认空；无 nod/rest 映射 |
| expressions | 默认 neutral；若有屏幕必须支持 neutral；可为空表示没有屏幕 |
| input_text | 默认 false；只决定是否接收 text_input，不授予管理权限 |
| touch_areas | head/back 的子集，默认空；实际位置映射待 Body 确认 |
| input_pcm | 默认 false；与输出音频能力独立 |
| audio_envelope | 有任一音频方向时必须为 mochi-pcm-v1 |
| output_sample_rates | 16000/24000/48000 的子集，默认空；实际 TTS 采样率必须在列表内 |
| max_action_ms | 1–2000，默认2000；Brain 会向下限幅 |
| max_intensity | 0–1，默认1；无物理量单位，不代表角度或安全标定 |
| max_json_bytes | 16384–65536，默认16384；双向 JSON 限长 |
| max_pcm_bytes | 偶数320–6400，默认1920；不包含36字节头 |
| cancel_ack | 必须 true，否则拒绝握手 |

允许上行：body_status、cancel_ack、ping、audio_ack、playback_status、action_result、interrupt、wakeup；text_input、touch、voice_input 还需对应能力。禁止 Body 凭据发送 library_request、persona/preferences/scene 管理、idle 快进、模拟器 battery/temperature/device_status、直接 action_request 和内部文件事件。文件上传入口也拒绝 Body 会话。领域内 Agent 仍可提出受能力与状态检查的高层动作请求。

Body 长期记忆以独立 body: 身份保存。0.7.1 已提供[本机所有者管理](../docs/owner-management.md)：独立配置每设备Owner凭据，通过本机HTTP/CLI确认候选记忆/提醒、导入与删除资料；可在Body离线时使用。当前没有Body资料管理网页，不能借用模拟器身份或扩大设备凭据权限。

## 遥测与安全

`body_status.payload` 原样采用 [Body 状态 Schema](body-status.schema.json)，包含 `protocol_version=body-mgmt/0.2-draft`。turn_id 可为 null。boot_nonce/session_nonce/session_epoch 必须与本次 hello 一致，uptime_ms 不得回退，simulated 必须与服务器配置一致；违反则断开，要求新鉴权握手。Body 在网络切换、掉线或重启时应先撤销旧队列和旧 epoch，再按自身规则建立新上下文。

未知数值保留 null。snapshot.battery_percent/charging/temperature_c 因此可为 null；Body 的电池与机芯温度分别位于 snapshot.body，通用 temperature_c 保持 null。requested/applied 音量/亮度保持原义，不因收到请求就宣称已应用。Body action.state=accepted/running/completed 只是遥测，不能替代带 command_id 与 turn_id 的 action_result。

Brain 的动作附加门槛：动作开关显式启用、最新遥测到达≤5秒、采样年龄加到达后经过时间≤5秒、两温度与电量均已知、电量>10%、充电状态明确为未充电/完成、活动链路不为 offline、设备不在 booting/sleep_pending/fault、安全锁和 latched 事件为空、无丢失安全事件、无等待中的取消 ACK。到达/采样时限可通过 YAML 配置1–30秒，默认5秒。内部1秒时钟会重新检查并撤销失效请求。

这些是 Brain 的附加限制。硬件温度、欠压、堵转、过流、传感器有效性和 stop/sleep 后是否保持硬锁，由 Body 的本地安全门最终判断。Brain 不远程复位硬锁，不改变 Body 本地阈值，不将模拟器45°C阈值套用于硬件。Brain 信任已认证设备的遥测自报，不提供物理传感器远程证明。

## 动作和取消

`action.message_id` 是 command_id，turn_id 绑定请求。Brain 发出的高层 name/duration_ms/intensity 不含角度或电机参数；Body 需要在本地、可信 WSS 适配层映射为受限请求，然后经过自身 seq、epoch、expires_at_device_ms 和安全门。JSON 中的来源字段不得自行获得 WSS 信任。无映射、未标定或本地拒绝时，返回 rejected，不能伪造 completed。

Brain 不直接转发 BLE 管理命令。blink_request 仅为显示意图，由本地渲染器决定；不映射为电机动作。nod 不降级为摇尾，rest 不擅自映射 sleep。

取消沿用 `cancel` envelope，新增上行 `cancel_ack`：

```json
{
  "cancel_id": "<cancel.message_id UUID>",
  "scope": "action",
  "command_id": "<被取消 action.message_id UUID>"
}
```

ACK envelope.turn_id 必须等于 cancel.turn_id。scope=turn 时 command_id=null；scope=action 时精确指向对应动作。Body 必须先停止该范围的执行、丢弃待播放/待执行内容，随后 ACK。已取消 turn 后到达的二进制音频或控制结果不得再次播放/执行；只停止 action 范围时保留无关对话音频。

Brain 按 cancel.message_id 关联，错误/未知 ACK 不释放屏障，近期已确认32项的迟到 ACK 被忽略。待 ACK 最多16项，默认2秒（可配置0.05–5秒）未全部确认则断开1011。等待时 text/voice/touch/wakeup 与新动作均不启动；触发旧轮取消的新请求也被拒绝，客户端等全部 ACK 后以新 Turn ID 重试，Brain 不自动重放。

`action_result` 仅接受 completed/cancelled/rejected/timeout，带原 command_id 和 turn_id；未知回执返回错误。排队/接受请求不意味着动作完成；超时/取消仍沿用原编排队列的有界策略。断线必须由 Body 本地立即停播、撤销命令，不能等待 Brain 后续 ACK。

## 音频、流控与连接

当前仅实现 Mochi PCM，不实现在线 Opus 转码。输入16 kHz单声道 s16le；输出采样率由真实 TTS 块与设备能力共同校验，不支持时完整文字降级。`voice_input` start/stop 沿用原 Schema，source=fixture 仅限 Mock。

二进制头固定36字节：`!4sBBH16sIII`，网络序。字段依次为 magic=MCHI、version=1、codec=1、reserved=0、16字节 Turn UUID、uint32 sequence、uint32 timestamp_ms、uint32 payload长度；尾部为小端有符号16位单声道样本。序号从0递增，时间为该 turn 音频相对毫秒。输入 payload≤min(1920,协商上限)，输出≤min(6400,协商上限,100ms样本数)。

下行先 speech_audio.start，再二进制，最后 speech_audio.stop；audio_ack.sequence 必须是已播放的最小待确认帧，不能只因接收就 ACK。最多8帧在途，等待信用/排空超时回退为文字。cancel 的处理必须能抢占播放队列。

原生入口每秒总上行帧≤400，非 audio_ack 的 JSON 控制≤30；二进制输入计入总帧。小帧 ACK 不计控制额度。模拟器保留原30帧/秒限制。事件队列、出站64项、读65秒/写3秒时限和ping/pong沿用公共路径。负载超限会断开；设备应按播放/采集时钟发送，并按带抖动退避重连。

## 差异与待确认矩阵

| 项目 | Brain 现状 | Body 只读证据/待办 |
|---|---|---|
| 管理与交互协议 | 独立 Mochi envelope + 原样遥测 | body-mgmt 0.2；不是现成同一传输 |
| WSS入口 | 本机真实TLS/证书验证已测，远端未部署 | SecureWebSocketPort 为接口，实际适配仍待实现 |
| 生命周期 | WS session UUID + hello BodyContext | Body 自行管理 boot/session nonce、epoch、设备单调时钟 |
| seq/deadline | Brain只发送高层请求 | Body 可信适配映射与≤2秒本地deadline待双方确认 |
| V1动作 | wag_tail/blink，默认禁用 | 单尾结构，无nod；reviewed=false，标定与映射未完成 |
| 安全 | 保存未知值、附加拒绝、取消屏障 | 本地安全门为最终许可；硬件锁不由Brain清除 |
| 取消 | ACK屏障/超时/旧session隔离已测 | Body 队列抢占、实际停播、ACK时机待实现 |
| 音频 | PCM + Turn ID + 播放信用 | I2S/codec/实际缓冲、采样率与延迟待测 |
| 小智互通 | v1/v2/v3帧格式工具保留 | 原版hello/Opus网络入口未实现，不宣称即插即用 |
| 资料管理 | Body凭据不能管理个人资料；独立Owner HTTP/CLI已实现 | 环境配置显式绑定设备身份；无网页UI/云账号 |
| 冻结 | 草案 | 双方确认记录、固定上游commit、实测证据未提供 |

小智对照使用官方 [协议文档](https://github.com/78/xiaozhi-esp32/blob/main/docs/websocket.md) 和 [C++ 通信实现](https://github.com/78/xiaozhi-esp32/blob/main/main/protocols/websocket_protocol.cc)，2026-11-29再次查阅 main，未锁定 commit。上游常用 Opus/16k/60ms 与本项目 PCM envelope 不同；仅有帧打包单测不构成固件互操作证据。

## 交接执行顺序

1. Body 端阅读此文件、hello/status Schema 和合成例子，确认能力与生命周期，给出接受或修订项。
2. 在 Body 端实现可信 WSS 适配、取消/播放队列规则和本地命令映射；保留安全门拒绝路径。Brain 不跨目录修改固件。
3. 用本机软件客户端作为对照，先做无电机执行的状态/音频/重连互测，再使用经 Body 审核的本地限值做实体测试。
4. 记录双方版本、上游commit、时间、确认人、测试报告与剩余例外；确认项齐备后另行冻结版本。

本轮未向其他开发会话发送消息，未代替 Body 团队签署确认。

## 0.7.3 当前交接状态

最新[给Body的交接说明](../docs/BODY_HANDOFF.md)补充了真实LLM仅文字、当前Body入口关闭，以及Body提出的hello导出Schema与运行时约束不一致问题。该Schema问题已在0.7.4修正，仍未声明双方兼容或协议冻结。

## 0.7.4 契约修订

BodyCapabilities专用模型已将取消必需、两种动作能力及2000ms上限直接导出；共享能力的去重/neutral/PCM依赖和action取消的命令ID要求也写入Schema。详见[对Body逐项回复](../docs/BODY_HANDOFF.md)、[草案指纹](body-contract-manifest.json)及[正反例](../evaluation/fixtures/body-contract-vectors.json)。

46个静态JSON、6个PCM帧与7个会话场景分别验证。仅覆盖所列约束/样例，不声称Schema与运行时在所有JSON词法或数字类型边界上完全等价；鉴权与会话关联继续独立检查。所有字段仍为草案，未冻结。

## 0.8.0 兼容性与宿主机互测补充

Brain `0.8.0` 仅在面向网页模拟器的 `DeviceSnapshot` 上新增了可选字段 `provider_services`；原生 `/ws/body` 的服务端 `hello` 与 `device_snapshot` 下行显式省略该字段，保持与严格 `additionalProperties: false` 的 Body 宿主机参考客户端直接兼容。详见 [Body 交接说明](../docs/BODY_HANDOFF.md) 中的 `0.8.0` 跨进程本机 WSS 互测记录；协议仍为未冻结草案。
