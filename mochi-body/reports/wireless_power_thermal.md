# 无线版电流、续航与热敏感性分析

**所有结果均是给定假设下的计算，不是实测温升或CFD结果，不用于安全放行。** 参数完整存于 `config/wireless_analysis.json`。不确定性包括实际模块型号、网络覆盖、平均负载、电池内阻、材料、接触热阻、通风阻力。

## 电流预算

LTE-only 2A / GSM-capable 3A来自EC200U硬件手册5.2的电源能力要求；不是平均功耗，也不把BB与RF引脚表中的数值简单相加。主机5V支路0.5/1.0/1.6A是明确的并发负载压力情景，不是SG90厂家电流。换算计入两支路转换效率。

| 场景 | 电池电压 | 主机5V支路 | 换算电池侧预算 |
|---|---:|---:|---:|
| LTE_only | 3.0 V | 1.6 A（假设） | 6.12 A |
| GSM_supported | 3.0 V | 1.6 A（假设） | 7.61 A |
| LTE_only | 3.7 V | 1.6 A（假设） | 4.96 A |
| GSM_supported | 3.7 V | 1.6 A（假设） | 6.17 A |

低电压并发预算可能超过当前候选PCM资料的3–5A过流范围。该范围不是额定持续放电保证，不能据此选保险丝。必须取得真实组包、转换器、接头及线束额定值。采用独立可关闭3.8V升降压支路；裸模块不接5V，也不能依赖单节电池在整个SOC范围直接满足3.3V下限。

瞬态还须验证 `ΔV≈I·R路径 + I·ESR + L·di/dt + ∫(I负载−I调节器)dt/C`；不可只加一个未经测试的电容值就声明抗峰值电流通过。

## 条件续航范围

标称18.5Wh乘以0.65/0.8/0.9可用比例，再除以假设电池侧平均功率。下表为所有给定情景的范围，**不是实际续航承诺或统计置信区间**。

| 版本 | 模式 | 条件小时范围 |
|---|---|---:|
| wifi_ble | idle | 8.02–27.75 |
| wifi_ble | voice | 2.19–8.33 |
| lte_eval | idle | 5.66–25.51 |
| lte_eval | voice | 1.30–6.08 |

## 集总热网络

求解 `G·(T−Tamb)=Q`。节点为电池、充电板、主控/屏幕/功放/升压组合、LTE（扩展版）和外壳。外壳到环境热阻采用 `t/(k·A)+1/(h·A)`。节点耦合、等效导热率、有效面积、自然对流系数和通风增益全部是假设。LTE电输入全部视为局部热是保守情景，未测量RF辐射能量分配。

计算 108 组：两版本×三环境温度×三模式×封闭/通风×三组不确定参数。最大数值能量平衡残差 4.00e-15W仅证明线性方程求解，不证明物理模型正确。

下表仅显示35℃环境下的电池/充电板/LTE节点。`*`表示任一节点超过60℃，自然对流/辐射/保护行为已可能明显非线性，应看作风险指示，不当作可信实际最高温度。

| 版本 | 工况 | 结构 | 参数情景 | 电池℃ | 充电板℃ | LTE℃ |
|---|---|---|---|---:|---:|---:|
| wifi_ble | idle | sealed | optimistic | 37.4 | 37.1 | — |
| wifi_ble | idle | sealed | middle_assumption | 46.3 | 45.5 | — |
| wifi_ble | idle | sealed | hot_assumption * | 83.5 | 81.4 | — |
| wifi_ble | idle | vented | optimistic | 36.7 | 36.2 | — |
| wifi_ble | idle | vented | middle_assumption | 41.5 | 40.3 | — |
| wifi_ble | idle | vented | hot_assumption * | 56.8 | 52.9 | — |
| wifi_ble | voice | sealed | optimistic | 43.4 | 41.6 | — |
| wifi_ble | voice | sealed | middle_assumption * | 70.6 | 66.2 | — |
| wifi_ble | voice | sealed | hot_assumption * | 198.0 | 185.8 | — |
| wifi_ble | voice | vented | optimistic | 40.8 | 38.8 | — |
| wifi_ble | voice | vented | middle_assumption * | 56.0 | 50.4 | — |
| wifi_ble | voice | vented | hot_assumption * | 110.0 | 92.3 | — |
| wifi_ble | off_charge | sealed | optimistic | 36.6 | 37.8 | — |
| wifi_ble | off_charge | sealed | middle_assumption | 44.1 | 48.3 | — |
| wifi_ble | off_charge | sealed | hot_assumption * | 90.5 | 105.2 | — |
| wifi_ble | off_charge | vented | optimistic | 36.2 | 37.1 | — |
| wifi_ble | off_charge | vented | middle_assumption | 41.0 | 43.9 | — |
| wifi_ble | off_charge | vented | hot_assumption * | 62.9 | 72.4 | — |
| lte_eval | idle | sealed | optimistic | 37.6 | 37.3 | 37.9 |
| lte_eval | idle | sealed | middle_assumption | 48.6 | 48.1 | 50.2 |
| lte_eval | idle | sealed | hot_assumption * | 100.8 | 99.6 | 106.6 |
| lte_eval | idle | vented | optimistic | 36.7 | 36.3 | 36.6 |
| lte_eval | idle | vented | middle_assumption | 42.0 | 40.8 | 42.4 |
| lte_eval | idle | vented | hot_assumption * | 59.4 | 55.7 | 60.8 |
| lte_eval | voice | sealed | optimistic | 46.3 | 45.2 | 50.5 |
| lte_eval | voice | sealed | middle_assumption * | 88.3 | 85.6 | 100.9 |
| lte_eval | voice | sealed | hot_assumption * | 302.8 | 295.2 | 337.2 |
| lte_eval | voice | vented | optimistic | 42.2 | 40.5 | 44.7 |
| lte_eval | voice | vented | middle_assumption * | 62.5 | 57.3 | 69.2 |
| lte_eval | voice | vented | hot_assumption * | 134.8 | 117.5 | 149.7 |
| lte_eval | off_charge | sealed | optimistic | 36.6 | 37.6 | 36.1 |
| lte_eval | off_charge | sealed | middle_assumption | 44.0 | 47.6 | 42.4 |
| lte_eval | off_charge | sealed | hot_assumption * | 90.2 | 102.9 | 84.9 |
| lte_eval | off_charge | vented | optimistic | 36.1 | 36.9 | 35.6 |
| lte_eval | off_charge | vented | middle_assumption | 40.4 | 43.0 | 38.3 |
| lte_eval | off_charge | vented | hot_assumption * | 58.9 | 67.4 | 51.2 |

关机充电情景将主机和LTE热源设为0；软件不能为了App在线而擅自让其常开。扩展版无源结构仍改变导热路径，因此零LTE耗散不代表热模型与标准版完全相同。

12/16mm填充对应假想改版敏感性，当前CAD已有局部越界。自然通风的数值收益只在所假定的额外导热支路存在时成立；真实毛绒堵塞可能使其退化至封闭情景。

结论：现有证据不足以确认4G版在原外观内的温升和续航可接受。先取得模块各制式/弱信号真实电流和电池/材料数据，再校准热网络或进行CFD，并保留专业评审及实物受控测试。
