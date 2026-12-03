# Mochi Body BLE 接口 · body-mgmt/0.2-draft

状态：接口设计与宿主机策略/分片测试，未完成ESP-IDF应用、手机App或BLE射频联调。UUID由本项目分配，不冒充Bluetooth SIG标准特征。机器可读定义见 [gatt.json](../protocol/body/gatt.json)、[字段索引](../protocol/body/GATT_index.md)、[状态Schema](../protocol/body/status.schema.json)、[控制Schema](../protocol/body/command.schema.json)。

## 设备发现、配网与绑定

ESP32-S3内置Wi-Fi/BLE承担全部标准版无线能力，不增加独立无线模块。广播使用管理服务UUID和协议主版本，不广播电池温度、主人身份或Wi-Fi凭据。启用BLE隐私与可解析私有地址，广播名称可用`Mochi-xxxx`短标识，不能把MAC当作身份认证。

本地长按/组合触摸确认后打开60秒配网/绑定窗口，超时关闭。使用ESP-IDF Unified Provisioning / protocomm **Security 2（SRP6a + AES-GCM）**；每台独立的用户名/强随机口令经本机QR/显示等可信方式交付手机，设备保存salt/verifier。拒绝Security 0、空PoP/通用出厂口令及静默降级。生产QR生成/存储、NVS加密、Flash Encryption/Secure Boot和手机SDK兼容性仍待实现与测试。

ESP-IDF 6.x已把旧`wifi_provisioning`迁至托管组件`espressif/network_provisioning`，API前缀相应改为`network_prov_*`；不能把5.x示例原样称作6.x可编译工程。当前参考6.1.1文档，组件精确锁定与实际编译尚未完成。[官方迁移说明](https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/migration-guides/release-6.x/6.0/provisioning.html)、[Unified Provisioning](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/provisioning/provisioning.html)

配网成功不等于所有权绑定。安全protocomm自定义端点`owner-bind`必须同时验证设备独有凭证、当前物理确认窗口和新所有者身份，创建所有权记录并绑定经验证的BLE身份。BLE bonding不自动授予主人权限。重新绑定/清除密钥需要本地物理确认，远程没有“恢复出厂并接管”命令。

管理GATT需要加密、认证、绑定主人三项条件；规划LE Secure Connections并具有MITM保护的配对/OOB流程。屏幕与触摸可承载用户确认，但具体IO能力与手机兼容性还需联调，不能在实现不支持时悄悄改为Just Works。来自GATT JSON的`authenticated:true`之类字段无效；权限上下文只由NimBLE/所有权层产生。

配网结束后继续保留管理BLE，因此不能使用释放蓝牙控制器全部内存的FREE_BTDM事件处理。配网与自定义GATT共用一个已初始化的BLE Host；持久服务注册、配网服务启停及缓存失效/Service Changed须按最终SDK示例验证，不能同时启动两套Host。

## 状态与字段语义

| 类别 | 字段 | 约定 |
|---|---|---|
| 电池 | soc_percent、charging_state、temperature_C、sample_age_ms | 未获得PCM/NTC/电量计有效采样时为null/unknown，不伪造0℃或0% |
| 机芯温度 | core_temperature_C、core_sample_age_ms | 独立测温点；ESP芯片内部温度不能替代电池NTC或整机热点 |
| Wi-Fi | state、rssi_dbm、profile_type | connected需区分关联/IP与服务可达；手机热点作为普通2.4GHz STA配置 |
| 4G | state、rat、rssi_dbm、rsrp_dbm、rsrq_db、sinr_db | 标准版not_present；断电powered_off；模组未知值映射null。RSSI与RSRP不能混用 |
| 设备 | device_state、uptime_ms、firmware_version、active_transport | 离线仍保留本地状态机；协议版本与固件版本分开 |
| 参数 | requested/applied volume、brightness | 0–100为请求尺度，不是无条件输出。上报本地限幅后实际值 |
| 安全 | safety_latched、safety_events、safety_events_dropped | 事件含序号/设备时钟；断线补读最近8条。溢出可见；读取事件不清除硬件锁存 |
| 动作 | state、source、seq、command_id | 区分accepted/running/completed/rejected/cancelled/fault；ATT写入成功不是动作完成 |
| 会话 | boot_nonce、session_nonce、session_epoch | 不可预测随机量由设备安全RNG/会话层提供；示例中的固定值只用于模拟 |

