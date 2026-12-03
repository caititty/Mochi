# Mochi Body · 身体架构与验证

本项目负责麻薯的机械、电子、电池与充电、ESP32固件、无线管理及身体测试。AI大脑和大脑评测由独立的[mochi-brain](../mochi-brain/README.md)维护；[职责边界](docs/PROJECT_SCOPE.md)明确双方接口与本地安全权限。

**执行优先级：先完成Body自身标准版，Brain联合联调暂缓。** 详见[交付顺序](docs/BODY_EXECUTION_ORDER.md)。

**当前主阶段：B2 标准版选型与电源方案冻结。** B0工程隔离、B1概念基线已完成；这不代表详细设计或整机安全通过。阶段状态以[阶段看板](reports/phase_status.md)为入口，[验收目标](docs/ROADMAP.md)逐项列出目标、证据和缺口，机器可读定义在[stages.json](config/stages.json)。

2026-11-29当前电源评审入口已更新为[IP1参考合图](reports/B2_power_integration_review.md)：主电源、CM1检测、CS1锁存、阶段请求/超时及三路门驱动已连接。302个候选/契约实例、79个IC、187个网络、39页原理图，ERC为0错误/4警告。RIP1充电授权及R39运行授权保持DNP；79IC架构的成本/空间、公共故障和异步电气仍需收敛，不能作为产品定稿或充电使用方案。

2026-11-30新增[CB1控制域迁移与核算](reports/B2_control_domain_review.md)及[原理图预览](output/B2_CONTROL_DOMAIN_REVIEW.html)：196端点已分类，独立候选分支310实例/80IC/40页，ERC保留1错误/4警告。RRC4隔离连接不装配，因此控制域未供电；RIP1/R39仍DNP。72个AON与2个USB控制IC已列账；36组启动压力超过原150mA辅助源额定值，保证最大电流尚未知。当前主电源仍为IP1，恢复充电及架构精简均未完成。

2026-11-30新增[CSQ1紧凑时序收敛评估](reports/B2_compact_sequencer_review.md)及[原理图预览](output/B2_COMPACT_SEQUENCER_REVIEW.html)：用1颗`LTC2937IUHE#PBF`+16颗外部安全/本地确认/恢复隔离门替换原47IC分立充控（CM1+CS1+IP1），独立28页收敛分支共229实例/50IC（较CB1减少30IC/-37.5%），71项声明检查通过，ERC保留1错误/4警告，R39/RIP1/RRC4/RRC5均DNP。AON IC由72降至42、稳态USB压力峰值由99.37mA降至62.95mA、启动超150mA组数由36降至21/135（仍未清零）；辅助源选型与电池恢复许可仍待闭合。

2026-11-30新增[PS1拆分辅助供电、I2C隔离与主机分支评估](reports/B2_power_system_review.md)及[原理图预览](output/B2_POWER_SYSTEM_REVIEW.html)：在CSQ1上拆分U5（CC专用，峰值13.13mA）与`UAUX1(TLV704)+UAUX2(TPS2553 RILIM=210kΩ)`（控制域浪涌硬钳位≤150mA，两路启动超150mA均降至**0/135**、最坏软充1.203ms），新增`TCA9406`双向关机高阻I2C隔离（`VCCA=3.3V≤VCCB=5.0V`）与3路`TPS2553`主机保护分支（MCU/音频/舵机），共253实例/56IC/32页，51项检查通过；`MAIN_5V`两项警告合法消除，ERC收敛至**1错误/2警告**，R39/RIP1/RRC4/RRC5仍DNP。TLV704 4.48V/35℃压差、VBUS TVS、机壳屏蔽与LP954896恢复许可仍待闭合。

新增[RC1恢复供电评估](reports/B2_recovery_review.md)与[原理图预览](output/B2_RECOVERY_REVIEW.html)：1IC的独立控制供电候选尚未接入IP1，RRC4保持DNP；运行欠压仍阻断充电，恢复充电硬件未实现。已导出196处电池域引脚清单，保留7组掉压/4组启动压力反例；LTC2937/TPS38700仍为未选定架构候选。

