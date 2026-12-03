# B3机芯深度压缩与重构候选布局 · B3-CD1 · 2026-11-30

**在保持原始外观尺寸（150 × 136 × 150 mm）完全不变、前面板基准（Y = -64.00 mm）不动的前提下，B3-CD1 通过联合重构内部布局与引入 B2 已核对器件尺寸，将机芯深度由 P0.1 的 107.50 mm 压缩至 90.00 mm（-17.50 mm），并同时实现 8 mm 与 12 mm 填充情景零突出、零三维布尔交叠与零天线净空侵入。**

本方案为 **BODY-004 候选布局与三维验证**，不代表 B3 全部验收闭合：紧固/承力细节、真实线束弯曲半径、B2 电池与 PS1 实际布板外框及 B4 散热重算仍需后续收拢（BODY-005 / B4 / B6）。

## 关键几何对比（P0.1 概念 vs B3-CD1 压缩候选）

| 指标 | P0.1 概念基线 | B3-CD1 压缩候选 | 目标 / 约束 |
|---|---:|---:|---|
| 外观毛绒基准（X × Y × Z） | 150 × 136 × 150 mm | **150 × 136 × 150 mm** | 严禁扩大外观 |
| 机芯深度（Y 跨度） | 107.50 mm（超 17.5 mm） | **90.00 mm**（Y = -64.0 .. +26.0） | **≤ 90.0 mm（达标）** |
| 机芯宽度（X 跨度） | 112.00 mm | **106.00 mm** | ≤ 112.0 mm（达标） |
| 机芯高度（Z 跨度） | 91.30 mm | **84.95 mm** | ≤ 110.0 mm（达标） |
| 静态三维布尔交叠 | 0 | **0** | 0（严禁正体积交叠） |
| ESP32-S3 15 mm 天线净空侵入 | 0 | **0** | 0 |
| 线束 / 通风 / USB 插头通道阻挡 | 0 | **0** | 0 |
| 尾巴舵机 ±25° 摆动干涉（51 角度） | 0 | **0** | 0 |
| 电池托盘组件向下抽拔阻挡 | 0 | **0** | 0（先拆底盖、拔外部线） |
| 8 mm 填充情景突出件数 | 0 | **0**（0 mm³） | 满足 |
| 12 mm 填充情景突出件数 | 未通过 | **0**（0 mm³） | **已通过** |
| 16 mm 填充情景突出件数 | 未通过 | **8 件**（合计 519.4 mm³） | 物理弦宽受限，诚实保留 |

## 本轮联合重构要点（引入 B2 已核对器件尺寸）

1. **以 LP954896 真实公差+膨胀包络替代旧 DNK806090**：按已归档图纸 `FD_2532_70`（96±1 × 48±0.5 × 9.5±0.3 mm）叠加工艺与膨胀留量建为 `97.0 × 48.5 × 12.0 mm`（Y 向较旧 60 mm 缩短 11.5 mm），前移至 `Y = -2.5 mm`；独立电池仓托盘、上盖与底盖外缘均收拢至 `Y ≤ +24.5 mm`，底部倒圆角适配 12 mm 椭球曲率。
2. **舵机前移 16.5 mm + 主控中置前移**：将 SG90 舵机中心由 `Y = +24.0 mm` 前移至 `Y = +7.5 mm`（轴端后沿 `Y = +25.5 mm ≤ +26.0 mm`），保留后向延展轴联接至尾巴；Waveshare ESP32-S3-DEV-KIT 前移至 `Y = -12.5 mm, Z = 103.3 mm`（穿入主架开槽并落于屏幕后方与舵机座之间空腔），天线向上面向顶部且 15 mm 净空区零侵入。
3. **声学功放右移就近配喇叭 + 左侧电源区整合**：将 Adafruit MAX98357A（含 2024 端子保守高度）移至右侧喇叭正下方，缩短 Class-D BTL 走线并腾空左侧；左侧按 B2 核对尺寸放入 Pololu `U3V70F5 #2891`（40.64 × 15.24 × 5.485 mm）、PS1 综合电源控制板预算（38 × 30 × 9 mm 双面 SMD 空间）、MAX17048 电量计及放大后的 DFRobot DFR0030 触摸板（22 × 30 mm，已替换 P0.1 的 16 × 12 mm 旧占位）。
4. **16 mm 填充情景的诚实物理结论**：在保持 `150 × 136 × 150 mm` 原外观不变时，16 mm 均匀填充使内部椭球净空缩至 `118 × 104 × 118 mm`。在该椭球低位（Z ≈ 51–70 mm），`97 mm` 宽电芯托盘与 `103 mm` 底盖无法与 16 mm 全周等厚填充并存（剩余突出件：mcu(132.88mm³)、mic(1.68mm³)、battery(4.49mm³)、touch(82.93mm³)、battery_tray(263.54mm³)、bottom_cover(25.32mm³)、frame(7.81mm³)、speaker_retainer(0.75mm³)）。因此**12 mm 填充为当前外观+LP954896 电芯下的最高零突出等厚情景**；若需更高局部柔软度，仅能在非托盘区采用分区渐变填充或更换更短电芯，不能靠扩大机身掩盖。

