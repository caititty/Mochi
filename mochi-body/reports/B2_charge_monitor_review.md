# B2关机充电检测前端 · CM1 · 2026-11-29

**已交付真实引脚的候选检测子电路；未接通充电许可，B2仍未验收。** 这次实现的是独立硬件观察信号，主电源的会话锁存、完整时序和故障隔离仍待实现。

## 实际新增设计

- 电池保护输出VBAT_PROT为5个IC供电，声明分析范围3.0～4.2V；不依赖ESP32运行。没有把一个宿主机状态机当成独立控制电路。
- 4个TLV6700DDCR：原始USB电压窗口、保护后电压窗口、充电输入电压窗口，以及USB控制电源/CC电流资格组合检测。
- TPS3808G30DBVR：以源静态资格接MR，CT经100k接电池域，形成180/300/420ms最小/典型/最大资格延时。不是精确300ms定时器。
- 32个候选/契约实例中：5个IC、21个阻值候选、5个电容候选、1个逻辑边界符号。JCM1没有实际连接器型号，不代表新增独立载板或已选物理接头。
- DDC与DBV封装的引脚图和表已核对。独立引脚审计文件不由电路生成器重写。

## 检查结果与反例

原生KiCad 10.0.8检查：32个实例、20个命名网络逐引脚一致，ERC为0错误/0警告；没有排除或忽略的规则。默认被忽略的4类检查已显式启用。

54项结构/参数/模型条件检查通过。对17个分压/外部上拉电阻的开短路，在7个输入场景下检查238组条件直流场景，找到**13组异常输入伪正常观察输出**。这是未覆盖故障，不是保护通过数量；也不是完整电路已经发生危险充电的仿真结果。

| 输入场景 | 元件故障 | 伪正常观察输出 |
|---|---|---|
| raw_under | RCM1 SHORT | CM_SOURCE_STATIC_OK |
| raw_under | RCM2 OPEN | CM_SOURCE_STATIC_OK |
| raw_over | RCM3 OPEN | CM_SOURCE_STATIC_OK |
| raw_over | RCM4 SHORT | CM_SOURCE_STATIC_OK |
| default_current | R18 OPEN | CM_SOURCE_STATIC_OK |
| default_current | RCM18 OPEN | CM_SOURCE_STATIC_OK |
| default_current | RCM19 SHORT | CM_SOURCE_STATIC_OK |
| cc_supply_under | RCM16 SHORT | CM_SOURCE_STATIC_OK |
| cc_supply_under | RCM17 OPEN | CM_SOURCE_STATIC_OK |
| protected_under | RCM6 SHORT | CM_PROTECTED_READY |
| protected_under | RCM7 OPEN | CM_PROTECTED_READY |
| charger_under | RCM11 SHORT | CM_CHARGER_READY |
| charger_under | RCM12 OPEN | CM_CHARGER_READY |

完整场景见[resistor_faults.csv](charge_monitor_B2/resistor_faults.csv)。电阻开路以1e18Ω、短路以1e-6Ω做直流极限近似；不等同真实失效阻抗。仅分析分压/外部上拉故障，未声称覆盖输出上拉、芯片失电、卡正常、焊接、替代回流或多重故障。

## 条件阈值与接口负载

| 监测通道 | 上升阈值范围/V | 下降阈值范围/V |
|---|---:|---:|
| CM_RAW_UV | 4.425～4.536 | 4.324～4.491 |
| CM_RAW_OV | 5.530～5.670 | 5.405～5.614 |
| CM_PROTECTED_UV | 4.251～4.357 | 4.154～4.314 |
| CM_PROTECTED_OV | 5.530～5.670 | 5.405～5.614 |
| CM_CHARGER_UV | 4.251～4.357 | 4.154～4.314 |
| CM_CHARGER_OV | 5.530～5.670 | 5.405～5.614 |
| CM_CC_SUPPLY_UV | 3.086～3.162 | 3.016～3.131 |

上表是电阻±0.1%、比较器参考上下界和条件输入偏置扫值的计算，保留迟滞。不是硬件实测或SPICE结果。UV通道上升用于恢复、下降用于失压；OV通道上升用于过压、下降用于恢复。参考与偏置规格的测试条件见配置，不能将某些测试点的电流上界当成所有工作点的额外厂家保证。