原始B2四项验收仍为1项满足、3项开放。统一BOM现为35组、73条来源；准确电池/NTC/PCM、模块尺寸与产品选型仍有缺口。初始180nF候选的7组早超时已保留；330nF候选按声明条件完成36组正常建立及72组停滞复检。检测链伪正常和公共健康误报仍有反例，检查通过不能替代实物或安全评审。

[B2.4主电源基线](reports/B24_charge_review.md)、[CM1独立检测](reports/B2_charge_monitor_review.md)及[CS1独立锁存](reports/B2_charge_session_review.md)保持可复现；历史文件没有被改写为已集成或已安全。IP1的本地确认恢复、固定最低1.5A Rp预算与旧B2.4宿主机契约存在显式差别。

[Body回传Brain的联动说明](docs/BODY_TO_BRAIN_REPLY_073.md)：新增body-host/0.1.0宿主机WSS/会话/取消参考，26项策略与13项Body自建TLS/WS测试通过，动作与音频关闭。已观察Brain 0.7.4及Schema更新，但尚未连接实际Brain、未构建ESP-IDF目标、未双方确认或冻结协议。

2026-11-30新增[PS2端口TVS、屏蔽RC与零警告收敛](reports/B2_power_system_v2_review.md)及[原理图预览](output/B2_POWER_SYSTEM_V2_REVIEW.html)：在PS1基础上补充USB-C外壳1MΩ||4.7nF Y/2kV RC泄放、`DTVS1` 12V截止VBUS_TVS钳位及TMP390远端热滞回审计，共256实例/56IC/33页，原生KiCad ERC首次收敛至**1错误/0警告**（唯一错误为已声明DNP隔离域RRC4）；R39/RIP1/RRC4/RRC5仍DNP。同日交付[B6-AP1/B6-DP1标准版虚拟样机交付总包](output/VIRTUAL_DELIVERY_PACKAGE.html)（含[总报告](reports/B6_virtual_delivery_review.md)与43项[SHA256清单](reports/delivery_package_B6/manifest.json)），严格保持B2–B6未闭环外部与实物门槛。

| 阶段 | 当前状态 | 目标 |
|---|---|---|
| B0 工程隔离 | 已完成 | Body独立目录、环境与检查入口，本轮整理不写入Brain |
| B1 概念基线 | 已完成 | 可重建CAD、BOM/来源、几何预检、条件分析与策略草案 |
| B2 选型与电源冻结 | 当前主阶段 | 准确电池/充电/板型及可评审电源方案 |
| B3 详细机械与装配 | 部分完成 | 解决深度/填充层，补全固定、线束、公差与拆装 |
| B4 供电与散热验证 | 部分完成 | 可信输入下的规定环境、工况和故障敏感性分析 |
| B5 固件与模拟闭环 | 部分完成 | 实际ESP-IDF应用、外设/网络和Wokwi工程 |
| B6 外观及虚拟交付 | 部分完成 | 严格对照原图的毛绒外观与完整交付包 |
| B7 专业评审及实测 | 后续另行开展 | 当前不采购硬件，实测不能由仿真替代 |
| X1 4G扩展 | 部分完成，独立跟踪 | V1不装4G；真实件下验证空间、供电和散热可行性 |

## 已有文件