## 13 项自动三维检查结果

| 检查项 | 结论 |
|---|---|
| outer plush datum unchanged (150x136x150 mm) | 通过 |
| all CAD shapes valid | 通过 |
| core depth <= 90.0 mm target | 通过 |
| core width <= 112.0 mm target | 通过 |
| core height <= 110.0 mm target | 通过 |
| zero static part-to-part overlaps | 通过 |
| zero protrusions outside 8mm soft-layer cavity | 通过 |
| zero protrusions outside 12mm soft-layer cavity | 通过 |
| zero conductive intrusions into 15mm ESP32-S3 antenna keepout | 通过 |
| zero blocked wire/vent/USB-plug corridors | 通过 |
| zero tail linkage collisions across -25..+25 deg | 通过 |
| zero downward tray+battery module extraction blockers (service concept) | 通过 |
| STEP re-import valid with solids | 通过 |

## 逐件三维包围盒（mm）

| 部件 | BOM | X 范围 | Y 范围 | Z 范围 |
|---|---|---|---|---|
| `mcu` | E01 | [-12.7, 12.7] | [-20.9, -6.3] | [71.7, 134.9] |
| `display` | E02 | [-36.4, 36.4] | [-61.5, -43.1] | [60.0, 116.0] |
| `mic` | E03 | [-43.0, -25.0] | [-20.8, -12.5] | [94.0, 110.0] |
| `amp` | E04 | [17.3, 36.7] | [-31.9, -14.1] | [80.2, 89.8] |
| `speaker` | E05 | [29.2, 34.8] | [-19.0, 9.0] | [91.0, 119.0] |
| `servo` | E06 | [-10.4, 21.9] | [-7.0, 25.5] | [82.9, 95.1] |
| `battery` | E07 | [-48.5, 48.5] | [-26.8, 21.8] | [56.2, 68.2] |
| `power_pcb` | E08/E21 | [-50.0, -12.0] | [-11.0, 19.0] | [87.0, 96.0] |
| `boost` | E09 | [-52.8, -12.2] | [4.4, 19.6] | [76.8, 82.2] |
| `gauge` | E10 | [-44.9, -19.1] | [-7.2, 13.2] | [98.4, 105.6] |
| `touch` | E11 | [-47.0, -25.0] | [-16.0, 14.0] | [105.5, 112.5] |
| `battery_tray` | 结构件 | [-51.5, 51.5] | [-31.5, 24.5] | [52.5, 69.5] |
| `battery_lid` | 结构件 | [-51.5, 51.5] | [-31.5, 24.5] | [69.5, 71.5] |
| `bottom_cover` | 结构件 | [-51.5, 51.5] | [-31.5, 24.5] | [50.0, 52.0] |
| `frame` | 结构件 | [-53.0, 53.0] | [-36.0, 26.0] | [71.5, 93.0] |
| `screen_bracket` | 结构件 | [-40.0, 40.0] | [-48.0, -44.0] | [56.5, 119.5] |
| `servo_cradle` | 结构件 | [-8.3, 19.7] | [-7.5, 22.5] | [80.5, 97.5] |
| `speaker_retainer` | 结构件 | [34.2, 36.8] | [-21.0, 11.0] | [89.0, 121.0] |
| `mask_bezel` | 结构件 | [-41.0, 41.0] | [-64.0, -62.6] | [59.0, 117.0] |

## 尚未闭合项（不以本候选宣称 B3 验收完成）

- Candidate layout only; B2 battery revision/NTC/PCM, INMP441 breakout, and PS1 actual routed PCB outline remain open.
- Mounting bosses, fasteners, board retention clamps, servo reaction bracket, cable bend radii and disassembly tool clearance belong to BODY-005.
- 12mm and 16mm soft-layer stuffing margins are explicitly computed without moving the 150x136x150mm exterior; any 16mm physical chord constraint with a 97mm-wide battery is reported honestly.
- Thermal/CFD/plush insulation re-simulation belongs to B4; physical testing belongs to B7.

## 交付文件与复现

- [交互式三维投影评审页](../output/B3_CORE_DEPTH_REVIEW.html) · [深度压缩对比图](core_depth_B3/depth_projection_B3_CD1.svg)
- [装配 STEP](../output/cad/core_depth_B3/mochi_core_depth_B3_CD1.step) · [参数配置](../config/core_depth_B3.json) · [检查 JSON](core_depth_B3/checks.json)
- [原概念深度归因基线](core_depth_diagnosis.md)

```sh
XDG_CACHE_HOME="$PWD/.cache" .venv/bin/python cad/build_core_depth_B3.py
XDG_CACHE_HOME="$PWD/.cache" MPLCONFIGDIR="$PWD/.cache/matplotlib" .venv/bin/python cad/render_core_depth_B3.py
```
