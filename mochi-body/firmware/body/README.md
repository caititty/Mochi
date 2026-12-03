# Mochi Body 无线策略核心

可运行部分：C++17 NetworkManager/ControlGate宿主机模型、BLE分片参考、协议Schema，以及新增的宿主机文字WSS/取消参考。ESP-IDF应用、真实硬件驱动、SRP/LESC、PPP及目标WSS适配仍未实现。

```sh
python3 scripts/test_body_host.py
python3 -m unittest discover -s firmware/body/tests -p 'test_ble_*.py' -v
python3 scripts/create_body_protocol.py
.venv/bin/python scripts/test_body_contract.py
```

以上命令均从`mochi-body/`运行。第三条仅生成草案契约；第四条使用Body自己的`jsonschema`测试依赖，安装需要先得到用户同意，版本见`requirements-body-test.lock.txt`。Body不使用Brain的运行环境。C++测试使用现有clang++，临时二进制仅写`tmp/body`。代码可以作为ESP-IDF组件的纯策略头文件纳入，但`CMakeLists.txt`不构成完整、已编译的固件工程。

实际硬件适配器必须实现 `platform_ports.hpp` 中纯虚接口，无法靠默认成功的Mock完成产品验收。安全上下文是已认证驱动产物，不能从客户端布尔值构造；生产随机nonce、凭证、LESC/SRP、认证与严格JSON解码均需要真实目标实现和测试。

本轮没有安装ESP-IDF或Wokwi CLI。若之后需要安装工具链，继续遵守先征得用户同意的要求。未购买硬件。

## 宿主机原生WSS与取消参考

`host/native.py`及`host/wss_client.py`使用Body环境已有aiohttp，版本为`body-host/0.1.0`。仅模拟执行：actions=[]、音频关闭、真实测量保持null；中性表情/文字只有软件内存状态。它不替代C++ ControlGate或ESP32目标驱动。

```sh
.venv/bin/python scripts/test_body_native.py
# 仅本机临时TLS/WS对照服务，需允许127.0.0.1临时端口：
.venv/bin/python scripts/test_body_native.py --network
.venv/bin/python -m firmware.body.host.wss_client --help
```

26项宿主机策略/队列和13项TLS/WS对照测试独立记录在[报告](../../reports/native_host/with_tls.json)，未连接实际Brain。当前Brain真实部署参数、设备密钥和CA尚未交付；不得连接模拟器入口、跳过证书或伪装simulated=false。详见[Body回传说明](../../docs/BODY_TO_BRAIN_REPLY_073.md)。

## B2.2电源行为参考模型

B2.2电源原理图现已弃用，原因与当前运行侧候选见[B2.3勘误报告](../../reports/B23_power_design_review.md)。下述宿主机参考模型是独立的策略语义，不验证真实引脚或实体保护。B2.3另有读取候选门电路网络的[条件门级检查](../../scripts/check_power_logic_B23.py)；开关公共线断开可保留运行的缺口仍未关闭。

新增`power_supervisor_model.hpp`与独立宿主机检查：

```sh
.venv/bin/python scripts/test_power_model.py
```

[本轮报告](../../reports/B22_power_design_review.md)记录1051项断言及256组故障组合。它是电源许可的参考模型，默认未审查时全部关闭；没有GPIO、模拟比较器、实际断电硬件或ESP-IDF适配。模型输出不能代替ControlGate的动作授权，也不作为硬件安全验证结果。

## B2.3b 连续性条件模型

运行侧外部线缆监督候选见[当前报告](../../reports/B23b_continuity_review.md)，[模型脚本](../../scripts/check_continuity_B23b.py)读取当前电阻/引脚网络并做约化DC与RC/资格恢复事件计算。它没有部署到ESP32，不替代ControlGate，也没有提供远程传感器/阈值/硬件恢复权限。整块远端板失电与单个TMP390失电是不同故障；后者及输出卡正常等仍需动态证明测试，当前未实现。

## B2.4 充电契约

[充电时序模型](include/charge_sequence_model.hpp)和[宿主机测试](tests/charge_sequence_checks.cpp)分离源资格、两级输入稳定和CE许可，使能后异常锁存到真实拔出。所有review标志默认false，无GPIO或远程清故障接口。关机时ESP32不能运行本模型，独立控制电源、检测与硬件锁存仍待实现，见[报告](../../reports/B24_charge_review.md)。