CC_OUT1低电平经分压后的条件最高约0.200V；默认/未连接高电平在已声明±20µA漏电压力扫值下，条件最低约1.006V。此处高态计算包含原主板R18=10k的加载；没有再次安装一只R18。
CC低态上拉负载保守上界约0.340mA；MR高态按4个开漏漏电和外部1µA负载假设，最低约2.780V。后续实际控制器负载必须重新核对。

新增分压会将OUT1本身的高电平加载到条件约2.014～2.385V，不能继续假设它是3.3V数字高态。本子电路通过模拟阈值读取，未把它直接接到ESP32数字输入；若增加其他负载或改成I2C模式，必须重新设计。

## 与主电源的真实关系

本子电路与[B2.4主电源](../electronics/kicad_B24/mochi_power_B24.kicad_pro)尚未合并。输入网络名称已对应原始VBUS、保护后VBUS、CHG_IN、VBAT_PROT、VUSB_3V3和CC_OUT1_N，属于后续可以接入的候选前端。当前没有给INPUT_ALLOW_HW、CHARGE_PATH_ALLOW_HW、CHARGE_CE_ALLOW_HW添加驱动；原候选的默认禁止态保留。

检测正常后可再次资格延时，这只是观察信号恢复。它**没有**实现异常锁存到实际拔出，也没有处理1.5A与3A之间变化的会话锁存；因此不允许将CM_SOURCE_QUALIFIED直接接到任一使能。延时轨迹为理想事件模型，没有承诺实际传播、噪声、欠压和上电毛刺的最大截止时间。

## 本轮范围外及下一项关闭条件

1. 把检测前端合入主电源，并实现具有真实驱动的独立会话锁存、三路使能/超时和实际拔出复位。不能直接将观察输出当作许可。
   当前TUSB320由USB域供电，VBUS掉压时CC观察可能一并失效；VBUS低不能单独证明线缆真正拔出。必须为B2.4的拔出恢复契约落实可验证的检测依据，不能把供电掉压/恢复当作已证明的物理拔插。
2. 处置本次13个条件反例及IC输出卡正常/失电等故障，明确采用诊断、冗余、独立保护或评审接受的处置依据。
3. 3.0V以下、PCM断开及低电池恢复充电仍未资格化；独立控制的供电恢复路径须与准确组包资料共同设计。
4. 精确无源MPN/封装、PCB、ESD/TVS/屏蔽、主负载分支、传感故障、I2C隔离及充电IC行为继续开放。
5. 新增元件尚未进入整机CAD或电热模型，不能假设有空间、天线净空和散热裕量。没有扩大外观，也没有安装4G。
6. 电池/充电专业评审、温升、动态异常和实物测试仍在B7保留；不购买硬件、不标记可生产或安全。

## 文件和复现

- [可编辑KiCad工程](../electronics/kicad_charge_monitor_B2/mochi_charge_monitor_B2.kicad_pro) · [网络JSON](../electronics/charge_monitor_B2.json) · [参数](../config/charge_monitor_B2.json)
- [与B2.4充电契约的接口边界](../docs/charge_monitor_interface_B2.md)：输出是VBAT域，不能直接当3.3V GPIO；未提供的等级/拔出/健康/新鲜度字段不得伪装为正常。
- [原理图预览](../output/B2_CHARGE_MONITOR_REVIEW.html) · [检查JSON](charge_monitor_B2/checks.json) · [引脚来源审计](../research/charge_monitor_B2/pin_audit.json)
- [阈值计算](charge_monitor_B2/threshold_bounds.json) · [资格延时轨迹](charge_monitor_B2/qualification_trace.csv) · [BOM](../research/BOM.md)

从Body目录依次运行：

```sh
.venv/bin/python scripts/build_charge_monitor_B2.py
.venv/bin/python scripts/build_kicad_charge_monitor_B2.py
.venv/bin/python scripts/check_charge_monitor_B2.py
.venv/bin/python scripts/write_charge_monitor_report_B2.py
```

全部使用现有已授权工具，未安装新软件。审查结果CHECKS_PASS_DESIGN_OPEN表示所声明的检查通过，不能作为整机保护完成或B2完成。
