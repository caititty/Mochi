# Body / Brain 协议兼容边界

以下映射以2026-11-27的P0.2只读调研快照为基线；当时Brain 0.1草案未完成真实设备WS入口。本Body项目没有编辑Brain文件，也没有完成端到端联网验收。

2026-11-28整理Body时，发现Brain网关和Schema已相对迁移前快照发生变化（见[项目检查记录](../reports/project_check.json)的`brain_snapshot_observation`）。这不表示当前Brain仍缺少WS入口；下表尚未依据新的实现逐项重验。**BODY-014**负责后续兼容核对、适配和独立夹具验证，不能以旧映射宣称当前兼容。

| Body管理/遥测 | Brain现有0.1-draft | 桥接决策 |
|---|---|---|
| 电量、充电 | battery_status(percent,charging) | 有有效电量时可映射；Body未知值为null，而Brain要求percent数值，未知时不伪造/不发送该事件 |
| 电池温度与机芯温度 | temperature_status(celsius,safety_stop)只有一个温度 | 语义不充分；保持本地保护并单独管理遥测，待协商带测点的新版事件 |
| Wi-Fi/LTE、RSSI/RSRP、固件 | device_status只有connected/safety_stop | 仅能映射服务连接布尔量，不能在旧payload追加字段；新增network_status要升级Schema/协商 |
| wag_tail | action(name,intensity,duration_ms) | 高层意图转为本地受限动作；Body可将时长/幅度限得更小；本地busy/safety拒绝回报 |
| nod | Brain动作白名单包含nod | V1只有尾舵机，明确UNSUPPORTED，不把点头错误映射到尾巴 |
| blink_request / expression | Brain表达意图 | 本地屏幕渲染器处理，不开放任意显示驱动/硬件寄存器 |
| 动作结果 | action_result(command_id,status) | command_id关联Brain下行message_id；扩展拒绝原因与进度需独立协商，不能篡改旧枚举 |
| 音量/亮度/休眠 | configuration当前只有do_not_disturb | 通过BLE管理服务；未来Brain下行需新能力协商，不能直接穿透旧configuration |

WSS连接层仍需实现hello、设备鉴权、session_id和消息上限。Body控制epoch与Brain业务session_id、turn_id是不同概念，适配器维护映射。网络切换/重连时必须新建Brain会话、清掉旧音频和动作队列；拒绝跨会话缓存的物理动作，不自动重试已可能执行的命令。

Brain里的`simulated`标记不授予动作权限，也不能覆盖Body本地安全。LLM输出只提供意图；高层强度/情绪字段经过本地白名单和资源仲裁后才可驱动单尾巴机构。任何未来版本的温度阈值/解除保护字段均不接受。

建议冻结下一版协议前共同确认：能力集、温度测点、充电离线语义、信号指标单位/未知值、动作拒绝原因、控制租约/会话关联、取消屏障及新旧音频帧。当前文档只是仓库内交付，没有向另一个开发聊天或他人发送消息。
