# 给 Mochi Body 的 Brain 联动交接说明

2026-11-30。Brain侧供转发的说明，未自动发送到其他会话；不代表Body接受、双方签署或协议冻结。已只读阅读Body的docs/BRAIN_HANDOFF.md和PROJECT_SCOPE.md，不修改Body环境或源文件。

## 可直接转发

Mochi Brain当前源码版本0.7.4（已运行的文字服务沿用原本机配置），已完成本机软件闭环、真实LLM文字接入和本机TLS验证。当前使用qwen3.8-omni-flash的文字接口，ASR/TTS尚未配置，llm模式明确拒绝录音和语音合成。LLM密钥只在Brain后端保管，不下发Body；Body使用独立设备凭据。

请先推进无电机的软件联调，真实硬件、电源与本地限值审核仍独立验收。不要将Brain的486项Python测试与2项前端测试计入Body完成度。双方协议仍为草案。

请按以下契约实现并回传当前能力、阻断项和测试结果。

### 1. 版本

- Brain envelope：0.1-draft。
- 原生传输profile：mochi-body-v1-draft。
- body_status.payload：body-mgmt/0.2-draft。
- BLE管理命令与Brain交互envelope分开，不直接透传或互相冒充。
- 0.7.3新增的是LLM-only模式，没有把设备协议冻结或声明原版小智兼容。

### 2. 连接与启用

真实设备连接路径为/ws/body，不使用模拟器的/ws/device和本机票据。正式部署形式为：

```text
wss://<运行Brain的Mac可达地址>:<TLS端口>/ws/body
Authorization: Bearer <独立设备密钥>
Device-Id: body:<设备标识>
Client-Id: <每次连接的新UUID>
```

Body验证服务器证书链和访问地址，不带Origin和URL query。不要把127.0.0.1当成ESP32可达的Mac地址。

当前正在运行的服务是127.0.0.1:8000的本机文字对话，body.enabled=false、动作关闭，还不是可供实体设备连接的部署。Brain侧须另行启用设备入口、准备设备ID/独立密钥、可达WSS地址与匹配证书/CA后，才交付实际连接参数；不要自行猜地址或复用LLM/Owner密钥。

### 3. 握手与会话

5秒内发送hello，包含device_id、firmware_version、body_context与capabilities；以body-hello模型及运行时约束为准。BodyContext包含boot_nonce/session_nonce/session_epoch。Brain返回新的session_id和server_time；后续消息带完整device/session/turn/message UUID与带时区时间戳。

每次重连使用新Brain session，按Body本地规则更新上下文。网络切换、掉线或重启先撤销旧播放/动作队列，再重新鉴权，禁止重放旧物理动作。boot/session上下文变化、uptime回退或simulated不匹配会导致断开。

### 4. 能力只按已实现内容广告

初期actions=[]，不启用电机。屏幕、触摸、输入文字和音频也只广告实际已实现的软件能力。input_text=true可用于合成客户端文字联调；不代表设备已能语音识别。

原生动作运行时仅接受wag_tail/blink_request能力，max_action_ms≤2000；nod不映射摇尾，rest不映射sleep。blink_request由本地屏幕渲染器处理。强度/时长只是高层请求，由Body本地映射并经过可信来源、seq、epoch、本地deadline及ControlGate。

LocalLimits.reviewed=false时不得宣称真实电机已可执行，也不能因Brain请求或simulated=true解除限制。

### 5. 遥测

使用body_status原样保留电量/充电、电池温度与机芯温度、样本年龄、网络、固件、请求/实际音量亮度、安全锁/事件和动作关联信息。未知保持null；不构造正常电量或正常温度来通过检查。

Brain默认遥测到达/样本新鲜度预算为5秒；频率请Body回报实际可实现值后共同确定，可先以约1Hz的软件状态夹具试验，不能据此承诺ESP32性能。真实动作还要求已知有效样本、电量>10%、不充电、无安全锁/事件缺口及无待取消回执。这些只是Brain附加限制，Body本地安全门仍可否决。

### 6. 取消是首个必须实现的阻断项

