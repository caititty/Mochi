# B6原始外观还原与标准版虚拟样机交付包 · B6-AP1 / B6-DP1 · 2026-11-30

**本交付严格对照原始参考图 [01_Original_Multiangle.png](../../references/01_Original_Multiangle.png) 与 [02_Original_Six_Views_and_Expressions.png](../../references/02_Original_Six_Views_and_Expressions.png)，建立奶油白身体、焦糖垂耳、薄荷绿蝴蝶结、圆角黑面罩、紫色眼睛、粉掌四爪及底部维护面板的可编辑 CadQuery 外观模型，并与 B3-MD1 内部机芯（深度 89.64 mm）一致输出全部七类视图及完整虚拟交付索引。**

本包为**纯虚拟样机阶段性总成**；B2 外部供应商资料、B5 目标工具链（ESP-IDF/Wokwi）及 B7 专业评审与实物测试仍按原验收门槛显式保留，不构成生产或安全批准。

## 外观尺寸核对（对照 [README_设计说明.txt](../../references/README_设计说明.txt)）

| 尺寸项 | B6-AP1 实测 | 原设计目标范围 | 结论 |
|---|---:|---|---|
| 身体宽度 | **149.63 mm** | 145–150 mm | 符合 |
| 含焦糖垂耳宽度 | **164.9 mm** | 160–170 mm | 符合 |
| 含蝴蝶结总高 | **161.02 mm** | 150–165 mm（原含耳/顶饰） | 符合 |
| 不含尾巴深度 | **135.6 mm** | 135–150 mm | 符合 |
| 内部匹配机芯 | **B3-MD1（106.04 × 89.64 × 84.97 mm）** | ≤ 112 × 90 × 110 mm | 8/12 mm 填充零突出 |

## 标准版虚拟交付清单（全量 SHA256 见 [manifest.json](delivery_package_B6/manifest.json)）

| 交付项 | 入口 | 核心证据摘要 |
|---|---|---|
| B2 统一BOM与厂家来源 | [research/BOM.md](../research/BOM.md) | 35 组物料 / 73 条来源，未确认价格与缺口显式保留 |
| B2 完整验收审计 | [reports/B2_completion_review.md](../reports/B2_completion_review.md) | 原始4项验收：1满足 / 3开放（保持严格门槛） |
| B2 IP1 主电源参考指针 | [reports/B2_power_integration_review.md](../reports/B2_power_integration_review.md) | 302 实例 / 79 IC / 39 页，ERC 0 错 4 警告，RIP1/R39 DNP |
| B2 CSQ1 紧凑时序收敛 | [reports/B2_compact_sequencer_review.md](../reports/B2_compact_sequencer_review.md) | LTC2937 + 16 门替换 47 IC 分立充控 → 50 IC（-37.5%） |
| B2 PS1 拆分辅助+I2C+主机分支 | [reports/B2_power_system_review.md](../reports/B2_power_system_review.md) | 两路辅助 LDO 超 150 mA 均 0/135；TCA9406 关机高阻；3 路主机保护分支 |
| B2 PS2 端口TVS与零警告收敛 | [reports/B2_power_system_v2_review.md](../reports/B2_power_system_v2_review.md) | 256 实例 / 56 IC / 33 页，原生 KiCad ERC 1 错 / 0 警告 |
| B2-SRC1 原厂手册与开源PCB归档 | [reports/B2_official_sourcing_update.md](../reports/B2_official_sourcing_update.md) | 8份原厂SHA256归档：RRC1130 / TI TPS7B8133-Q1 / Vishay SMBJ12A / TI TVS1400 / Bourns 3A熔断器 + Adafruit #3421/#3006/#5580 .brd孔位 |
| B2-PS3 零压差LDO+20V熔断+RRC1130 | [reports/B2_power_system_v3_review.md](../reports/B2_power_system_v3_review.md) | 258 实例 / 56 IC / 34 页，原生 KiCad ERC 1 错（RRC4 DNP）/ 0 警告，4.48 V 压差余量 +530 mV |
| B2-PS3-PCB2 6层电源板全量布线与嘉立创制板包 | [reports/B2_ps3_pcb_layout_review.md](../reports/B2_ps3_pcb_layout_review.md) | 46.0×36.0×1.6 mm 6层 FR-4 ENIG POFV，258 封装/163 网络 100% 布通（5861 线段/1157 过孔），原生 KiCad DRC 0 错 / 0 警告 / 0 飞线，含嘉立创 Gerber/钻孔/BOM/CPL 与 DIY 上电手册 |
| B3-MD2 RRC1130硬壳与#3421机芯 | [reports/B3_rrc1130_mechanical_review.md](../reports/B3_rrc1130_mechanical_review.md) | 106.0×89.6×80.95 mm（减高 4.02 mm / 减重 35 g），0 交叠 / 0 工具干涉 / 8 & 12 mm 填充零突出 |
| B3-CD1 机芯深度压缩候选 | [reports/B3_core_depth_review.md](../reports/B3_core_depth_review.md) | 107.5 mm → 90.0 mm，0 交叠 / 0 天线侵入 / 8 & 12 mm 填充零突出 |
| B3-MD1 承力细节与概念STL | [reports/B3_mechanical_detail_review.md](../reports/B3_mechanical_detail_review.md) | 包络 106.04×89.639×84.969 mm，4×M2 防刺穿螺柱 + 9 个概念 STL |
| B4-TH1 耦合电热与跌落分析 | [reports/B4_power_thermal_review.md](../reports/B4_power_thermal_review.md) | 81 稳态 + 2 小时瞬态 + 12 故障 + 48 跌落情景 |
| B5-FW1 本地安全状态机与HAL | [reports/B5_firmware_core_review.md](../reports/B5_firmware_core_review.md) | C++17 零警告编译，26/26 故障注入断言 PASS |
| B5-IDF1 ESP32-S3真目标固件与Wokwi实跑 | [reports/B5_esp32s3_target_review.md](../reports/B5_esp32s3_target_review.md) | ESP-IDF v5.4.5 实编 esp32s3 零警告（含 esp_brain_wss.hpp）+ Wokwi 云端仿真 13/13 PASS（stack_hwm 3420B / heap 176KB）+ BLE/cJSON 24/24 + Brain WSS 32/32 PASS |
| B5-JOINT-080 Body×Brain 0.8.0跨进程WSS联调 | [reports/B5_body_brain_joint_review.md](../reports/B5_body_brain_joint_review.md) | 真实 mochi-brain 0.8.0 × body-host/0.1.0 TLS 1.2+ /ws/body 8/8 PASS（鉴权/hello/对话/动作拒绝/cancel_ack/重连，physical_actions=0） |
| B5 宿主机WSS/BLE/契约测试 | [reports/B5_native_host_review.md](../reports/B5_native_host_review.md) | 43 C++ 策略 + 9 分片 + 15 Schema + 39 WSS/TLS 宿主机测试 |
| B6-AP1 可编辑奶油团子外观STEP | [output/cad/appearance_B6/mochi_appearance_B6_AP1.step](../output/cad/appearance_B6/mochi_appearance_B6_AP1.step) | 体宽 149.63 mm / 含耳 164.9 mm / 7 视图与 B3-MD1 对齐 |

