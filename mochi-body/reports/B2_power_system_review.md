# B2系统级辅助供电、I2C隔离与主机分支评估 · PS1 · 2026-11-30

**PS1是在CSQ1紧凑时序分支上进一步闭合辅助供电浪涌、I2C关机隔离及5V主机保护分支的独立候选工程。当前主电源仍为IP1；R39、RIP1、RRC4与RRC5保持DNP，B2仍未验收。**

## 跨阶段收敛对比（CB1 → CSQ1 → PS1）

| 指标 | CB1（分立80IC） | CSQ1（LTC2937收敛） | PS1（拆分辅助+I2C+主机分支） |
|---|---:|---:|---:|
| 总IC数 | 80 | 50 | **56**（较CB1少24IC / -30.0%） |
| CC专用LDO（U5）启动超150mA组数 | 36 / 135（共用） | 21 / 135（共用） | **0 / 135**（峰值仅 **13.13 mA**） |
| 控制域LDO（UAUX1+TPS2553）超150mA组数 | — | — | **0 / 135**（硬件硬钳位 ≤ **150.0 mA**） |
| 控制域最坏110mA软充时间 | 未限流 | 未限流 | **1.203 ms**（远低于5ms `tIOS`消隐） |
| 原生KiCad 10.0.8 ERC | 1错 / 4警告 | 1错 / 4警告 | **1错 / 2警告**（`MAIN_5V`两警告合法消除） |

## 三项工程设计闭合

### 1. 拆分独立24V耐压辅助供电 + 硬件浪涌限流（消除0.5ms启动超额）
- **支路A（CC与默认CE专用，`U5` `TLV70433DBVR` → `VUSB_3V3`）**：仅带`U6`（TUSB320）、`U32`/`R22`（BQ默认CE禁止）及高阻检测端，0.5ms×1.2电容角峰值仅 **13.13 mA**（较150mA留有136mA裕量），彻底隔离控制域上电瞬态对USB-C CC协商的干扰。
- **支路B（控制域专用，`UAUX1` `TLV70433DBVR` → `UAUX2` `TPS2553DBVR` `RILIM=210kΩ` → `VAUX_USB_3V3` → `URC1` `TPS2116` VIN1）**：采用TI官方手册`SLVS841G`直接标定的`210kΩ`挡位（全温−40..+105℃保证 **110 mA min / 130 mA typ / 150 mA max**，且具反向电流阻断`IREV≤1µA`）。
- **稳态与软充裕量**：AON最坏稳态压力为 **59.46 mA**，低于110mA最小限流值达 **50.5 mA**；即使在14.2µF+1µF电容×1.2倍最坏容值下以110mA最小限流恒流软充，升至3.3V仅需 **1.203 ms**（远小于`TPS2553` 5ms最小`tIOS`消隐时间，不误触发过流标志）。
- **诚实保留边界**：`TLV704`的1.1V最大压差仅在100mA/25℃标定；当`VBUS_RAW`跌至4.48V下限时（可用压差1.18V），35℃下110–150mA软充瞬态压差与毛绒环境温升仍保留在[aux_dropout_and_thermal.csv](power_system_B2/aux_dropout_and_thermal.csv)与B4/B7待测项，不伪装成已验证。

### 2. TCA9406 双向I2C关机隔离（`UISO1`，归档资料 `B236`）
- 接线满足全部手册约束：`VCCA`（3脚）与`OE`（6脚）接`HOST_3V3`（并配100kΩ下拉`RISO1`确保主机断电归零），`VCCB`（7脚）接`HOST_5V_MCU`（5.0V），B侧`SDA_B`/`SCL_B`接`BQ25895`（`CHG_SDA_ISOLATED`/`CHG_SCL_ISOLATED`，手册绝对最大值7.0V），A侧接主机3.3V总线（`MAX17048`与两颗`TMP117`留在3.3V主机侧）。
- **全工况`VCCA ≤ VCCB`与零回灌**：运行时`3.3V ≤ 5.0V`（1.7V裕量）；V1关机充电时`VCCA=VCCB=OE=0V`，两侧均高阻（`Ioff ≤ 2µA`），且`TCA9406`内置10kΩ上拉、无上电顺序要求。
- **时序器总线物理隔离**：检查确认`UL1`（LTC2937）工装烧录线`SEQ_SDA_PROG`/`SEQ_SCL_PROG`与主机/充电器I2C网络完全无交集，规避LTC2937全局地址`0x36`与`MAX17048`（`0x36`）冲突及软件改写风险。

### 3. 三路独立限流5V主机分支（`UHOST1..3`，`TPS2553DBVR`）
从`J3`（Pololu `U3V70F5 #2891`）输出`MAIN_5V`分出三路独立限流保护分支（均由`BOOST_ALLOW_HW`使能），**合法消除原`MAIN_5V`单点标签ERC警告**（原生ERC由1错4警告降至 **1错2警告**，仅余`RRC4`隔离错误及`CHASSIS_TBD`屏蔽警告）：

