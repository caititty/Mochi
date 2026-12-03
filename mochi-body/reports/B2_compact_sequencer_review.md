# B2紧凑时序收敛与双路径控制评估 · CSQ1 · 2026-11-30

**CSQ1是独立的LTC2937紧凑收敛分支，当前主电源仍为IP1。R39、RIP1、RRC4与RRC5全部保持DNP，缺省装配禁止运行、禁止供电、禁止充电及禁止低电池恢复充电。B2仍未验收。**

## 架构收敛结果（CB1 80IC → CSQ1 50IC）

用1颗`LTC2937IUHE#PBF`（5×6mm QFN-28，归档官方资料`BR02` Rev. B）加16颗外部安全/本地确认/恢复隔离逻辑替代原`CM1+CS1+IP1`的47颗分立充控IC，叠加保留的B2.4基础32IC及`TPS2116`（1IC）后，全图从CB1的80IC/40页收敛至**50IC/28页/229实例**，总IC减少30颗（-37.5%），充控子系统从47IC降至17IC（-63.8%）。

| 指标 | CB1（分立80IC分支） | CSQ1（LTC2937收敛分支） | 变化 |
|---|---:|---:|---:|
| 总IC数 | 80 | 50 | -30（-37.5%） |
| AON控制域IC数 | 72 | 42 | -30 |
| LVC非电源轨信号输入端点 | 152 | 86 | -66 |
| MUX+迁移控制域标称电容 | 17.20 µF | 14.20 µF | -3.00 µF |
| USB选中稳态压力范围（同口径） | 23.32–99.37 mA | 19.91–62.95 mA | 峰值下降 36.42 mA |
| 启动压力峰值（135组） | 253.5 mA | 193.3 mA | -60.2 mA |
| 超过原TLV704 150mA额定值组数 | 36 / 135 | 21 / 135 | -15（**仍未清零**） |

## 关键工程闭合与显式保留边界

1. **LTC2937供电与I2C地址隔离**：按手册第4页及图7低压模式，将`VPWR`（2脚）与`VDD`（3脚）并联接`AON_CTRL_CANDIDATE`（2.9–5.5V范围，V6直接监督2.90–4.40V）。因LTC2937全局地址`0x36`与电量计`MAX17048`（`0x36`）冲突，且不允许ESP32向时序器发送`CLEAR`/配置命令，本设计将`SCL`/`SDA`设为独立工装烧录网络（`ASEL=H/H/L → 0x4F`），`WP`（22脚）与`MARGB`（1脚）硬件上拉锁定，且寄存器`ON_OFF_CONTROL=0x0024`关闭`i2c_on_off_mask`（软件无法启动充电）。
2. **外部防自启本地确认护圈**：手册第37页说明若`ON`引脚在上电时为高，LTC2937可自动启动时序。因此保留外部`TPS3808G30`上电复位 + `OFF_SEEN` SR锁存 + `SN74LVC1G74`上升沿触发器驱动`UL1`的`ON`脚，确保上电或掉压恢复时若本地开关一直处于ON，绝不自动启动充电；任意故障拉低`FAULTB`即清零锁存，必须人为完成`OFF→ON`并满足放电阈值（`discharge_start=1`）后才可重启。
3. **运行欠压与恢复资格分离（闭合RC1阻断#2的结构耦合）**：保留5处真实电池端点在`VBAT_PROT`，`RUN_ALLOW_HW`继续严格依赖真实电池`UV_RUN_OK_N`；充电健康链改接`CHG_BATT_QUAL_OK = UV_RUN_OK_N OR RECOVERY_BUILD_AUTH(RRC5 DNP)`。缺省装配`RRC5=DNP`，死电池仍被物理阻断；仅在明确标注的测试夹具中才验证`VBAT=0V`时由USB优先MUX供电的恢复请求路径，且`pack_recovery_evidence_complete`仍为`false`。
4. **独立第二切断路径**：外部物理健康汇总`EXT_HEALTH_OK`（电池资格、包/机芯温控、开关环路、OVP/ILIM故障、独立`TLV6700` CC源资格）一方面经开漏反相器`UCSQ6`拉低`UL1`的`FAULTB`（立即触发0重试关断），另一方面与`RIP1`（DNP）独立相与在`EN3/EN4/EN5`输出后端，即使`UL1`的`FAULTB`或`ENn`卡高仍可立即切断三路使能。
5. **辅助源结论（诚实未批准）**：尽管收敛后AON IC从72降至42、启动超150mA组数从36降至21，**135组启动压力中仍有21组超过原TLV704的150mA额定值（最高193.3mA，主要来自0.5ms陡升假设下对14.2µF+2.2µF电容充电）**。因此仍**暂不批准**由单颗TLV704带起整个迁移控制域，后续需在独立限流软启动辅助源或进一步压缩B2.4运行侧分立逻辑后再重核。

