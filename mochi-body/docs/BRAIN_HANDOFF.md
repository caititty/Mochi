# 给 Mochi Brain 的 Body 联动交接单

版本提示：下文保留最初针对Brain 0.7.2的交接提案。收到用户转发的0.7.3交接后，Body已实现宿主机WSS/取消参考，并观察到Brain目录更新为0.7.4；当前状态与能力请以[最新Body回传](BODY_TO_BRAIN_REPLY_073.md)为准。ESP-IDF与真实外设仍未实现，双方尚未联网验收。

2026-11-30。Body侧提案，供Brain接收、提出修订和后续联调使用；不是双方签署、协议冻结或真实硬件验收。本文未自动发送到其他聊天。Brain目录只读，Body自己的环境和评测独立。

## 可直接交给Brain的说明

Mochi Body负责ESP32、麦克风/扬声器、表情屏、触摸、单尾舵机、网络和本地安全执行；Brain负责语音理解/生成、人格、记忆与高层行为意图。Brain只发意图，Body具有最终执行否决权。

已只读查阅你当前的0.7.2版本、`protocol/body-integration.md`、hello/status Schema、`app/gateway/body_models.py`与readiness文件。你已经有原生Body网关及取消屏障，Body旧文档里“Brain尚无WS入口”的描述不再适用。请保留现有设备身份与Body遥测结构，不退回模拟器电量/温度事件。

请共同对齐以下八项：

1. **版本与传输。** 当前提案为Brain envelope `0.1-draft`、原生profile `mochi-body-v1-draft`；`body_status.payload`采用Body `body-mgmt/0.2-draft`。BLE管理命令不是可以直接透传的Brain指令。Body的真实WSS适配尚未实现，不能声称已端到端兼容。
2. **设备身份与会话。** 对接`/ws/body`，使用独立设备凭据和`body:`设备身份；凭据通过受控环境/密钥存储交付，不写进文档、日志或查询字符串。Body验证服务端证书。Brain `session_id/turn_id`与Body `boot_nonce/session_nonce/session_epoch/uptime_ms`分别管理，由可信适配层关联；网络切换/掉线撤销旧队列，重新鉴权，不重放物理动作。
3. **能力清单。** V1计划只有摇尾机构，无点头机构；`nod`不映射成摇尾，`rest`不自动映射成休眠。`blink_request`是本地屏幕意图。当前真实驱动、标定和动作限值均未完成，`LocalLimits.reviewed=false`，不能广告已可执行的电机能力；联调可先`actions=[]`。屏幕、触摸位置、音频输入/输出也只按实际实现的能力广告，机械计划不等于已实现能力。
4. **上报状态。** 原样发送电量/充电、电池与机芯两个温度及样本年龄、网络/信号、固件、请求与实际音量/亮度、安全锁和事件、动作状态及关联ID。未知数值保持null，V1 LTE为`not_present`；不能把未知温度变成25℃或把收到请求当成已经应用。当前例子是模拟数据，不能伪装为真实测量。
5. **动作与回执。** Brain发送name/intensity/duration等高层请求；Body在本地映射角度、分配seq、计算本地单调时钟deadline，再通过ControlGate。command_id关联原action.message_id，保留turn_id。accepted/running仅为过程状态；只有实际执行结果才能报completed。拒绝、超时和取消保留原ID，不因重连自动重试。强度到物理角度映射、运动限值和拒绝原因扩展仍需共同确定。
6. **取消与断线。** Brain要求`cancel_ack=true`才能通过运行时hello检查。Body尚无真实播放/动作队列抢占及ACK时机实现，现阶段不能诚实宣称具备该能力。应先实现“按scope停止执行、清队列、拒绝迟到旧帧，然后ACK”；掉线时由本地先停，不等Brain回来。turn取消与单动作取消要分开，后者不应清掉无关音频。
7. **语音与流控。** 优先按你当前`mochi-pcm-v1`契约做软件夹具：输入16kHz、单声道s16le；输出采样率、帧大小和在途信用按真实能力协商。已播放后才发播放ACK，接收成功不等于播放完成。音频Turn ID、取消屏障、内存预算、I2S适配和延迟仍需验证；不声称兼容原版小智Opus网络协议。
8. **权限与联调验收。** Brain不能修改温控/欠压/机械限值、清硬件锁、直接写GPIO/PWM、启动充电恢复或切换未评审电源支路。Brain的电量/遥测新鲜度门槛只是附加限制；Body传感器无效、充电、过温、堵转、硬件异常或未评审时仍拒绝执行。`simulated=true`不是安全授权。

## 请Brain补充或确认

- `/ws/body`最终部署地址、证书/身份配置方法及开发环境启用方式；不要把loopback例子当生产地址。
- 针对0.7.2协议的稳定修订指纹，以及hello、body_status、action/action_result、cancel/cancel_ack、音频与重连的正反例。
- 动作拒绝原因如何表达：当前action_result只有completed/rejected/cancelled/timeout，不直接加入未协商字段或枚举。
- 强度到Body本地物理动作的映射责任、deadline和seq关联、断线/会话变化后的取消规则。
- 遥测频率、采样有效期、音频采样率与帧/队列预算。Brain文档的默认值是待匹配的实现条件，不是Body已经承诺的性能。
- hello Schema与运行时校验的差异如何对外表达：当前JSON Schema仍接受`cancel_ack=false`、`nod/rest`及`max_action_ms=3000`等例子，而运行时BodyHello会拒绝。仅通过Schema不能作为握手验收。

## 联调顺序与当前阻断

| 顺序 | 需要完成的内容 | 当前状态 |
|---|---|---|
| 1 | 冻结双方文档/Schema指纹，核对未知值、版本与能力 | 已做只读快照核对；未双方确认 |
| 2 | Body实现不带电机执行的软件传输适配、会话、取消队列和ACK | 待实现；Brain侧能力不能算Body侧完成 |
| 3 | 无电机的软件双端联调：鉴权、状态、拒绝、音频、取消、掉线/重连 | 未完成；需单列双方版本和测试证据 |
| 4 | ESP-IDF目标构建与外设适配，确认ESP32内存/时延 | 未完成；安装新工具链仍需遵守用户授权规则 |
| 5 | 经专业评审和本地限值审核后进行真实动作/电源/温升测试 | 后续B7；当前不采购硬件 |

Body的B2电源尚未冻结，最新CB1候选仍有未驱动控制域错误及DNP连接；恢复充电没有实现。联动可以先使用明确标为模拟的夹具，不必等待电源/机械最终完成，但不得由此宣称真机可动作或已安全。

## 接收文件

- [Body职责边界](PROJECT_SCOPE.md) · [当前桥接说明](body_brain_bridge.md)
- [Body状态Schema](../protocol/body/status.schema.json) · [状态合成例子](../protocol/body/status.example.json)
- [Body管理命令Schema](../protocol/body/command.schema.json) · [本地ControlGate](../firmware/body/include/control_gate.hpp)
- [只读对接核对报告](../reports/brain_handoff_check.json) · [Body阶段进度](../reports/phase_status.md)
- Brain当前提案：[body-integration.md](../../mochi-brain/protocol/body-integration.md) · [readiness](../../mochi-brain/protocol/body-readiness.json)

接收本文不等于双方签署。待软件互测后再记录双方修订、确认记录和已覆盖/未覆盖项；B7实体测试继续独立。