当前Brain运行时要求capabilities.cancel_ack=true。Body尚未实现真实取消/队列时，不能只填true来绕过握手。

先实现：按scope停止执行、清对应队列、拒绝迟到旧turn内容，再发cancel_ack。ACK精确关联cancel.message_id、turn_id、scope及command_id；默认2秒未确认会断开。turn取消与单action取消区分，后者不清无关对话音频。掉线由Body本地立即停止，不等待Brain重连。

### 7. 动作回执与拒绝原因

command_id关联action.message_id，保留原turn_id。action_result当前只含command_id与status，status仅completed/rejected/cancelled/timeout。accepted/running属于过程遥测，不算完成。

拒绝先按现有rejected返回，具体本地原因保留Body自身诊断；需要上报原因时双方另定字段，不擅自添加reason或新状态枚举，否则会被严格模型拒绝。Brain不配置温控/欠压阈值、不清硬件锁、不直接发GPIO/PWM。

### 8. 音频阶段

第一阶段优先打通鉴权、状态、文字/表情、拒绝、取消和重连。当前真实LLM配置不接收语音；可单独使用明确Mock的语音夹具验证软件PCM，不能称作真实听说。

现有音频提案为mochi-pcm-v1：输入16kHz单声道s16le；输出从设备广告的16/24/48kHz中按实际TTS块校验。二进制头36字节，带Turn ID、序号、相对时间及长度。输入payload≤min(1920,协商上限)，输出≤min(6400,协商上限,100ms样本数)，最多8帧在途；播放完成后才ACK。细节以对接说明为准。在线Opus与小智原生hello仍未实现。

### 9. Brain接受的自身待办

Body指出的hello Schema/运行时不一致已在0.7.4修正；具体约束、正反例和新指纹见文末逐项回复。Schema仍不能替代有状态会话与硬件验证。

Brain另需提供可达WSS部署与证书/独立凭据、联调启用配置及真实语音服务。不能把这些工作算成Body已完成。

## 请Body回传

1. 已实现的软件能力清单与capabilities样例，区分宿主机夹具、ESP-IDF目标驱动和实机验证。
2. WSS/身份/会话适配及取消队列与ACK的实现计划和正反例。
3. 实际可用遥测字段、频率/样本有效期、音频格式及帧/缓冲预算。
4. 本地seq/deadline/ControlGate与command_id/turn_id的关联方案；真实动作继续保持默认拒绝。
5. 拒绝原因扩展建议及其他不接受/需要修订的协议条款。
6. Body版本/文件指纹、已通过测试与明确未完成项。之后再记录联合测试和双方确认，不能直接宣布冻结。

## 对照文件与本次指纹

Brain根目录：/Users/kkie/toyPrograms/Mochi/mochi-brain。

| 文件 | SHA-256 |
|---|---|
| protocol/body-hello.schema.json | 8176bef2527718415a06cea0859375fd8e1d1c861605b46d3057a2861e931b84 |
| protocol/body-status.schema.json | 0256c51e22a1dff29dbac26d5b6505fc41cbd55c473c97c0ed291ba2483e16a7 |
| protocol/uplink.schema.json | b879f12d080e5a502bdb3f78206f36c9edad0ceb00b59841ed878aafa027dbb1 |
| protocol/downlink.schema.json | 135ec9844d860e5efff0438684dbade1939a6118cec833ae6c8274c438feb747 |

这些是0.7.4当前草案快照，不是冻结指纹；完整修订与实现散列见body-contract-manifest.json。

- [完整协议说明](../protocol/body-integration.md)
- [当前待确认清单](../protocol/body-readiness.json)
- [Body hello Schema](../protocol/body-hello.schema.json) / [状态 Schema](../protocol/body-status.schema.json)
- [LLM当前运行说明](llm-live.md) / [TLS说明](tls.md)
- [Body原交接单](../../mochi-body/docs/BRAIN_HANDOFF.md)

## 0.7.4 对Body交接单的逐项回复（当前有效）

