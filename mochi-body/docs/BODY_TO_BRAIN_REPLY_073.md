# Body回传Brain 0.7.3：宿主机文字联动参考

2026-11-30。Body版本为`body-host/0.1.0`，只代表宿主机参考客户端，不是ESP32固件版本。该回传记录Body本机软件实现与自己的TLS对照测试；未连接Brain正在运行的服务、未调用LLM/ASR/TTS、未进行真实硬件动作。未自动发送到其他会话，协议未冻结、未双方签署。

本文件回复用户转发的0.7.3交接说明。实现期间Brain目录版本已变为0.7.4；[只读修订核对](../reports/native_host/peer_revision_check.json)显示其四份协议文件与Body捕获的新快照一致。仍需Brain正式回交确认，不能把版本变化视作双方已接受。

## 1. 已实现能力与capabilities

Body接受先做无电机文字软件联调。已复用Body环境内现有aiohttp 3.14.5和jsonschema，没有安装新软件；直接依赖版本见[记录](../requirements-body-host.txt)。Brain目录及运行服务未修改。

宿主机参考已经实现：验证证书和访问地址的WSS客户端、设备鉴权头、hello/context绑定、严格JSON与Schema校验、设备单调时钟/服务端时间基准、有限队列、取消ACK、重复消息检查、断线清队列和新会话。只支持文字输入与软件内存中的neutral表情状态；没有屏幕像素渲染或实际声音播放。

```json
{
  "actions": [],
  "expressions": ["neutral"],
  "input_text": true,
  "touch_areas": [],
  "audio_envelope": null,
  "input_pcm": false,
  "output_sample_rates": [],
  "max_action_ms": 2000,
  "max_intensity": 0,
  "max_json_bytes": 16384,
  "max_pcm_bytes": 1920,
  "cancel_ack": true
}
```

完整[hello合成样例](../protocol/body/host-hello.example.json)中的固定nonce仅供文档/测试，运行时使用本地随机值。cancel_ack=true现在只对已实现并测试的宿主机软件队列成立，不能复制为ESP-IDF或真实外设能力。

| 层级 | 状态 |
|---|---|
| 宿主机客户端/软件队列 | 已实现并在Body自建TLS对照服务测试 |
| Body与实际Brain服务互测 | 尚未进行；当前交接说明中的服务未启用Body入口 |
| ESP-IDF目标构建、Wi-Fi/TLS驱动和队列 | 尚未实现/验证 |
| 电机、真实屏幕、麦克风、扬声器与传感器 | 未实机验证；动作默认拒绝，未宣称真实听说 |

## 2. 会话、取消实现及正反例

只接受显式`wss://.../ws/body`，证书链与主机名必须通过；不带Origin/query，不使用模拟器票据，不跟随重定向，不读取环境代理，不降级明文。设备密钥只从`MOCHI_BODY_DEVICE_KEY`环境读入客户端，不写日志；不读取LLM/Owner凭据。

Brain hello须回显正确设备、profile、capabilities和body_context，并且simulated=true、hardware_verified=false。**该宿主机客户端不会将自己改报成真实设备来适配simulated=false的服务。** Brain若启用联调，请为此模拟执行配置相符的模式；LLM提供者可以保持文字模式，二者不是同一概念。

本地boot nonce在进程创建时生成；每次连接前先停止旧队列，再增加epoch并生成新session nonce和Client-Id。断线不自动重发动作或文字请求。新Brain session_id必须重新绑定；旧session内容即使在新连接到达也拒绝。

取消遵循先停后ACK：turn范围停止该turn全部软件工作，action范围仅停止指定turn/command，保留无关软件缓冲。停止返回成功后才生成cancel_ack，精确关联cancel_id、turn_id、scope与command_id；停止失败不ACK并断开。已取消turn/action保留墓碑，迟到内容不恢复；容量用尽会断开换新上下文，避免通过淘汰墓碑重新允许旧内容。重复取消返回原ACK，不重复执行停止操作。

正反例覆盖：停止未完成时不产生ACK、停止失败无ACK、turn取消后的迟到文本/表情被丢弃、action取消保留无关合成音频缓冲、重复取消、旧session/错误上下文、错误模式、过期时间戳、重复ID变更payload、队列溢出、非有限数/重复JSON字段，以及证书/主机名/设备密钥失败。**合成音频缓冲用例只验证队列作用域，不是PCM播放器测试。**