| 内容 | 入口 |
|---|---|
| **标准版虚拟样机交付总包（B6）** | [交互式总包入口](output/VIRTUAL_DELIVERY_PACKAGE.html)、[交付总报告](reports/B6_virtual_delivery_review.md)、[七视图总览](output/appearance_B6/contact_sheet_7views.png)、[可编辑外观STEP](output/cad/appearance_B6/mochi_appearance_B6_AP1.step)、[SHA256清单](reports/delivery_package_B6/manifest.json) |
| B2-PS3-PCB2 6层电源板全量布线与制板包 | [布线与DRC零错报告](reports/B2_ps3_pcb_layout_review.md)、[6层矢量预览](output/B2_PS3_PCB_LAYOUT_REVIEW.html)、[嘉立创Gerber包](output/electronics/ps3_pcb_B2/jlcpcb_fab/jlcpcb_gerber_PS3_6L_46x36mm.zip)、[BOM/CPL](output/electronics/ps3_pcb_B2/jlcpcb_fab/jlcpcb_bom_PS3.csv)、[DIY上电手册](docs/PS3_DIY_BRINGUP_SOP.md) |
| B2-PS3零压差LDO/20V熔断/RRC1130 | [报告与压差/熔断表](reports/B2_power_system_v3_review.md)、[原理图预览](output/B2_POWER_SYSTEM_V3_REVIEW.html)、[可编辑工程](electronics/kicad_power_system_v3_B2/mochi_power_system_v3_B2.kicad_pro)、[参数](config/power_system_v3_B2.json) |
| B3-MD2 RRC1130与#3421精确机芯 | [适配报告](reports/B3_rrc1130_mechanical_review.md)、[装配STEP](output/cad/core_rrc1130_B3_MD2/mochi_core_rrc1130_B3_MD2.step)、[参数](config/core_rrc1130_B3.json)、[检查JSON](reports/mechanical_detail_B3/rrc1130_checks.json) |
| B2-SRC1大厂手册与开源PCB归档 | [选型闭环报告](reports/B2_official_sourcing_update.md)、[8份原厂SHA256清单](research/b2_sourcing/download_manifest.json)、[原厂PCB孔位解析](research/b2_sourcing/pcb_geometry_audit.json) |
| PS2端口TVS与零警告分支 | [报告与浪涌/热审计](reports/B2_power_system_v2_review.md)、[原理图预览](output/B2_POWER_SYSTEM_V2_REVIEW.html)、[可编辑工程](electronics/kicad_power_system_v2_B2/mochi_power_system_v2_B2.kicad_pro)、[参数](config/power_system_v2_B2.json) |
| IP1当前参考合图 | [报告与未闭合项](reports/B2_power_integration_review.md)、[原理图预览](output/B2_POWER_INTEGRATION_REVIEW.html)、[可编辑工程](electronics/kicad_power_integration_B2/mochi_power_integration_B2.kicad_pro)、[当前电源指针](config/B2_current_power.json) |
| CSQ1紧凑时序收敛分支 | [报告与寄存器表](reports/B2_compact_sequencer_review.md)、[原理图预览](output/B2_COMPACT_SEQUENCER_REVIEW.html)、[可编辑工程](electronics/kicad_compact_sequencer_B2/mochi_compact_sequencer_B2.kicad_pro)、[参数](config/compact_sequencer_B2.json) |
| PS1系统辅助/隔离/主机分支 | [报告与预算表](reports/B2_power_system_review.md)、[原理图预览](output/B2_POWER_SYSTEM_REVIEW.html)、[可编辑工程](electronics/kicad_power_system_B2/mochi_power_system_B2.kicad_pro)、[参数](config/power_system_B2.json) |
| B3-CD1机芯深度压缩候选 | [对比报告](reports/B3_core_depth_review.md)、[六视图交互预览](output/B3_CORE_DEPTH_REVIEW.html)、[装配STEP](output/cad/core_depth_B3/mochi_core_depth_B3_CD1.step)、[参数](config/core_depth_B3.json) |
| B3-MD1承力与拆装细节候选 | [结构与线束报告](reports/B3_mechanical_detail_review.md)、[装配STEP](output/cad/core_depth_B3_MD1/mochi_core_B3_MD1.step)、[9个概念STL](output/cad/core_depth_B3_MD1/stl/)、[检查JSON](reports/mechanical_detail_B3/checks.json) |
| B4-TH1耦合电热与跌落分析 | [分析报告](reports/B4_power_thermal_review.md)、[图表评审页](output/B4_POWER_THERMAL_REVIEW.html)、[81组稳态CSV](reports/power_thermal_B4/steady_thermal_matrix.csv)、[48组跌落CSV](reports/power_thermal_B4/peak_sag_matrix.csv) |
| B5-JOINT-080 Body×Brain 0.8.0跨进程联调 | [联调验证报告](reports/B5_body_brain_joint_review.md)、[实测JSON](reports/native_host/joint_brain_080.json)、[联调脚本](scripts/test_body_brain_joint_B5.py)、[ESP32-S3 Brain WSS适配](firmware/esp32s3_app/main/esp_brain_wss.hpp) |
| B5-IDF1 ESP32-S3真目标固件与Wokwi工程 | [编译与边界报告](reports/B5_esp32s3_target_review.md)、[ESP-IDF工程](firmware/esp32s3_app/CMakeLists.txt)、[Wokwi工程](firmware/wokwi/README.md)、[检查JSON](reports/body_firmware_B5/esp32s3_build_checks.json) |
| B5-FW1本地状态机与外设HAL | [宿主机验证报告](reports/B5_firmware_core_review.md)、[状态机源码](firmware/body/include/body_state_machine.hpp)、[外设HAL](firmware/body/include/peripheral_hal.hpp)、[检查JSON](reports/body_firmware_B5/checks.json) |
| CS1会话锁存候选 | [报告与恢复策略变更](reports/B2_charge_session_review.md)、[图纸预览](output/B2_CHARGE_SESSION_REVIEW.html)、[可编辑工程](electronics/kicad_charge_session_B2/mochi_charge_session_B2.kicad_pro)、[参数](config/charge_session_B2.json) |
| CM1检测前端 | [报告与13组条件反例](reports/B2_charge_monitor_review.md)、[原理图预览](output/B2_CHARGE_MONITOR_REVIEW.html)、[可编辑工程](electronics/kicad_charge_monitor_B2/mochi_charge_monitor_B2.kicad_pro)、[参数](config/charge_monitor_B2.json) |
| B2全项审计入口 | [可视入口](output/B2_REVIEW.html)、[原始四项验收及逐件矩阵](reports/B2_completion_review.md)、[严格验收JSON](reports/b2_completion/acceptance.json)、[重跑记录](reports/b2_completion/review_run.json) |
| 可视评审入口 | [B2.3b连续性评审](output/B23b_POWER_REVIEW.html)、 [B2.3a电源评审](output/B23_POWER_REVIEW.html)、 [无线版评审](output/WIRELESS_REVIEW.html)、[P0.1机械概念评审](output/REVIEW.html) |
| B2.4主电源基线 | [报告](reports/B24_charge_review.md)、[历史宿主机契约](firmware/body/include/charge_sequence_model.hpp)、[主电源候选](electronics/kicad_B24/mochi_power_B24.kicad_pro)、[图纸预览](output/B24_POWER_REVIEW.html) |
| B2.3b连续性基线 | [报告与限制](reports/B23b_continuity_review.md)、[网络JSON](electronics/power_network_B23b.json)、[KiCad工程](electronics/kicad_B23b/mochi_power_B23b.kicad_pro)、[故障场景](reports/b23b/continuity_checks.json) |
| B2.3a历史基线 | [审查与勘误](reports/B23_power_design_review.md)、[网络JSON](electronics/power_network_B23.json)、[KiCad工程](electronics/kicad_B23/mochi_power_B23.kicad_pro)、[引脚/逻辑检查](reports/b23/logic_checks.json) |
| B2.2历史草案（已弃用，勿接线） | [电源网络审查](reports/B22_power_design_review.md)、[端子网络JSON](electronics/power_network_B22.json)、[KiCad原理图](electronics/kicad_B22/mochi_power_B22.kicad_sch)、[原生检查](reports/b22/kicad_verification.json)、[状态轨迹](output/electronics/B22_power_model_trace.png) |
| B2.1选型基线 | [审查报告](reports/B2_selection_review.md)、[电源架构](electronics/power_architecture_B2.md)、[元件库](research/b2/component_library.json)、[待补资料](docs/B2_supplier_questions.md) |
| BOM、资料与不确定项 | [BOM](research/BOM.md)、[厂家来源](research/sources.json)、[调研结论](reports/research_findings.md) |
| 参数化源文件 | [基础参数](config/design.json)、[无线参数](config/wireless.json)、[基础CAD](cad/build.py)、[扩展CAD](cad/build_wireless.py) |
| 装配STEP | [Wi-Fi/BLE标准版](output/cad/wireless/mochi_wifi_ble_P02.step)、[4G评估版](output/cad/wireless/mochi_4g_expansion_eval_P02.step)、[基础装配](output/cad/mochi_assembly_P01.step) |
| 独立部件与结构STL | [部件STEP](output/cad/parts_step/)、[9个基础概念STL](output/cad/print_concepts_stl/)、[4G支架概念](output/cad/wireless/lte_bracket_CONCEPT.stl) |
| 结构检查及拆装 | [几何报告](reports/geometry_check.md)、[无线几何结果](reports/wireless_geometry.json)、[装配候选步骤](docs/assembly_concept.md)、[建模限制](docs/modeling.md) |
| 电子/通信/固件 | [电路架构](electronics/wireless_power_plan.md)、[BLE接口](docs/BLE_interface.md)、[NetworkManager](docs/wireless_architecture.md)、[固件策略](firmware/body/README.md)、[Brain桥接](docs/body_brain_bridge.md) |
| 电热与扩展 | [条件电热报告](reports/wireless_power_thermal.md)、[电源风险](reports/power_risks.md)、[4G可行性](reports/4g_feasibility.md)、[模拟任务及Mock边界](docs/wireless_simulation_plan.md) |
| 环境及迁移 | [环境](reports/environment.json)、[迁移清单](reports/reorganization_manifest.json)、[项目检查](reports/project_check.json) |

