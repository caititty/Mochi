# B2端口浪涌、机壳屏蔽与远端热诊断补齐 · PS2 · 2026-11-30

**PS2 在 PS1（56 IC）基础上补齐 USB-C 机壳屏蔽 RC 泄放网络（`1 MΩ || 4.7 nF`）与 `12 V` 截止 `VBUS_TVS` 候选，原生 KiCad 10.0.8 ERC 首次收敛至 `1 错误 / 0 警告`（唯一错误为声明的 `RRC4` DNP 隔离未驱动，全部历史警告已合法清零）。当前主电源仍为 IP1，R39/RIP1/RRC4/RRC5 保持 DNP。**

## 三项补齐内容

1. **机壳屏蔽端接（`SHIELD_TERMINATION`）**：USB-C 外壳 `CHASSIS_TBD` 经 `RSHD1`（1 MΩ）并联 `CSHD1`（4.7 nF / 1 kV 级）接 `GND`，消除原 PS1 剩余 2 条 `CHASSIS_TBD` 警告（ERC 降至 **1 错 / 0 警告**）。实际静电放电与辐射整改保留在 B7。
2. **VBUS 浪涌与过压协调（`VBUS_TVS`）**：在 `VBUS_RAW` 入口加入 `SMBJ12A` 级单向 `12 V` 截止 TVS 候选（`DTVS1`）：正常 5 V 及异常 9–12 V 充电器不导通（防 TVS 烧毁，由 `U2` OVLO 6 V 与 `UL1` 5.5 V 切断），快速浪涌钳位 `≤ 19.9 V`（低于 `TPS259470` 23 V、`TLV704` 24 V 及 `LTC2937 V1` 分压后 `3.96 V << 6 V`）。同时诚实保留**持续 20 V 异常 USB-PD 需串入自恢复保险丝/输入熔断器配合**的开放项（见 [port_surge_coordination.csv](power_system_v2_B2/port_surge_coordination.csv)）。
3. **远端 `TMP390` 伪正常诊断分层（[remote_thermal_audit.csv](power_system_v2_B2/remote_thermal_audit.csv)）**：运行态由 B5-FW1 固件通过独立 I2C `TMP117` + `BQ25895 TS` 与硬件标志交叉核验；V1 关机充电下电池侧仍有 `BQ25895` 独立 `NTC_TS` 二重保护，而机芯单颗 `TMP390` 无自检伪正常仍诚实保留在 B7 专业安全评审项。

## 交付与复现

- [原理图预览](../output/B2_POWER_SYSTEM_V2_REVIEW.html) · [可编辑KiCad](../electronics/kicad_power_system_v2_B2/mochi_power_system_v2_B2.kicad_pro)
- [网络JSON](../electronics/power_system_v2_B2.json) · [参数](../config/power_system_v2_B2.json) · [检查JSON](power_system_v2_B2/checks.json)
- [浪涌协调CSV](power_system_v2_B2/port_surge_coordination.csv) · [远端热诊断CSV](power_system_v2_B2/remote_thermal_audit.csv)

```sh
.venv/bin/python scripts/build_and_check_ps2_B2.py
```
