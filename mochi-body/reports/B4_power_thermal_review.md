# B4供电与散热条件验证（PS1电路 + B3-CD1 12mm压缩布局）· B4-TH1 · 2026-11-30

**本报告耦合 PS1 真实器件损耗公式与 B3-CD1（12 mm 填充零突出）布局，完成 81 组稳态、2 小时瞬态、12 组故障发热与 48 组峰值电压跌落分析。全部毛绒导热、接触热阻与电芯内阻均为显式上下界假设，不构成实物温升预测或安全批准（实物测试保留在 B7）。**

## 核心风险发现（诚实暴露红区，不做虚假达标）

| 典型工况（35℃ 最高环境、全封闭） | 电池节点条件温度 | 电源/逻辑热点条件温度 | 工程风险与处置 |
|---|---:|---:|---|
| 关机充电 0.75A（`nominal_12mm`） | **43.02 °C** | 46.76 °C | 低于 45℃ 充电上限；依赖硬件 NTC/TMP390 切断 |
| 关机充电 0.75A（`worst_insulated`） | **55.74 °C** | 63.35 °C | **高保温/高内阻最坏假设逼近或超过 45℃ 风险区**，必须保留底进顶排通风且禁止无温控充电 |
| 持续语音交互（`nominal_12mm`） | 72.31 °C | **97.02 °C** | 超过 60℃ 线性模型警示线；需依赖低进高排通风与语音占空比限功 |
| 持续语音交互（`worst_insulated`） | 155.13 °C | **197.75 °C** | **显著超温红区**；严禁长时全功率封闭语音，B5 固件须加入 TMP117 降功/停机 |
| 故障 F1：舵机堵转 565mA 持续钳位（35℃） | 78.41 °C（60分） | **146.12 °C**（稳态） | 即使 `UHOST3` 硬件限流 565mA，持续堵转仍导致严重局部温升，**B5 固件必须设舵机动作超时自动断 PWM** |

- 81 组稳态矩阵中：**6 组**关机充电电池节点超 45℃，**27 组**核心逻辑/升压节点超 60℃（全部集中在 `worst_insulated` 或 35℃ 持续语音封闭/堵塞情景，见 [steady_thermal_matrix.csv](power_thermal_B4/steady_thermal_matrix.csv)）。
- 48 组峰值跌落矩阵中：在 `V_ocv = 3.2 V` 且高内阻（`240 mΩ`）下，`voice_plus_servo_peak`（1.35 A @ 5 V）或三路同时满限流（2.505 A @ 5 V）会将 `VBAT_PROT` 拉至 3.0 V 以下触发 `U7` 欠压保护或超过 3.0 A 持续放电限值（共 **4 组**常规工况低电触发欠压，见 [peak_sag_matrix.csv](power_thermal_B4/peak_sag_matrix.csv)）；因此 B5 固件应在 `MAX17048` 低电量（如 `< 3.45 V`）时主动禁用舵机与限制功放音量。

## 交付文件与复现

- [交互式电热图表评审页](../output/B4_POWER_THERMAL_REVIEW.html)
- [81组稳态CSV](power_thermal_B4/steady_thermal_matrix.csv) · [12组故障瞬态CSV](power_thermal_B4/fault_thermal_matrix.csv) · [48组峰值跌落CSV](power_thermal_B4/peak_sag_matrix.csv) · [检查JSON](power_thermal_B4/checks.json)

```sh
MPLCONFIGDIR="$PWD/.cache/matplotlib" .venv/bin/python scripts/analyze_power_thermal_B4.py
```

## 限制边界

- Lumped 4-node RC conductance model; no CFD airflow, radiation or 3D FEA calibration.
- Plush effective thermal conductivity, convection h and vent blockage degradation are unmeasured sensitivity scenarios.
- Battery internal resistance and SG90 stall heat await final supplier datasheets and B7 physical calorimetry/thermocouple tests.
- No temperature result in this model constitutes safety certification or production approval.