## LTC2937寄存器映像与通道边界

5V三路分压采用`40.2kΩ / 10.0kΩ`（±1%，戴维南等效电阻`8008.0Ω < 100kΩ`）；在24V原始VBUS故障下引脚电压约`4.781V < 6.0V`绝对最大值（超过30.1V仍需上游`VBUS_TVS`钳位，未闭合）。完整最坏容差表见[threshold_corners.csv](compact_sequencer_B2/threshold_corners.csv)。

| 寄存器 | 十六进制值 |
|---|---|
| `0x00_WRITE_PROTECTION` | `0x3AA9` |
| `0x02_ON_OFF_CONTROL` | `0x0024` |
| `0x03_V_RANGE` | `0x00A2` |
| `0x22_RSTB_CONFIG` | `0xBFFF` |
| `0x23_FAULT_RESPONSE` | `0x0208` |

| 通道 | 监测轨 | 量程 | 阈值字 | 上电位置 | 输出引脚 | TON定时器 |
|---|---|---|---|---|---|---|
| Ch1 | `VBUS_RAW` | `POS_ADJ` | `0xE5B2` | 0 (async=1) | `NC` | `0xA000` |
| Ch2 | `VUSB_3V3` | `HIGH` | `0x8769` | 0 (async=1) | `NC` | `0xA000` |
| Ch3 | `VBUS_PROTECTED` | `POS_ADJ` | `0xE5B2` | 1 (async=0) | `SEQ_EN_INPUT` | `0xEEA6` |
| Ch4 | `CHG_IN` | `POS_ADJ` | `0xE5B2` | 2 (async=0) | `SEQ_EN_PATH` | `0xEEA6` |
| Ch5 | `SEQ_EN_CE` | `HIGH` | `0xB455` | 3 (async=0) | `SEQ_EN_CE` | `0xAEA6` |
| Ch6 | `AON_CTRL_CANDIDATE` | `HIGH` | `0xAF64` | 0 (async=1) | `NC` | `0xA000` |

## 原生KiCad检查与理想行为验证

KiCad 10.0.8逐引脚检查：229实例、50IC、146命名网络、28页，网表/实例/显式NC全匹配，无规则豁免。ERC为**1错误/4警告**——唯一错误为`RRC4`保持DNP导致的控制域未驱动，4条警告继承自原主负载/机壳未闭合接口。原生网表确认4个DNP连接：`R39`、`RIP1`、`RRC4`、`RRC5`。

全部71项声明检查通过（含29脚独立pin_audit、18组LTC2937时序角扫描、128行输出使能切集与25项场景/反例验证）。模型不是SPICE、不包含亚毫秒竞争或温升实测。