已交付P0.2标准装配有22组实体/代理件，4G评估装配有30组；当前BOM为35条分组。B2的新选型、E17遥测、E18检测前端及E19锁存候选及E20新增时序尚未回写整机装配；E21仅独立供电评估，装配数量为0，不能将旧干涉报告当作新选型装配通过。结构投影是实际CAD视图，尚未完成毛绒外观还原。STEP可导入CAD软件；编辑参数使用Python/JSON，STEP不保存参数历史。未安装FreeCAD，因此没有提供虚构的FCStd。

## 本地检查与重建

所有命令从`mochi-body/`运行。CadQuery和经用户同意新增的Schema测试依赖都安装在本目录`.venv/`；不使用Brain的环境。依赖分别锁定在[CAD清单](requirements-cad.lock.txt)与[测试清单](requirements-body-test.lock.txt)。KiCad 10.0.8也已获授权，独立放在`tools/kicad/`，配置/缓存位于`.cache/`；使用和校验见[工具说明](tools/README.md)。这些命令不自动安装软件。

B2本轮全部检查：`.venv/bin/python scripts/run_B2_review.py`。该命令重跑CAD、当前充电宿主机契约、KiCad、资料一致性及阶段门槛；PASS表示审查证据一致。严格冻结命令`.venv/bin/python scripts/audit_B2.py --require-complete`当前应返回2（未满足验收），不能据审查PASS声称B2完成。阶段生成器也会拒绝仅修改状态字段的虚假完成。

