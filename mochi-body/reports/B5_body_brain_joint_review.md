# B5 Body × Brain 0.8.0 跨进程 WSS 联调验证报告 · BODY-014 · 2026-11-30

**结论：`PASS`（8/8 项跨进程 WSS 场景通过，物理动作计数 `physical_actions = 0`，双方协议草案与安全门约束严格保持未放松）。**

本测试由 `mochi-body` 侧独立脚本 [test_body_brain_joint_B5.py](../scripts/test_body_brain_joint_B5.py) 发起，在不修改 `../mochi-brain/` 任何文件、不读取私有 `.env.*` 密钥的前提下，使用临时 ECDSA P-256 自签 CA/服务端证书与隔离 `MOCHI_DATA_DIR` 启动真实 `mochi-brain 0.8.0` 进程，并调用 `mochi-body` 宿主机参考客户端 [wss_client.py](../firmware/body/host/wss_client.py) + [native.py](../firmware/body/host/native.py) 完成真实跨进程 TLS 1.2+ `/ws/body` 联调。

## 双端版本与契约指纹（分别独立记录）

| 侧别 | 版本 / 标识 | 契约 / 源码指纹 |
|---|---|---|
| **Body 宿主机客户端** | `body-host/0.1.0` | 固定参考契约 `protocol/brain_073_reference/manifest.json` SHA256 `7fe2a4949b0a7ac3...` |
| **Brain 服务端（只读调用）** | `mochi-brain 0.8.0` | `contract_revision` `sha256:524dddb46e8a98413...` |
| **传输安全配置** | `TLS 1.2+` · `ECDSA P-256` · `wss://127.0.0.1:<ephemeral>/ws/body` | 严格证书校验 + `Authorization: Bearer` + `Device-Id` + `Client-Id`（无 Origin / 无 query） |

## 跨进程联调场景实测矩阵（原始 JSON 见 [joint_brain_080.json](native_host/joint_brain_080.json)）

| 编号 | 场景 | 结果 | 实测细节 |
|---|---|---|---|
| `JT-01` | Reject plaintext ws:// endpoint | **PASS** | `rejected with endpoint_requires_verified_wss_body` |
| `JT-02` | Reject untrusted CA certificate | **PASS** | `rejected with certificate_validation_failed` |
| `JT-03` | Reject wrong Bearer device key | **PASS** | `rejected with wss_connect_failed` |
| `JT-04` | Verified TLS handshake & body-hello binding | **PASS** | `epoch=1, provider_mode=mock, session_bound=True` |
| `JT-05` | body_status + text_input dialogue (strict additionalProperties:false) | **PASS** | `frames=19, types=['behavior_plan', 'companion_notice', 'device_snapshot', 'event_receipt', 'expression', 'text_delta', 'trace'], text_chars=27, provider_services_leaked=False` |
| `JT-06` | Motion intent blocked (actions=[], physical_actions=0) | **PASS** | `action_frames=0, local_motion_requests=0` |
| `JT-07` | Turn interrupt cancel -> local stop -> cancel_ack barrier -> recovery | **PASS** | `cancel_received=1, cancel_acks_cached=1, t3a_residual_items=0, post_cancel_turn_ok=True` |
| `JT-08` | Disconnect & reconnect fresh session_id + epoch++ + zero replay | **PASS** | `queue_cleared_on_close=True, session_changed=True, epoch=1->2, post_reconnect_turn_ok=True` |

## 显式工程边界与未闭合项

- **软件联调而非实机验收**：本轮使用 `provider.mode = mock`、`simulated = true`、`hardware_verified = false`、`actions = []`；`physical_actions = 0`、`safety_approval = false`、`protocol_frozen = false`、`joint_confirmation = false` 均原样保留。
- **独立统计口径**：不将 `mochi-brain` 自身单元测试计入 `mochi-body` 验收基数。
- **ESP32-S3 真机链路**：固件侧已完成 `esp_brain_wss.hpp`（基于 ESP-IDF `esp-tls` + `mbedtls` + `cJSON` 的 RFC 6455 WSS/信封/取消屏障适配，见 [esp_brain_wss.hpp](../firmware/esp32s3_app/main/esp_brain_wss.hpp)），待真机板卡到位后在局域网 `wss://<Mac-LAN-IP>:8443/ws/body` 上配合 SNTP 对时与 ECDSA P-256 CA 完成 `B7` 实机联调。