| 场景 / 反例 | 声明性质 |
|---|---|
| as-built DNP (RRC4/RIP1/RRC5) prevents every enable | 满足模型性质 |
| RIP1 DNP alone prevents every charge enable | 满足模型性质 |
| test-only release fixture reaches charge in strict INPUT->PATH->CE order | 满足模型性质 |
| VBUS_RAW overvoltage stops and latches on recovery | 满足模型性质 |
| VBUS_RAW undervoltage stops and latches on recovery | 满足模型性质 |
| VUSB_3V3 drop stops and latches on recovery | 满足模型性质 |
| default Rp (CC_OUT1_N high) stops and latches on recovery | 满足模型性质 |
| UV_RUN_OK_N loss (RRC5 DNP) stops and latches on recovery | 满足模型性质 |
| PACK_TEMP_OK_N fault stops and latches on recovery | 满足模型性质 |
| CORE_TEMP_OK_N fault stops and latches on recovery | 满足模型性质 |
| SW_LOOP_OK_N fault stops and latches on recovery | 满足模型性质 |
| INPUT_OVP_FLT_N fault stops and latches on recovery | 满足模型性质 |
| INPUT_ILIM_FLT_N fault stops and latches on recovery | 满足模型性质 |
| protected rail loss stops and latches on recovery | 满足模型性质 |
| charger rail loss stops and latches on recovery | 满足模型性质 |
| stalled protected rail times out and remains latched | 满足模型性质 |
| stalled charger rail times out and remains latched | 满足模型性质 |
| UL1 FAULTB stuck-high still stopped by external hard-permit cutoff | 满足模型性质 |
| UL1 ENn stuck-high still stopped by external hard-permit cutoff | 满足模型性质 |
| I2C start and EEPROM write rejected under WP=HIGH & i2c_on_off_mask=0 | 满足模型性质 |
| boot or brownout return with switch held ON never auto-rearms LTC2937 | 满足模型性质 |
| intentional quiet OFF->ON recovery starts fresh session | 满足模型性质 |
| dead battery (VBAT=0V) stays blocked as-built while RRC5 is DNP | 满足模型性质 |
| test-only RRC5 recovery fixture reaches charge at VBAT=0V while RUN stays FALSE | 满足模型性质 |
| retained counterexample: failed-normal upstream sensor remains unmitigated in logic | 满足模型性质 |

## 尚未闭合项

- CSQ1 is an isolated convergence candidate; IP1 remains the current B2 main power pointer and all four links (R39, RIP1, RRC4, RRC5) remain DNP.
- RRC4 DNP leaves AON_CTRL_CANDIDATE undriven in native KiCad ERC (1 retained error, 4 inherited warnings); no fake power flag is added.
- VBUS_RAW overvoltage clamping (VBUS_TVS) must protect UL1 V1 divider against >24V USB faults (UL1 Vn abs max is 6.0V; 40.2k/10k divider reaches 4.78V at 24V raw, exceeding 6V only above 30.1V, but surge/TVS coordination remains open).
- LTC2937 EEPROM programming requires an isolated bench programmer (e.g. DC1613/I2C fixture) with WP temporarily pulled low before shipping/assembly; personal small-batch programming workflow and unit pricing remain unconfirmed.
- LP954896 pack recovery evidence remains missing (pack_recovery_evidence_complete=false); RRC5 stays DNP so low-battery recovery charging is physically blocked as-built.
- Auxiliary supply (TLV704 vs dedicated control supply), cross-domain backfeed, remote TMP390 failed-normal faults, common upstream sensor faults, asynchronous sub-millisecond timing, PCB area/layout, and plush thermal testing remain open.

## 交付与复现

- [原理图预览](../output/B2_COMPACT_SEQUENCER_REVIEW.html) · [可编辑KiCad](../electronics/kicad_compact_sequencer_B2/mochi_compact_sequencer_B2.kicad_pro)
- [网络JSON](../electronics/compact_sequencer_B2.json) · [参数](../config/compact_sequencer_B2.json) · [独立引脚审计](../research/compact_sequencer_B2/pin_audit.json)
- [检查JSON](compact_sequencer_B2/checks.json) · [阈值容差CSV](compact_sequencer_B2/threshold_corners.csv) · [时序扫描CSV](compact_sequencer_B2/timing_corners.csv) · [使能切集CSV](compact_sequencer_B2/enable_cutset.csv)
- [电流压力CSV](compact_sequencer_B2/current_pressure.csv) · [启动压力CSV](compact_sequencer_B2/startup_pressure.csv) · [LDO热压力CSV](compact_sequencer_B2/LDO_thermal_pressure.csv)
- [当前主电源IP1](B2_power_integration_review.md) · [CB1控制域对比基线](B2_control_domain_review.md)

```sh
.venv/bin/python scripts/prepare_compact_sources_B2.py
.venv/bin/python scripts/build_compact_sequencer_B2.py
.venv/bin/python scripts/build_kicad_compact_sequencer_B2.py
.venv/bin/python scripts/check_compact_sequencer_B2.py
.venv/bin/python scripts/write_compact_sequencer_report_B2.py
```

本轮未安装软件、未采购/连接硬件、未修改Brain；原始外观与尺寸约束保持。B2原始四项验收仍为1项满足、3项开放；专业评审与实物测试保留在B7。