```sh
.venv/bin/python scripts/check_environment.py
.venv/bin/python scripts/test_body_host.py
.venv/bin/python -m unittest discover -s firmware/body/tests -p 'test_*.py' -v
.venv/bin/python scripts/test_body_contract.py
XDG_CACHE_HOME="$PWD/.cache" .venv/bin/python scripts/verify_exports.py
XDG_CACHE_HOME="$PWD/.cache" .venv/bin/python scripts/verify_wireless_outputs.py
.venv/bin/python scripts/update_stage_report.py
.venv/bin/python scripts/check_project.py
```

修改参数后重建会覆盖对应输出，先保存旧配置/报告。基础与扩展生成入口：

```sh
XDG_CACHE_HOME="$PWD/.cache" .venv/bin/python cad/build.py
XDG_CACHE_HOME="$PWD/.cache" .venv/bin/python cad/build_wireless.py
.venv/bin/python scripts/analyze_wireless.py
XDG_CACHE_HOME="$PWD/.cache" .venv/bin/python cad/render_review.py
XDG_CACHE_HOME="$PWD/.cache" .venv/bin/python cad/render_wireless.py
.venv/bin/python scripts/create_wireless_review.py
```

完整固件、Wokwi、实际BLE/配网/加密联调仍未实现。热分析含未校准假设，不是实际温升预测；STL仍为概念件。锂电池、充电和整机温升保留专业评审及实物测试，当前没有可生产或已安全的结论。