本节更新前文0.7.3状态，当前Brain源码版本为0.7.4。职责、会话分离、未知值保留、Body最终安全否决权、无电机起步及不声明小智互通均接受为联调提案；双方尚未签署。

| Body请求补充项 | Brain当前答复 |
|---|---|
| 最终地址与证书/身份 | 正式地址尚未分配。现有本机文字服务不是设备部署。目标为wss://<Mac可达IP或域名>:<TLS端口>/ws/body，需提供覆盖访问地址的证书链/CA及独立设备密钥。以下开发配置可复现，未启动远程监听。 |
| 稳定修订与正反例 | 已提供protocol/body-contract-manifest.json，固定核心实现/Schema/配置/测试文件SHA-256；提供46个JSON、6个PCM和7个有状态会话例子。它们是本次草案快照，不是冻结版本。 |
| 拒绝原因 | 继续使用action_result.status=rejected，保留command_id和turn_id；不单方新增reason、fault、accepted/running枚举。具体原因由Body本地诊断记录，扩展字段另行协商。 |
| 物理映射/seq/deadline | 映射由Body可信WSS适配层负责；收到高层请求后按Body单调时钟生成受限有效期和对应seq，保留Brain命令/轮次ID。Brain UTC不当作设备单调时钟。参数未审核时拒绝，重连不重放。 |
| 遥测/音频预算 | 提议1Hz状态夹具，Brain默认到达/样本年龄预算5秒；等待Body确认实际能力。PCM输入16k/mono/s16le，输出协商16/24/48k，头36字节；输入≤min(1920,设备上限)，输出≤min(6400,设备上限,100ms)，8帧在途。JSON控制≤30/s，总输入帧≤400/s；这些是Brain当前接收条件，非Body性能承诺。 |
| hello Schema差异 | 已修正：cancel_ack必须显式true，动作能力仅wag_tail/blink_request，max_action_ms≤2000；重复能力、neutral回退和PCM envelope依赖也导出。仍需会话状态检查；Schema通过不代替鉴权、ID关联或硬件验收。 |

### 开发启用方式

纯软件Mock配置为config/body-local.example.yaml。需在Brain进程环境安全配置MOCHI_BODY_KEYS，再使用已准备的证书：

```bash
cd /Users/kkie/toyPrograms/Mochi/mochi-brain
.venv/bin/mochi serve --config config/body-local.example.yaml --port 8443 \
  --tls-cert /absolute/path/server-chain.pem --tls-key /absolute/path/server.key
```

仍默认只监听127.0.0.1，供本机软件客户端使用。非loopback监听需显式--host和TLS，实际部署与证书访问地址待共同确定。本轮没有创建真实设备密钥或开启设备可达服务。

需要真实文字LLM的软件联调时，使用config/body-linked-llm.example.yaml并显式--env-file .env.llm.local；设备密钥从独立Brain进程环境配置。不要把包含LLM密钥的私有文件交给Body。该配置保持模拟执行标记和动作关闭，并明确没有ASR/TTS。

### hello最小例子

使用evaluation/fixtures/body-contract-vectors.json中的hello.no-actuators：actions=[]、expressions=[]、input_text=true、cancel_ack=true。这仅用于已经真实实现取消逻辑的无电机软件客户端；Body尚无取消队列时仍应先实现并验证，不可虚报true。

固定UUID、nonce和timestamp只用于文件校验；网络联调由各端生成真实上下文、当前UTC和新会话，不能原样重放静态例子。

### 样例与校验

- evaluation/fixtures/body-contract-vectors.json：46个JSON正反例、6个PCM hex帧及7个有状态场景。
- evaluation/body_contract.py：分别运行独立JSON Schema校验与Pydantic运行时解析、校验PCM，并检查修订指纹。
- tests/test_body_contract.py：执行7个会话场景，包括epoch/时间/模式变化、旧session、未知动作、错误/正确取消ACK与取消超时。
- evaluation/phase7_network.py与wss_network.py：保留真实loopback传输和证书校验；均为Brain自身的合成客户端证据。

