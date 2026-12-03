# B2-PS3 定制 6 层电源板全量布线、原生 KiCad DRC 零错零警告与嘉立创制板包 · PS3-PCB2 · 2026-11-30

**基于零警告 `B2-PS3` 原理图完成 6 层 `.kicad_pcb`（`46.0 × 36.0 × 1.6 mm`，嘉立创标准 `JLC06161H-3313` FR-4 沉金 ENIG + 免费树脂塞孔 POFV 盘中孔，4×M2 边角孔）全部 `258` 颗封装布局与全部 `163` 组网络（835 焊盘）100% 铜箔走线（`5861` 段走线、`1157` 颗通孔过孔 + `8` 颗散热过孔），通过原生 KiCad 10.0.8 DRC 实测 `0` 错误 / `0` 警告 / `0` 飞线，并直接导出嘉立创 6 层制板 Gerber 压缩包、Excellon 钻孔、BOM CSV 与 CPL 坐标文件。**

> **安全边界**：原生 DRC `0 错误 / 0 警告 / 0 飞线` 证明了 100% 电气连通与嘉立创 6 层工艺规则合标，**不等于已做实物安规测试**；首版打样严格保留 `R39 / RIP1 / RRC4 / RRC5` 为 `DNP`（不贴片），上电前必须按 [PS3_DIY_BRINGUP_SOP.md](../docs/PS3_DIY_BRINGUP_SOP.md) 使用限流稳压电源逐级测量。

## 板框、叠层、布线与 DRC 实测指标（JLCPCB 6 层 ENIG + 免费 POFV 工艺）

| 指标 | 实测值 | 说明 |
|---|---|---|
| 板框尺寸 | **`46.0 × 36.0 × 1.6 mm`** | 4×M2 安装孔（2.2 mm 孔径，距边 3.0 mm），与 `B3-MD2` 机芯总装零干涉 |
| 6 层叠层 | `F.Cu` (1 oz) / `In1.Cu` 完整 `GND` / `In2.Cu` 水平信号 / `In3.Cu` 垂直信号 / `In4.Cu` 完整 `AON` 电源 / `B.Cu` (1 oz) | FR-4 1.6 mm ENIG，线宽/间距 `0.10 mm`（4 mil，嘉立创 6 层下限 3.5 mil），盘中孔 POFV `0.30 / 0.15 mm` 免费 |
| 布局密度 | 顶层 **114 颗** / 底层 **144 颗**（网络亲和聚类布局） | 4 处安全跳线 `R39/RIP1/RRC4/RRC5` 置于顶层便于手工测电压与焊接 |
| 布线统计 | **`5861` 段走线 · `1157` 颗过孔 · `8` 颗散热过孔** | C++17 6 层双平面路由器，迭代 `3` 轮 100% 收敛 |
| 原生 KiCad 10.0.8 DRC | **`0 错误 / 0 警告 / 0 未连飞线`** | 0 轮廓重叠、0 间距/孔距违例、0 孤立死铜、100% 电气连通 |
| 嘉立创制板包 | **16 份 Gerber+钻孔文件 + BOM + CPL（254 颗贴片坐标）** | `R39/RIP1/RRC4/RRC5` 与 4×M2 孔已自动从贴片 CPL 中排除 |

## 制板与审查文件入口

- **嘉立创一键上传制板包（6 层 Gerber + Excellon 钻孔）**：[jlcpcb_gerber_PS3_6L_46x36mm.zip](../output/electronics/ps3_pcb_B2/jlcpcb_fab/jlcpcb_gerber_PS3_6L_46x36mm.zip)
- **嘉立创贴片 BOM & CPL 坐标**：[jlcpcb_bom_PS3.csv](../output/electronics/ps3_pcb_B2/jlcpcb_fab/jlcpcb_bom_PS3.csv) · [jlcpcb_cpl_PS3.csv](../output/electronics/ps3_pcb_B2/jlcpcb_fab/jlcpcb_cpl_PS3.csv)
- **无硬件工程师版·DIY 分步安全上电测试手册**：[PS3_DIY_BRINGUP_SOP.md](../docs/PS3_DIY_BRINGUP_SOP.md)
- **可编辑 KiCad 工程与 3D STEP**：[mochi_power_system_v3_B2.kicad_pcb](../electronics/kicad_power_system_v3_B2/mochi_power_system_v3_B2.kicad_pcb) · [ps3_power_pcb_46x36mm.step](../output/cad/core_rrc1130_B3_MD2/ps3_power_pcb_46x36mm.step)
- **6 层矢量铜箔预览与原生 DRC 报告**：[B2_PS3_PCB_LAYOUT_REVIEW.html](../output/B2_PS3_PCB_LAYOUT_REVIEW.html) · [DRC JSON](power_system_v3_B2/pcb_drc.json) · [检查 JSON](power_system_v3_B2/pcb_checks.json)
