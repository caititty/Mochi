# Body 无线与固件架构 · P0.2

范围：新增便于移植的C++17策略核心、硬件端口接口和BLE协议草案；没有安装ESP-IDF、没有连接无线电、没有把空驱动返回值当成成功。代码见 `firmware/body/include`，宿主机测试见 `reports/body_host_tests.json`。

2026-11-28电源约束更新：当前[B2.3候选](../reports/B23_power_design_review.md)采用关机充电，充电时ESP32无电，BLE/Wi-Fi及App实时状态读取不可用。这项产品要求尚未闭合；后续需比较低功耗管理供电域或硬件充电指示，重新计算功耗和热预算。不能把BLE协议字段已定义当作充电时已能上报。运行侧硬件联锁仍有线束/健康信号诊断缺口，不改变ControlGate的本地安全权威。

## 统一路径

```mermaid
flowchart TD
  APP[手机App / 绑定与管理] --> PROV[Unified Provisioning / Security2]
  APP --> BLE[NimBLE GATT / 主人权限]
  WIFI[内置Wi-Fi STA / 家庭或手机热点] --> NET[NetworkManager]
  CELL[未来EC200U / UART硬流控 / PPP] --> NET
  NET --> WS[WSS客户端 / 新会话 / 有界队列]
  WS --> INPUT[协议校验 / 权限 / 去重 / 期限]
  BLE --> INPUT
  INPUT --> GATE[单一ControlGate / 本地动作仲裁]
  LOCAL[本地温度 / 电池 / 堵转 / 硬件异常] --> GATE
  GATE --> EXEC[本地执行器 / 表情 / 动作 / 电源状态机]
  LOCAL --> CUT[独立硬件切断链]
```

BLE负责发现、配网、绑定、状态/参数和近距离控制；语音以Wi-Fi或未来4G上的WSS承载。ESP32-S3的Wi-Fi/BLE共享2.4GHz射频时隙，规划启用共存并限制语音期间的扫描、连接间隔和遥测负荷；延迟、功耗和丢包仍需实测。[官方共存说明](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/coexist.html)

## NetworkManager

| API/输入 | 语义 |
|---|---|
| tick(now, NetworkInputs) | 输入IP、服务可达、LTE电源允许、本地停机/关机充电；输出首选传输、Wi-Fi重试、模块电源请求和会话失效 |
| wifi_failed(now, rng) | 每次连接失败调用一次，500ms指数退避至60s上限，最多20%抖动；不在每个poll中重复计数 |
| websocket_lost() | 即使网络接口没变也递增控制epoch，停止旧动作与音频；实际WSS重连由适配器执行 |
| WifiPort | ESP-IDF事件驱动STA配置；手机2.4GHz热点按普通网络配置存储，不新增“热点模块” |
| CellularPort | 未来独立电源、上电/关机、注册、硬流控PPP；标准版硬件能力为false |
| SecureWebSocketPort | 校验证书/主机名并关联设备身份；传输切换后新建会话 |

Wi-Fi优先。连续服务不可用15秒后，只有“4G已装配 + 电源支路已审阅 + 本地硬件允许”才请求4G供电。LTE可用后切换；Wi-Fi恢复持续30秒且当前传输保持至少60秒再返回，减少反复切换。无可用传输时进入离线本地互动，不无限排队语音或重放旧动作。

取得IP不等于互联网或Brain服务可达；鉴权失败、证书失败与SIM/运营商拒绝不能一律快速重试。网络核心已经实现传输选择/退避/会话失效策略；注册超时、SIM锁定、PIN重试上限、流量预算、AT恢复及驱动重试分类仍由待实现适配器承担。

切换时按“本地停止旧动作/清队列 → 关闭旧WS → 变更默认路由/PPP → 验证TLS与鉴权 → 新hello/session → 全量状态同步”执行。`invalidate_session`不是流式语音迁移；旧网络的TCP/WebSocket不会无缝搬到新IP。控制epoch在设备内单调递增，BLE端也须刷新控制会话，防止在切换时执行滞留请求。

## ESP-IDF适配决策

参考文档版本6.1.1。6.x配网使用`espressif/network_provisioning`，5.x旧`wifi_provisioning`需按官方迁移处理，二者不能重复注册。使用protocomm Security2；统一NimBLE Host承载持久管理GATT与可开关的配网服务。版本/配置精确锁定、Host生命周期及手机配对兼容性待真实构建。[迁移文档](https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/migration-guides/release-6.x/6.0/provisioning.html)

WSS使用Espressif `esp_websocket_client`，验证CA/主机名，使用安全设备凭证，不把凭证写入URL/日志。由NetworkManager拥有重连节奏，避免组件自动重连与应用定时器同时重试；处理分片事件和FIN，先限制完整JSON/音频大小再分配内存。初次个人自签证书也应明确安装/固定信任，不能关闭验证。[官方客户端](https://docs.espressif.com/projects/esp-protocols/esp_websocket_client/docs/latest/index.html)

4G目标接口为`esp_modem` + `esp_netif` PPP。不得把EC20驱动名当作EC200U已验证兼容。实际AT固件必须核验APN、注册、PPP、RTS/CTS、DTR/休眠、SIM错误、有序关机及可选CMUX。Wi-Fi关联/后台扫描与LTE入网并发的电流由电源预算审查。[官方esp_modem](https://components.espressif.com/components/espressif/esp_modem)

## 本地安全权威

ControlGate由BLE与Brain两个可信适配器输入，分别维护序列号并共享同一动作忙闲状态；source来自适配器，不来自网络JSON。默认`LocalLimits.reviewed=false`，拒绝动作和增加输出的设置。测试中的40/50℃、3.4V、±25°等是人工测试夹具，不能复制为真实电池或机械安全参数。

任何请求必须通过认证/所有权、boot/session随机量、epoch、期限、序列和白名单，再检查本地新鲜温度/电量/充电/堵转/硬件锁存。执行中持续复查；安全异常、采样失效、断线/会话变化均终止已受理动作。没有远程解除锁存、修改限值、GPIO/PWM透传或把温度设成“正常”的API。

策略任务不能阻塞本地安全采样。计划由高优先级本地监督循环及硬件保护提供终止路径；具体采样周期、最坏响应时间、看门狗配置和任务栈须实测。网络重试、TLS、音频编码、存储和OTA均不能提高该优先级之上的访问权。

## 与现有Brain的边界

现有 `mochi-brain` 仍为`0.1-draft`，本轮只读其契约，没有改写服务实现或生成Schema。Body管理接口是独立`body-mgmt/0.2-draft`，详细桥接见 [body_brain_bridge.md](body_brain_bridge.md)。不能把新遥测直接发送给目前严格拒绝额外字段的Brain解析器。
