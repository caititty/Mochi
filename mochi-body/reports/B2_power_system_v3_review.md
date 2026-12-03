# B2-PS3 零压差辅助源、20 V 滥用熔断与 RRC1130 电池集成评估 · 2026-11-30

**在 PS2 零警告基线上落地全部已归档的大厂一手选型，生成可编辑 KiCad 10.0.8 工程（258 实例 / 56 IC / 34 页），原生 KiCad ERC 保持 `1 错误（已声明 RRC4 DNP）/ 0 警告`。**

## 本轮闭合的三项 PS2 硬件设计缺口

| 变更模块 | PS3 正式候选料号 | 依据手册与量化核验 |
|---|---|---|
| **双路辅助 LDO（`U5` / `UAUX1`）** | **TI `TPS7B8133QDGNRQ1`**（替换 `TLV70433`） | 40 V/45 V 耐压、150 mA、Iq 2.7 µA；`-40..150 °C @ 150 mA` 最大压差 **650 mV**，4.48 V 跌落下仍有 **+530 mV 裕量**（见 [ldo_dropout_audit.csv](power_system_v3_B2/ldo_dropout_audit.csv)） |
| **20 V 持续滥用 + 浪涌协同** | **Bourns `SF-1206F300-2`（`FUSB1`）+ Vishay `SMBJ12A`（`DTVS1`）** | 3.0 A / 32 VDC / 50 A 分断、`23.25 mΩ`（2 A 充电仅压降 46.5 mV / 0.093 W）；20 V 持续滥用经 `SMBJ12A`（≤19.9 V）触发熔断（`I²t = 0.501 A²s`，15 A 约 2.2 ms 断开，见 [fuse_tvs_coordination.csv](power_system_v3_B2/fuse_tvs_coordination.csv)） |
| **认证标准电池包（`JBATT1`）** | **德国 RRC `RRC1130`（P/N `110019`）+ `RRC-MC11-90-2`（P/N `210520`）** | **IEC 62133 / UL2054 / CCC / UN38.3** 认证刚性硬壳；`3.80 V / 3810 mAh / 14.47 Wh`、内阻 **`< 60 mΩ`**、3.0 A 持续放电；`BQ25895` 关机默认 `4.208 V` 对 4.35 V 体系天然防过充，经 `TCA9406` 隔离读取内置 I2C 电量计并保留独立外贴 NTC/TMP390 硬切 |

## 安全边界与保留项

- `R39`、`RIP1`、`RRC4`、`RRC5` 继续保持 **DNP**（不构成生产放行或安全认证）；当前主电源历史指针 `config/B2_current_power.json` 仍保留 `IP1` 以维持历史审计连续性。
- 后续物理验证项（B7）：`RRC1130` 详细 I2C 寄存器交互联调、20 V 滥用实测熔断波形、LTC2937 产测烧录工装及专业电池/充电安全评审。

## 交付文件

- [配置 JSON](../config/power_system_v3_B2.json) · [网络 JSON](../electronics/power_system_v3_B2.json) · [KiCad 工程](../electronics/kicad_power_system_v3_B2/mochi_power_system_v3_B2.kicad_pro)
- [ERC JSON](power_system_v3_B2/erc.json) · [压差表](power_system_v3_B2/ldo_dropout_audit.csv) · [熔断/TVS 协同表](power_system_v3_B2/fuse_tvs_coordination.csv) · [检查 JSON](power_system_v3_B2/checks.json)