| 开关 | 输出轨 | 限流电阻 | 保证限流（min/typ/max） | 负载范围 |
|---|---|---|---|---|
| `UHOST1` | `HOST_5V_MCU` | `20.0 kΩ` | 1.200 / 1.295 / 1.375 A | Waveshare ESP32-S3-N16R8 + 2.4in ST7789 + INMP441 + TTP223 + 3.3V telemetry (MAX17048/TMP117) |
| `UHOST2` | `HOST_5V_AUDIO` | `49.9 kΩ` | 0.475 / 0.520 / 0.565 A | Adafruit MAX98357A #3006 + Same Sky CMS-28588N-L152 (8ohm 2W) |
| `UHOST3` | `HOST_5V_SERVO` | `49.9 kΩ` | 0.475 / 0.520 / 0.565 A | TowerPro SG90 tail servo (stall capped <=0.565A to prevent MCU brownout; exact SG90 stall current unverified) |

- 常规负载合计`0.85 A`@5V，在3.0–4.2V/80–95%全组合下电池侧电流均满足LP954896 3.0A持续放电限值；但**三路同时触顶限流之和达`2.505 A`@5V**，在3.0V/85%下折算电池电流超过3.0A，仍须由上游电池侧`U4`（`TPS259470` `MAIN_ILM`）与实测SG90堵转/功放峰值协同约束（见[host_branch_budget.csv](power_system_B2/host_branch_budget.csv)）。

## 原生检查与回归验证

KiCad 10.0.8逐引脚网表、实例与显式NC全部匹配（253实例、56IC、162命名网络、32页），无ERC规则豁免。全部51项检查通过（含6颗新IC独立引脚审计、原生4个DNP核验、CSQ1全部25项行为/反例无回归验证）。

## 尚未闭合项

- PS1 is an isolated power-system convergence bench; IP1 remains the current B2 main power pointer and all four links (R39, RIP1, RRC4, RRC5) remain DNP.
- UAUX1 (TLV70433DBVR) dropout max 1.1V is only tabulated at 100mA and 25C; at 4.48V raw USB minimum (1.18V headroom), 35C/110-150mA soft-charge dropout and plush thermal dissipation remain open B4/B7 items.
- VBUS_TVS (surge clamping above 24-30V), SHIELD_TERMINATION (CHASSIS_TBD retains 2 KiCad ERC warnings), and CC_COORDINATION port-level ESD remain open.
- Remote TMP390 failed-normal sensor faults and common upstream power/sensor faults remain unmitigated in logic.
- LP954896 pack revision/NTC/PCM recovery evidence remains open (pack_recovery_evidence_complete=false; RRC5 DNP).
- Simultaneous worst-case 3-branch 5V limit sum (2.505A) would exceed LP954896 3.0A continuous battery current at 3.0V/85% boost efficiency if all three branches hit ILIM simultaneously; U4 MAIN_ILM battery-side eFuse and actual SG90/audio peak measurement remain required.
- LTC2937 offline EEPROM bench programming workflow, exact passive/connector MPNs, PCB layout fit in 90mm core depth, and B7 physical safety/thermal testing remain open.

## 交付与复现

- [原理图预览](../output/B2_POWER_SYSTEM_REVIEW.html) · [可编辑KiCad](../electronics/kicad_power_system_B2/mochi_power_system_B2.kicad_pro)
- [网络JSON](../electronics/power_system_B2.json) · [参数](../config/power_system_B2.json) · [独立引脚审计](../research/power_system_B2/pin_audit.json)
- [检查JSON](power_system_B2/checks.json) · [CC支路启动CSV](power_system_B2/aux_cc_startup.csv) · [控制支路钳位CSV](power_system_B2/aux_ctrl_startup.csv) · [压差热敏感CSV](power_system_B2/aux_dropout_and_thermal.csv)
- [I2C隔离审计CSV](power_system_B2/i2c_isolation_audit.csv) · [主机分支电池折算CSV](power_system_B2/host_branch_budget.csv)
- [CSQ1紧凑时序基线](B2_compact_sequencer_review.md) · [当前主电源IP1](B2_power_integration_review.md)

```sh
.venv/bin/python scripts/prepare_power_system_sources_B2.py
.venv/bin/python scripts/build_power_system_B2.py
.venv/bin/python scripts/build_kicad_power_system_B2.py
.venv/bin/python scripts/check_power_system_B2.py
.venv/bin/python scripts/write_power_system_report_B2.py
```

本轮未安装软件、未采购/连接硬件、未修改Brain；原始外观与尺寸约束保持。B2原始四项验收仍为1项满足、3项开放；专业评审与实物测试保留在B7。
