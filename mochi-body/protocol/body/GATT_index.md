# BLE GATT 字段索引（由脚本生成）

服务 UUID：`7835a100-6fe9-4b08-9af4-a864d40c0020`。完整语义见 `docs/BLE_interface.md`。

| 特征 | UUID | 属性 | 说明 |
|---|---|---|---|
| status | `7835a101-6fe9-4b08-9af4-a864d40c0020` | Read,Notify | 设备全量状态快照 |
| applied_settings | `7835a102-6fe9-4b08-9af4-a864d40c0020` | Read,Notify | 请求值与本地限幅后的音量/亮度 |
| control_request | `7835a103-6fe9-4b08-9af4-a864d40c0020` | Write with response | 经分片的严格命令对象；仅此入口接受控制 |
| command_result | `7835a104-6fe9-4b08-9af4-a864d40c0020` | Read,Indicate | 已接收/拒绝/执行进度和结果，不能用ATT写成功替代执行成功 |
| safety_events | `7835a105-6fe9-4b08-9af4-a864d40c0020` | Read,Indicate | 最近8条事件、丢失计数及锁存态 |
| owner_status | `7835a106-6fe9-4b08-9af4-a864d40c0020` | Read | 所有权状态；绑定走protocomm安全端点，不写明文所有权标志 |
| capabilities_session | `7835a107-6fe9-4b08-9af4-a864d40c0020` | Read | 功能、协议版本、boot/session随机量、设备单调时钟和本地已审阅状态 |
