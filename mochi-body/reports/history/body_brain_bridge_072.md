# Body / Brain 当前桥接边界

2026-11-30只读核对Brain 0.7.2。当前文件取代旧P0.2映射，旧文档保留为[历史快照](../reports/history/body_brain_bridge_P02_legacy.md)。[完整交接单](BRAIN_HANDOFF.md)可直接交给Brain侧评审；本文未自动发送，也不代表双方签署。

## 当前已知状态

Brain已有原生Body网关提案及软件实现，见[对接文档](../../mochi-brain/protocol/body-integration.md)、[readiness](../../mochi-brain/protocol/body-readiness.json)。Body仍只有宿主机策略/Schema及平台接口，真实WSS、ESP-IDF外设与取消播放队列尚未实现。Brain侧完成项不计入Body侧完成度。

[只读核对报告](../reports/brain_handoff_check.json)重新计算双方文件指纹：Brain保留的5份Body参考文件与当前Body逐字节一致；状态例子及所列null/错误夹具检查通过。该结论仅覆盖快照与选定Schema样本，不是整体语义等价、运行时校验或端到端互操作证明。

## 采用的桥接提案

| 项目 | Brain当前提案 | Body处理与限制 |
|---|---|---|
| 传输 | `/ws/body`；envelope `0.1-draft`；profile `mochi-body-v1-draft` | 待实现可信WSS适配、设备鉴权及服务端证书验证；不是BLE JSON透传 |
| 状态 | `body_status.payload`接受Body `body-mgmt/0.2-draft` | 保留两个温度、未知值null、采样年龄、请求/实际值与安全事件；不再退回旧battery_status/单温度事件 |
| 会话 | Brain的session_id、turn_id及hello.body_context | 本地boot/session nonce、epoch、设备单调时钟分别管理；网络切换/断线撤销队列、重新鉴权 |
| 摇尾 | name/intensity/duration_ms高层动作 | 可信适配分配seq和本地deadline后交给ControlGate；物理映射和标定未完成，默认拒绝 |
| 点头/休息 | 原生运行时拒绝nod/rest映射 | 单尾结构不冒充点头，rest不擅自转为sleep |
| 表情 | expressions、blink_request | 本地渲染器执行意图，不能直接写显示寄存器；目标驱动未完成 |
| 动作结果 | action_result仅completed/rejected/cancelled/timeout | 关联原action.message_id及turn_id；过程遥测不等于完成，拒绝原因扩展需协商 |
| 取消 | cancel/cancel_ack屏障；hello运行时要求cancel_ack=true | Body尚无实际停播/队列抢占/ACK实现，不能诚实广告已支持；先停止清队列再ACK |
| 音频 | mochi-pcm-v1，输入16kHz单声道s16le | 待实现采集/播放/背压，播放后才ACK；不宣称原版小智Opus网络互通 |
| 管理 | Brain不透传BLE管理命令 | 音量/亮度/休眠如需Brain入口须明确协商；远程不设置安全阈值或清硬件锁 |

## Schema不是全部运行时契约

只读查看`app/gateway/body_models.py`发现，hello JSON Schema没有完整表达后置校验：cancel_ack=false、nod/rest能力及max_action_ms=3000可以通过导出Schema，但BodyHello运行时会拒绝。Body检查保留了这些Schema反例，没有导入或执行Brain的Pydantic模块。应由Brain补充对外约束或双方保留运行时正反例。

`simulated`不能授予动作权限。Body的LocalLimits.reviewed仍为false，尚未完成电池/温控/机构实物评审；目前默认动作能力应为空，仅对已实现的软件夹具广告模拟能力。Brain额外的电量/采样有效期门槛不替代Body最终保护。

## 下一步联调验收

先确定版本指纹、身份与能力，再实现Body传输/会话/取消适配，用明确模拟的无电机夹具完成状态、拒绝、音频、取消及断线/重连测试。之后才是ESP-IDF目标外设验证与后续B7实体评审。BODY-014仍开放，双方确认、协议冻结和硬件测试均未完成。

Brain目录、环境及源码均未改动；Body核对不启动Brain服务，不读取凭据配置，不以Brain侧评测替代Body测试。