标准Battery Service `180F/2A19`只提供有效电量百分比；温度/充电状态走自定义服务，不能杜撰SIG特征。Device Information `180A/2A26`可公开最小固件版本；详细状态均需主人授权。

**关机充电边界：**若硬件切断主控，BLE不广播，无法实时读充电状态/温度。App必须显示离线、最后接收时间及过期标记。不能为了“App始终在线”隐式改变关机充电电路；如增加常开监控域，须另立功耗与热设计评审。

## 手机控制

唯一控制入口为`control_request`，Write with response，内容为严格Schema对象：

```json
{"protocol_version":"body-mgmt/0.2-draft","boot_nonce":"00000000000000000000000000000000","session_nonce":"11111111111111111111111111111111","session_epoch":1,"seq":1,"expires_at_device_ms":2000,"op":"wag_tail","payload":{"angle_deg":15,"duration_ms":500}}
```

上述nonce为模拟占位，真实设备不使用固定nonce。App先读取当前会话与设备单调时钟；期限必须在当前时间之后且不超过2秒。每个已认证BLE/Brain流分别递增seq；重复、过期、旧会话、未知字段/操作、NaN/Infinity均拒绝。进程重启/网络切换/WS重连后重新取会话，不重放动作。

| op | payload | 结果 |
|---|---|---|
| set_volume | percent整数0–100 | 本地电源/热预算限幅，回报applied |
| set_brightness | percent整数0–100 | 同上，不开放电流或温控阈值写入 |
| sleep | 空对象 | 停止动作，进入由电源管理器审查的休眠流程 |
| stop | 空对象 | 停止当前动作，不清除硬件/安全锁存 |
| wag_tail | angle_deg、duration_ms | Schema草案上限±25°/2000ms；真实本地限值可更严，默认未审阅时拒绝动作 |

没有任意GPIO、PWM、AT透传、保险/NTC旁路、温度阈值修改或解除安全停止指令。BLE与远程WSS经过同一ControlGate/本地执行器，设备持续复查新鲜传感器、过温、低电压、充电态、堵转和硬件切断信号。已受理动作遇到异常或会话变化立即停止，不等待手机再次请求。

结果携带`session_epoch + source + seq`关联键；Brain另保留原`message_id`作为`command_id`。状态拒绝包括UNAUTHENTICATED、WRONG_SESSION、REPLAY、EXPIRED、RANGE、SAFETY、BUSY、UNSUPPORTED。重复动作不重复执行；App应查询结果，不能自动更换ID重试物理动作。

## MTU、分片与限速

不假设手机协商大MTU。MTU23时ATT值最多20字节；8字节小端头`<HHBBH`后剩12字节载荷，字段顺序见`gatt.json`。完整消息最多2048字节，控制JSON另限512字节；MTU最多按247处理。一个连接/流同时只装配一条消息，拒绝乱序、重复或交错，2秒超时，断开即丢弃部分消息。

`firmware/body/host/ble_framing.py`已验证23/247 MTU、超长、乱序、超时及断线清理。它不实现无线、配对或加密。JSON解码器还须拒绝重复键、非法UTF-8、非有限数和深度超限，再执行Schema及权限校验；该目标解析器尚未集成。

流号为状态1、控制2、结果3、安全事件4、其他授权读取5，接收方必须匹配当前特征的流号；分片头不是认证凭证。2KiB消息预算与最多8条事件的状态快照配合，MTU23下最多171片；通知中的丢片通过重新读取快照恢复，不靠复发物理动作恢复。

常规遥测计划1Hz、状态变化立即通知；动作进度最高5Hz；控制入口计划5请求/秒突发10，超限返回BUSY。安全事件走indication和可补读事件环，不能依赖手机收到通知才执行保护。这些速率是设计目标，未作BLE吞吐验收。BLE不传实时语音，Wi-Fi/BLE共享射频时间，语音期间缩减扫描/遥测负载。[ESP32-S3共存文档](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/coexist.html)