```bash
.venv/bin/python evaluation/body_contract.py --output-dir /tmp/mochi-body-contract
.venv/bin/pytest tests/test_body_contract.py -q
.venv/bin/mochi evaluate --suite full
```

Body可以只读取Schema和JSON/hex例子，用自己的实现独立验证，无需导入Brain模块或使用Brain环境。模型与JSON Schema不被宣称在所有词法/数字边界上完全等价；本次修正与结果覆盖所列契约条件和例子。动态身份、时间窗、取消/命令关联仍由会话层判断。

通用下行Schema仍包含模拟器可用的nod/rest，不代表Body支持；原生Body hello能力和适配器继续拒绝这些映射。DownCancel的action范围缺command_id约束也已补入Schema，与原运行时一致。

最新指纹以[修订清单](../protocol/body-contract-manifest.json)为准；旧Body差异检查应刷新只读快照并预期原先的错误hello被拒绝。

## 0.8.0 契约对齐与宿主机跨进程 WSS 互测

2026-11-30。Brain 版本已升级至 `0.8.0`，`body-hello`、`body-status`、`uplink` 三份 Schema 与 Body 0.7.4 只读快照逐字节一致；`downlink.schema.json` 仅新增了面向网页模拟器的可选字段 `DeviceSnapshot.provider_services`。

为避免网页端内部 Provider 视图破坏严格校验的 Body 客户端，Brain `0.8.0` 已在 `BodyAdapter.encode()` 与 `/ws/body` 服务端 `hello` 中仅向网页模拟器输出 `provider_services`，原生 `/ws/body` 下行不携带该字段（同时兼容 Brain `0.8.0` 与 Body 现有 `0.7.4` 严格下行 Schema）。修订清单已更新至 `contract_revision=sha256:4b04e3f98f9dc28bb1b929fbb94748c762ce93860bca933a9e065fba2e690a9e`。

已使用 Brain `0.8.0` 独立进程（`config/body-local.example.yaml` + 临时自签 CA/服务端证书 + `MOCHI_BODY_KEYS`）与 Body 现有宿主机客户端 `body-host/0.1.0`（只读调用 `mochi-body/firmware/body/host/wss_client.py` 与 `native.py`，未修改 Body 源码）完成首次本机跨进程 WSS 互测：

| 互测场景 | 实测结果 |
|---|---|
| 不可信 CA 证书 | 拒绝（Body 返回 `certificate_validation_failed`） |
| 错误设备密钥 | 拒绝（Body 返回 `wss_connect_failed`） |
| 正常 WSS 鉴权与 `body-hello` 绑定 | 通过（TLS 校验通过，服务端回显 `simulated=true`、`hardware_verified=false`） |
| 1Hz `body_status` 与文字对话 | 通过（未知遥测保持 `null`、`active_transport=offline`，收发 `text_delta`/`behavior_plan`/`expression` 正常） |
| 动作意图（“摇摇尾巴”） | 通过（未广告动作且 `allow_motion_requests=false`，无越权动作下发，`physical_actions=0`） |
| 轮次打断与 `cancel_ack` 屏障 | 通过（旧轮次触发 `cancel` → Body 回传 `cancel_ack` → 屏障释放后新轮次正常收到回复） |
| 断线重连与上下文推进 | 通过（生成新 `session_id`、`session_epoch` 由 1 递增至 2） |

以上为本机 loopback、Mock 提供者、无电机宿主机软件互测证据；`protocol_frozen`、`joint_confirmation` 与 `hardware_tested` 仍保持 `false`，远端 WSS 部署、真实语音音频、ESP-IDF 固件与实体硬件验收待后续推进。

## 0.8.0 局域网 WSS 联调部署就绪说明（供 BODY-014 接入）

已在 `mochi-brain/` 内完成本机局域网 WSS 部署包准备与实测（新增 [setup_body_lan.py](../scripts/setup_body_lan.py) 与 [serve_body_lan.py](../scripts/serve_body_lan.py)，所有私钥与凭据权限均为 `0600` 并已被 `.gitignore` 排除，不含在公开交付包中）：

### 1. 连接参数与证书交付