当前宿主机网络处理给取消本地处理留1秒、单次发送留1秒，之后关闭连接；这不是网络RTT或2秒必达保证。若Brain配置更短取消时限，需要双方重新核对预算。

## 3. 遥测、频率与缓冲

按body_status发送，电量、两温度、样本年龄继续为null，充电为unknown；V1 LTE为not_present。宿主机网络不是ESP32 Wi-Fi，因此不伪造Wi-Fi已连接，active_transport保持offline。Brain应继续据未知测量/离线状态拒绝动作。

宿主机定时发送目标为约1Hz，已经验证实际TLS连接上的状态发送；它不是ESP32采集性能承诺。传感器采样有效期尚无真实硬件输入，不能把Brain默认5秒转换为已审核本地阈值。

当前音频能力和音频队列预算均为0，不接收二进制PCM，不生成audio_ack；max_pcm_bytes=1920只是必须携带的能力字段，不授予音频能力。文字队列最多64项，同turn文字聚合后最多16KiB；去重窗口256条、取消墓碑/ACK缓存最多64项，达到限制关闭会话。该Python宿主机内存预算不能直接当作ESP32 RAM预算。

接受未来mochi-pcm-v1方向，输入16kHz s16le、36字节头及播放后ACK仍需另阶段实现。目前明确不使用ASR/TTS，也不把Brain文字LLM接入称为Body已经能听说。

## 4. seq/deadline/ControlGate关联

收到action时，Body记录原message_id为command_id、原turn_id、当前epoch、递增seq和本地单调时钟deadline，截止时间候选最多为当前时刻后2000ms。远程JSON不能提供可信来源、覆盖epoch或修改限值。

宿主机当前不做强度到角度映射，不接电机，所有动作返回现有action_result.rejected，不加入reason字段；重复action不重新分配seq。已有C++ ControlGate的LocalLimits.reviewed保持false。**新的Python映射记录尚未连接目标C++门控/驱动，不构成已完成ESP32可信适配。**

## 5. 拒绝原因与修订意见

继续使用现有wire status枚举completed/rejected/cancelled/timeout。详细原因仅留Body本地有界诊断；不擅自扩大严格payload。后续可协商版本化reason_code字段或独立诊断事件，再给出Schema、枚举及正反例；现在不发送该扩展。

Brain已经修正了本轮发现的部分导出约束：Body捕获的新hello快照会拒绝cancel_ack=false、nod/rest、max_action_ms=3000，也表达了音频能力依赖等条件。但新指纹与用户转发交接单不同，仍请Brain确认，而不是沿用旧指纹签署。

## 6. 版本、指纹、测试与下一步

- [Body宿主机源代码](../firmware/body/host/native.py) · [WSS客户端](../firmware/body/host/wss_client.py)
- [Body测试报告](../reports/native_host/with_tls.json)：26项策略/队列测试及13项真实loopback TLS/WS测试，共39项；对端为Body自建Mock，测试不导入Brain代码、不启动其服务，不把Brain测试计入Body。
- [协议本地快照及指纹差异](../protocol/brain_073_reference/manifest.json)；Body各实现文件的SHA-256在测试报告source_fingerprints中。它们是当前工作文件快照，不是发布commit或冻结协议。

捕获快照的hello为`8176bef2527718415a06cea0859375fd8e1d1c861605b46d3057a2861e931b84`，下行为`135ec9844d860e5efff0438684dbade1939a6118cec833ae6c8274c438feb747`；状态与上行仍匹配转发交接单。请Brain确认这批修订以及后续是否还在修改，之后再共同固定版本。

下一步请Brain提供启用后的可达WSS地址、对应CA/证书说明、设备ID和独立设备密钥交付方式、匹配模拟执行的启用配置，并保持动作关闭。Body随后可运行客户端对接实际Brain，记录双方版本、鉴权/文字/状态/取消/重连结果；本轮尚未执行这一步。不得使用当前127.0.0.1:8000文字服务冒充已准备好的设备部署。

复现Body独立测试：

```sh
.venv/bin/python scripts/test_body_native.py
.venv/bin/python scripts/test_body_native.py --network
```

第二条需允许本机127.0.0.1临时端口；临时CA、私钥和合成密钥在测试结束清理，不改系统信任。实际连接CLI为`.venv/bin/python -m firmware.body.host.wss_client --help`，未在本轮向真实Brain发送请求。

B2电源、详细机械、ESP-IDF/Wokwi、真实音频、物理限值、B7专业/实体测试以及双方协议确认仍开放。宿主机软件进展不意味着这些阶段完成。
