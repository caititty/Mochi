# Phase 7：Body 集成准备

版本 0.7.2（原阶段报告对应0.7.0）；Mochi envelope 仍为 `0.1-draft`，原生传输提案为 `mochi-body-v1-draft`。Brain 侧接口、合成客户端和回归平台已经落地；**双方尚未确认，协议未冻结，未完成实体联调**。Phase 7 中“冻结双方通信协议”仍待 Body 端确认与验证。

本阶段只修改 `mochi-brain/`。只读核对了相邻 Body 的 `docs/PROJECT_SCOPE.md`、`docs/body_brain_bridge.md`、`docs/BLE_interface.md`、`protocol/body/` 和固件纯接口/本地安全门；没有修改 Body 文件，没有运行 Body 环境、固件或硬件。管理协议 `body-mgmt/0.2-draft` 与 Brain envelope 是两层协议。

## 已实现

- `SimulatorAdapter` 与 `BodyAdapter` 共用 WebSocket 消息校验、事件总线、DeviceHub、Agent、语音与编排器。
- 原模拟器 `/ws/device` 与一次性本地票据保留；`body:` 身份段在票据和握手入口均禁用，不能冒充硬件设备。
- `/ws/body` 支持显式开启、独立设备凭据、设备/连接身份绑定及能力协商。默认关闭，动作请求另外默认关闭。
- 原生 `body_status` 保留 Body 的电池温度、机芯温度、未知值、采样年龄、安全事件和上下文；不套用模拟器 45°C 阈值。
- 动作能力、时长、强度与 PCM 大小按设备协商约束；不支持的点头/休息拒绝；文字与 TTS 同步说明不能执行。
- 原生取消需要关联 ACK；等待期间不启动新轮次或动作，超时断开。旧会话数据不能作用于重连后的会话。
- 已导出原生 hello、Body 状态及扩展上下行 Schema；内置只读 Body 契约快照与漂移检查。
- 完整评测继续运行虚拟设备合同、语音取消、多客户端、安全恢复、进程重启，并新增真实 loopback TCP 合成 Body 测试。

## 本机复现

```bash
cd /Users/kkie/toyPrograms/Mochi/mochi-brain
.venv/bin/mochi serve --config config/default.yaml
# 默认仍只启用虚拟设备。
.venv/bin/mochi evaluate --suite full
# 单独检查 Body 项目契约漂移；只读 Body，输出写在 Brain：
.venv/bin/python evaluation/body_audit.py --output evaluation/phase7-body-audit.json
# 单独运行临时 Body 软件客户端；自动生成临时测试凭据并清理进程/数据库：
.venv/bin/python evaluation/phase7_network.py --output-dir /tmp/mochi-body-network
```

TCP 测试需要本机监听权限。评测强制 Mock，不访问真实模型。普通测试与评测不依赖相邻 Body 项目；只有 `body_audit.py` 明确读取该目录。`--body-root` 可指定另一份 Body checkout，发现文件漂移返回非零。

人工联调可用 [Body 配置示例](../config/body-local.example.yaml)。开启前在启动进程环境中设置 `MOCHI_BODY_KEYS`：JSON 对象，键为 `body:` 设备 ID，值为每设备独立、32–128 个可打印 ASCII 字符的高熵随机凭据。支持 1–8 台设备，禁止重复凭据。密钥不写入 YAML/URL/hello，不自动读取 `.env`，配置错误直接拒绝启动；更改凭据需重启服务。`MOCHI_BODY_ENABLED`、`MOCHI_BODY_ALLOW_MOTION`、`MOCHI_BODY_SIMULATED` 可覆盖 YAML。

CLI 默认绑定 `127.0.0.1`；0.7.2增加可选TLS和显式绑定地址，非loopback要求TLS。本轮没有新增公网服务或远程部署。非 loopback 的原生连接必须在可信 ASGI 部署中为 WSS；浏览器 Origin 与任何 query 参数均被拒绝。当前凭据是接入认证，不是硬件身份远程证明。默认 `simulated=true`；显式设置 false 只改变请求的执行标记，**不表示硬件已验证**，hello/snapshot 的 `hardware_verified` 始终 false。

## Body 端交接

完整握手、事件白名单、PCM、取消流程和差异矩阵见 [Body 对接契约](../protocol/body-integration.md)。[待确认清单](../protocol/body-readiness.json) 明确列出尚未确认项；[只读核对结果](../evaluation/phase7-body-audit.json) 记录五份源文件 SHA-256。

Body 的高层意图适配、可信 WSS 来源、seq/epoch、设备单调时钟 deadline 和本地安全门仍需 Body 实现并确认。Brain 没有生成角度、PWM、GPIO 或电机驱动命令。Body 的本地阈值 `reviewed=false` 不受 Brain 配置改变；开启动作请求也不授予物理执行许可。

仍需双方锁定上游版本、确认并实现硬件映射、WSS/Opus、实际音频/断网/安全测试。完成这些验证并由双方记录确认后，才可冻结协议。

## 后续软件补齐：0.7.1

已加入独立开关与凭据的本机所有者管理HTTP/CLI，可在Body离线时管理该身份的记忆、文档、历史与提醒；在线修改会停止相关回复并清理上下文。Body设备凭据仍无管理权限，未新增网页管理UI。详见 [操作说明](owner-management.md) 和 [补齐报告](owner-management-report.md)。

## 后续软件补齐：0.7.2

已实现TLS证书加载、HTTPS Owner客户端、真实来源地址检查及本机CA验证的WSS联测。默认本机HTTP运行保留，远程WSS部署与Body实机验证继续未完成。见 [配置](tls.md) 和 [报告](tls-report.md)。