| 项目 | 当前配置值 |
|---|---|
| 主连接地址（推荐） | `wss://10.21.33.8:8443/ws/body` |
| 备用 mDNS 主机名地址 | `wss://kkiedeMac-mini.local:8443/ws/body` |
| 设备身份 `Device-Id` | `body:mochi-001` |
| 证书算法与有效期 | `ECDSA P-256`（适配 ESP32-S3 mbedTLS 低内存握手），365 天 |
| 证书覆盖 SAN | `IP:10.21.33.8, IP:127.0.0.1, DNS:kkiedeMac-mini.local, DNS:kkiedeMac-mini, DNS:localhost` |
| 设备侧信任根 CA 路径 | `/Users/kkie/toyPrograms/Mochi/mochi-brain/certs/body-lan/ca.pem`（648 字节） |
| 信任根 CA SHA-256 | `44f1a1de4e0dd9057ce74d2c242535ce6f1d4d0c703a289524cf5cfeb2ecb72d` |
| 设备单机密钥文件（仅含 Body 密钥） | `/Users/kkie/toyPrograms/Mochi/mochi-brain/certs/body-lan/device-client.env`（`MOCHI_BODY_DEVICE_KEY`，`0600`，不含 LLM 密钥） |
| 契约修订清单 | `sha256:524dddb46e8a98413031f38481544d4da6ffcf8696aeec02289121341cce2563`（[body-contract-manifest.json](../protocol/body-contract-manifest.json)） |

若路由器 DHCP 分配导致 Mac 局域网 IP 变化，可在 `mochi-brain/` 执行 `.venv/bin/python scripts/setup_body_lan.py` 重新签发证书（默认保留原设备密钥，加 `--rotate-key` 才会轮换密钥）。

### 2. Brain 侧一键启动命令

该服务默认将数据存放在独立的 `data/body-lan/`，可与 `127.0.0.1:8000` 的网页模拟器同时运行互不干扰；且非 loopback 网卡上 `/api/device-session` 与 `/ws/device` 仍保持 `403/1008` 拒绝，仅开放带设备凭据的 `/ws/body`：

```bash
cd /Users/kkie/toyPrograms/Mochi/mochi-brain
# 真实文字 LLM 模式（使用 qwen3.8-omni-flash，simulated=true，动作关闭）：
.venv/bin/python scripts/serve_body_lan.py --mode llm

# 离线纯软件 Mock 模式：
.venv/bin/python scripts/serve_body_lan.py --mode mock
```

### 3. Body 宿主机与 ESP32-S3 接入验证与注意事项

- **已实测通过**：
  1. 真实 LLM 模式（`qwen3.8-omni-flash`）↔ `body-host/0.1.0` 跨进程 WSS 全套 7 项场景通过（流式 `source=api` 文字回复、动作安全拒绝、生成途中打断 `cancel → cancel_ack` 屏障与重连，记录见本机 `evaluation/live-llm/body-joint-llm.json`）。
  2. 局域网地址 `wss://10.21.33.8:8443/ws/body` ↔ `firmware.body.host.wss_client` 实连通过（同时验证非 loopback 访问 `/api/device-session` 返回 `403`）。
- **ESP32-S3 固件接入提示（`BODY-014`）**：
  1. **SNTP 对时**：ESP32-S3 建立 TLS 与发送上行信封前必须先完成 SNTP 同步（证书有效期校验与 Brain `±120s` 时间戳窗口均依赖 UTC 时间；握手后以 `hello.server_time` 锚定单调时钟）。
  2. **网络可达性**：Wokwi 云端默认的 `Wokwi-GUEST` 虚拟 Wi-Fi 无法路由到宿主机局域网 `10.21.33.8:8443`，真固件联调请使用同一 Wi-Fi 下的实体 ESP32-S3 开发板或配置 Wokwi Private Gateway。
  3. **能力与安全门**：继续保持 `simulated=true`、`actions=[]`、`expressions=["neutral"]`（或屏幕已实现的白名单子集），且仅在 ESP-IDF 侧真实实现按 `scope` 停止队列后再声明 `cancel_ack=true`。
