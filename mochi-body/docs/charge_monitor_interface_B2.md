# CM1与充电控制契约的接口

2026-11-29。CM1只输出观察信号，未实现主电源三路许可、会话锁存或完整Body固件。原理图见[CM1工程](../electronics/kicad_charge_monitor_B2/mochi_charge_monitor_B2.kicad_pro)，宿主机契约见[charge_sequence_model.hpp](../firmware/body/include/charge_sequence_model.hpp)。

| CM1信号 | 高态含义（限已声明条件） | 不能推断的内容 |
|---|---|---|
| CM_SOURCE_STATIC_OK | 原始VBUS在窗口内、USB控制电源达到阈值、OUT1表示1.5A或3A资格，相关开漏均释放 | 具体是1.5A还是3A、CC真实脱离、故障诊断通过 |
| CM_SOURCE_QUALIFIED | 静态资格及电池域监督满足，经过硬件资格延时 | 充电许可、异常已锁存/复位、稳定轨已建立、传感器安全 |
| CM_PROTECTED_READY | 保护后VBUS在条件窗口内 | 输入开关已收到正确许可、保护器件健康、线路无回灌 |
| CM_CHARGER_READY | CHG_IN在条件窗口内 | 充电电流/电池温度正常、充电IC配置正确、CE可以拉低 |

这些输出通过电阻上拉到VBAT_PROT，高态可能达到4.2V，不能视为3.3V接口直接接ESP32。后续应选择同电源域控制逻辑，或设计电平转换与断电隔离，并验证输入负载、漏电和边沿时间。JCM1只是逻辑边界，不能照其引脚编号采购或压接线束。

CC_OUT1_N本身因新增分压而被加载：计算范围见[本轮报告](../reports/B2_charge_monitor_review.md)。当前读取方式是模拟阈值比较；不能未经复核改成ESP32数字采样或将TUSB320改为I2C模式。

与B2.4 `ChargeSignals`对应时，还需落实以下约束：

- `grant`仍需真实区分1.5A与3A，不能把CM1单比特资格随意填写成某一电流等级。源等级变化时的会话锁存未实现。
- `raw_voltage_ok`和`control_supply_ok`目前只有组合观察，不能把组合低态拆成虚构的独立故障原因。
- `protected_rail_ok`、`charger_rail_ok`有候选观察电路，实际适配、有效性与稳定时间仍待验证。
- `usb_present`和`absent_voltage_confirmed`尚无完成的物理判定链。USB域断电会影响CC观测，VBUS低不能单独证明已经拔出。
- `pack_present`、`thermal_ok`、两个保护故障输入、数据新鲜度及控制电源复位状态仍需真实电路/适配来源，不能以CM1正常替代。
- 模型的审核开关保持默认false，不因本轮ERC或直流检查通过而打开。手机、Brain、BLE及网络指令不得将这些缺失字段覆盖成正常。

下一项是将观察前端、真实源等级/脱离检测和独立会话控制接入同一可评审电源方案；完成之前维持现有默认禁止充电状态。所有传播、故障及低电池恢复行为仍需设计和验证。

后续已新增[CS1本地确认锁存候选](../reports/B2_charge_session_review.md)。它要求新的本地OFF→ON边沿，不把电压低解释为物理拔线；与B2.4自动确认脱离后恢复的宿主机契约有显式差别。CS_HEALTH_OK的阶段健康、源等级变化、超时及三路使能仍待实现，不能用常高或网络字段替代。
