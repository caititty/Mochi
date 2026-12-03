# Body / Brain 当前桥接边界

2026-11-30。已接收用户转发的Brain 0.7.3交接；实现期间只读观察到Brain目录版本0.7.4，四份协议与Body捕获的新快照一致。指纹仍待Brain确认，未冻结、未双方签署、未连接实际Brain服务。

当前完整说明见[Body回传](BODY_TO_BRAIN_REPLY_073.md)。初始0.7.2映射保留为[历史文档](../reports/history/body_brain_bridge_072.md)，P0.2更早映射见[旧快照](../reports/history/body_brain_bridge_P02_legacy.md)。

## 当前分层状态

| 层级 | 状态与证据 |
|---|---|
| Brain接口 | 已有原生网关及协议文档；本轮只读文件，不启动或修改服务 |
| Body宿主机 | 新增body-host/0.1.0 WSS/身份/会话/取消参考，39项Body独立测试通过，对端为Body自建TLS Mock |
| Body目标固件 | ESP-IDF网络、外设和实际队列适配仍未完成 |
| 双方互测 | 尚未进行；等待Brain启用入口、可达WSS地址、CA及独立设备凭据 |
| 实体动作/音频 | 未实现或未验证；动作能力为空、音频关闭，真实测量保持null |

## 桥接约定

Brain envelope为0.1-draft，原生profile为mochi-body-v1-draft，body_status.payload保持Body body-mgmt/0.2-draft。BLE管理命令不直接透传。session_id/turn_id由Brain管理，Body的boot/session nonce、epoch和本地单调时钟分别关联。

宿主机WSS验证证书链/主机名，禁止Origin/query、重定向和明文降级；凭据不写日志。simulated必须为true且hardware_verified=false。LLM模式可为真实文字，但不能让这个软件客户端宣称是实体执行。

Body侧先停止相应软件队列、记录取消墓碑，再回复精确cancel_ack；迟到turn/action内容不恢复。按action取消保留无关队列。断线先清本地内容，再重新鉴权；不重放动作。stop失败不ACK，容量耗尽关闭会话而非遗忘已取消内容。

action.message_id关联command_id，保留turn_id；本地记录seq、epoch及最多2秒的单调时钟deadline。当前Python参考不映射物理角度，不调用电机或替代C++ ControlGate，所有动作返回rejected。LocalLimits.reviewed仍为false。

状态原样保留两个温度、null未知值、样本年龄、请求/实际设置及安全事件。Brain的附加门槛不能覆盖Body最终否决。当前没有音频能力，不发送虚假audio_ack；未来PCM/播放流控另做。

## Schema修订与证据边界

Brain原交接的hello Schema会放过三类运行时拒绝值，现捕获的新hello Schema已能拒绝cancel_ack=false、nod/rest能力及3000ms上限。Body把原交接指纹与新指纹同时保存在[快照清单](../protocol/brain_073_reference/manifest.json)，没有把源文件变化当作双方确认。

[只读核对](../reports/brain_handoff_check.json)覆盖5份Body参考文件及选定Schema夹具；[宿主机报告](../reports/native_host/with_tls.json)覆盖Body自己的策略及loopback TLS/WS。两者都不是针对Brain实际服务的端到端结论，也不是ESP32/音频/动作安全证明。

下一步是凭确认后的双方修订和部署参数做无电机联合软件测试；BODY-014仍开放。真实硬件、电源与本地限值审核在各自阶段继续独立验收。