## 一键离线复现命令（从 `mochi-body/` 执行，不联网、不装软件）

```sh
.venv/bin/python scripts/run_B2_review.py
.venv/bin/python scripts/build_and_check_ps2_B2.py
XDG_CACHE_HOME="$PWD/.cache" .venv/bin/python cad/build_core_depth_B3.py
XDG_CACHE_HOME="$PWD/.cache" .venv/bin/python cad/build_mechanical_detail_B3.py
MPLCONFIGDIR="$PWD/.cache/matplotlib" .venv/bin/python scripts/analyze_power_thermal_B4.py
.venv/bin/python scripts/test_body_host.py
.venv/bin/python scripts/test_body_firmware_B5.py
.venv/bin/python scripts/test_body_contract.py
XDG_CACHE_HOME="$PWD/.cache" MPLCONFIGDIR="$PWD/.cache/matplotlib" .venv/bin/python cad/build_appearance_B6.py
.venv/bin/python scripts/build_delivery_package_B6.py
.venv/bin/python scripts/check_project.py
```

## 显式保留的未闭合门槛（不得以虚拟包替代）

- B2-A2 (BODY-001): Supplier revision drawing, NTC R-T table/reference node & PCM erratum for LP954896.
- B2-A4 (BODY-003): Final INMP441 breakout, exact vendor board revisions/connectors & routed PS1/PS2 PCB outline.
- B2-A3 (BODY-002): Exact TVS MPN/20V abuse fuse, TLV704 4.48V/35C dropout, LTC2937 bench EEPROM workflow & final main-power promotion.
- B5 (BODY-008/009/010): ESP-IDF v5.4.5 target ESP32-S3 firmware built (including esp_brain_wss.hpp) & Wokwi live simulation passed (13/13 on-target scenarios); real BLE phone pairing, I2S acoustics & hardware sensor calibration remain B7.
- B5 (BODY-014): Host Body x Brain 0.8.0 live cross-process WSS passed 8/8 (reports/B5_body_brain_joint_review.md) and ESP32-S3 WSS adapter compiled & verified; real ESP32-S3 LAN WSS bench (SNTP + ECDSA P-256 CA) and formal protocol freeze remain B7/open.
- B7 (BODY-015): Post-procurement professional battery/charge safety review, physical thermal/blockage/peak/RF/durability tests & real plush sewing pattern.