2026-11-28已把原根目录的Body代码、输出和环境移入本子目录；原始参考图仍在父目录`references/`，通过相对符号链接引用。此前[P0.1/P0.2阶段记录](reports/history/phase_status_P02_legacy.md)作为历史保留，新阶段以验收范围管理，不追溯改写旧报告。

B2.1复现（只使用现有项目环境，不安装软件）：

```sh
.venv/bin/python scripts/analyze_power_B2.py
.venv/bin/python scripts/research_catalog.py
XDG_CACHE_HOME="$PWD/.cache" .venv/bin/python cad/build_component_library_B2.py
MPLCONFIGDIR="$PWD/.cache/matplotlib" .venv/bin/python scripts/write_B2_report.py
.venv/bin/python scripts/verify_B2.py
```

B2.2历史复现（已弃用：存在引脚错误，不可用于硬件）：

```sh
.venv/bin/python scripts/test_power_model.py
.venv/bin/python scripts/check_power_network_B22.py
.venv/bin/python scripts/build_kicad_power_B22.py
.venv/bin/python scripts/run_kicad_power_checks_B22.py
MPLCONFIGDIR="$PWD/.cache/matplotlib" .venv/bin/python scripts/render_power_review_B22.py
.venv/bin/python scripts/write_power_report_B22.py
```

B2.3a复现（当前候选；不是完整电源或安全验收）：

```sh
.venv/bin/python scripts/build_power_network_B23.py
.venv/bin/python scripts/check_power_logic_B23.py
.venv/bin/python scripts/build_kicad_power_B23.py
.venv/bin/python scripts/run_kicad_power_checks_B23.py
.venv/bin/python scripts/write_power_report_B23.py
```

B2.3b复现（静态/事件条件模型，非整机保护验收）：

```sh
.venv/bin/python scripts/build_power_network_B23b.py
.venv/bin/python scripts/check_continuity_B23b.py
.venv/bin/python scripts/build_kicad_power_B23b.py
.venv/bin/python scripts/run_kicad_power_checks_B23b.py
MPLCONFIGDIR="$PWD/.cache/matplotlib" .venv/bin/python scripts/render_continuity_B23b.py
.venv/bin/python scripts/write_power_report_B23b.py
.venv/bin/python scripts/verify_B23b.py
```

B2.4复现：`scripts/build_charge_network_B24.py`、`scripts/test_charge_sequence.py`、`scripts/build_kicad_power_B24.py`、`scripts/run_kicad_power_checks_B24.py`、`scripts/review_charge_B24.py`均使用Body `.venv/bin/python`运行，不自动安装软件。
