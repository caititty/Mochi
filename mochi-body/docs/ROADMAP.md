# Mochi Body 阶段目标与验收

更新：2026-11-30。来源：[stages.json](../config/stages.json)。更新阶段后运行`scripts/update_stage_report.py`生成本文和[阶段看板](../reports/phase_status.md)。

阶段按交付及验收定义，不按文件数量或Mock运行次数计算进度。只有所有验收项有相应证据，才标为已完成；当前输入不足的阶段可先开展条件分析，依赖闭合后仍须重验。

原始任务映射：元件调研→B1/B2；参数CAD→B1/B3；虚拟装配→B3；散热→B4；固件模拟→B5；外观渲染→B6。B0处理环境和项目组织，B7保留专业与实物验证，X1单独跟踪4G。

B0/B1的“完成”是限定范围的概念交付完成，不把旧报告中的详细设计缺口改成通过。验收项中的链接可能是当前基线或缺口证据；待完成项有文件不代表验收通过。

## B0 工程隔离与开发基线 · 已完成

Body独立存放、运行和验收，明确与Brain及共享原图的边界。

前置验收：无。

| 验收项 | 状态 | 可检查证据 / 当前缺口记录 |
|---|---|---|
| 源文件、环境、缓存及输出已归入mochi-body；原图保持共享引用 | 已有证据 | [reports/reorganization_manifest.json](../reports/reorganization_manifest.json)、[docs/PROJECT_SCOPE.md](../docs/PROJECT_SCOPE.md) |
| 迁移后CAD与Body宿主机测试可独立运行，不借用Brain环境 | 已有证据 | [reports/environment.json](../reports/environment.json)、[reports/body_host_tests.json](../reports/body_host_tests.json)、[reports/body_protocol_tests.json](../reports/body_protocol_tests.json) |
| 建立阶段目标、缺口与验收口径；记录迁移范围和Brain快照差异，不覆盖Brain独立开发 | 已有证据 | [config/stages.json](../config/stages.json)、[reports/project_check.json](../reports/project_check.json) |

## B1 可复现概念样机与接口草案 · 已完成

提供可重建、可检查且显式记录假设的身体概念基线。

前置验收：B0。

| 验收项 | 状态 | 可检查证据 / 当前缺口记录 |
|---|---|---|
| 厂家来源、确认值与假设分开；参数CAD及概念STEP/STL可读取 | 已有证据 | [research/BOM.md](../research/BOM.md)、[config/design.json](../config/design.json)、[cad/build.py](../cad/build.py)、[reports/export_verification.json](../reports/export_verification.json) |
| 几何预检、无线候选及条件电流/续航/热分析有原始结果与限制 | 已有证据 | [reports/geometry_check.md](../reports/geometry_check.md)、[reports/wireless_geometry.json](../reports/wireless_geometry.json)、[reports/wireless_power_thermal.md](../reports/wireless_power_thermal.md) |
| 本地安全/网络策略、分片与Schema草案具备宿主机测试，明确Mock边界 | 已有证据 | [firmware/body/README.md](../firmware/body/README.md)、[reports/body_host_tests.json](../reports/body_host_tests.json)、[reports/body_framing_tests.json](../reports/body_framing_tests.json)、[reports/body_protocol_tests.json](../reports/body_protocol_tests.json)、[docs/wireless_simulation_plan.md](../docs/wireless_simulation_plan.md) |

- 仅概念基线验收；未冻结器件、实际孔位、真实线束或全部固定。
- 107.5mm机芯深度超过90mm内部目标；12/16mm填充情景未通过。
- 策略与条件模型通过不代表完整固件、实际温升或产品安全。

## B2 标准版选型与电源方案冻结 · 当前主阶段

在不采购硬件的前提下，取得足以驱动详细CAD与电源设计的准确器件资料。

前置验收：B1。

| 验收项 | 状态 | 可检查证据 / 当前缺口记录 |
|---|---|---|
| 统一BOM与来源目录已建立，未确认项可追踪 | 已有证据 | [research/BOM.md](../research/BOM.md)、[research/sources.json](../research/sources.json)、[reports/research_findings.md](../reports/research_findings.md)、[reports/B2_selection_review.md](../reports/B2_selection_review.md)、[research/b2/download_manifest.json](../research/b2/download_manifest.json)、[research/b22/download_manifest.json](../research/b22/download_manifest.json)、[research/b23/download_manifest.json](../research/b23/download_manifest.json)、[research/b23b/download_manifest.json](../research/b23b/download_manifest.json)、[research/b2_completion/download_manifest.json](../research/b2_completion/download_manifest.json)、[reports/B2_completion_review.md](../reports/B2_completion_review.md)、[reports/B2_charge_monitor_review.md](../reports/B2_charge_monitor_review.md)、[reports/charge_monitor_B2/checks.json](../reports/charge_monitor_B2/checks.json)、[reports/B2_charge_session_review.md](../reports/B2_charge_session_review.md)、[reports/charge_session_B2/checks.json](../reports/charge_session_B2/checks.json)、[reports/B2_power_integration_review.md](../reports/B2_power_integration_review.md)、[reports/power_integration_B2/checks.json](../reports/power_integration_B2/checks.json)、[electronics/kicad_power_integration_B2/mochi_power_integration_B2.kicad_pro](../electronics/kicad_power_integration_B2/mochi_power_integration_B2.kicad_pro)、[config/B2_current_power.json](../config/B2_current_power.json)、[reports/B2_recovery_review.md](../reports/B2_recovery_review.md)、[reports/recovery_B2/checks.json](../reports/recovery_B2/checks.json)、[electronics/kicad_recovery_B2/mochi_recovery_supply_B2.kicad_pro](../electronics/kicad_recovery_B2/mochi_recovery_supply_B2.kicad_pro)、[config/recovery_B2.json](../config/recovery_B2.json)、[reports/B2_control_domain_review.md](../reports/B2_control_domain_review.md)、[reports/control_domain_B2/checks.json](../reports/control_domain_B2/checks.json)、[electronics/kicad_control_domain_B2/mochi_control_domain_B2.kicad_pro](../electronics/kicad_control_domain_B2/mochi_control_domain_B2.kicad_pro)、[config/control_domain_B2.json](../config/control_domain_B2.json)、[reports/B2_compact_sequencer_review.md](../reports/B2_compact_sequencer_review.md)、[reports/compact_sequencer_B2/checks.json](../reports/compact_sequencer_B2/checks.json)、[electronics/kicad_compact_sequencer_B2/mochi_compact_sequencer_B2.kicad_pro](../electronics/kicad_compact_sequencer_B2/mochi_compact_sequencer_B2.kicad_pro)、[config/compact_sequencer_B2.json](../config/compact_sequencer_B2.json)、[reports/B2_power_system_review.md](../reports/B2_power_system_review.md)、[reports/power_system_B2/checks.json](../reports/power_system_B2/checks.json)、[electronics/kicad_power_system_B2/mochi_power_system_B2.kicad_pro](../electronics/kicad_power_system_B2/mochi_power_system_B2.kicad_pro)、[config/power_system_B2.json](../config/power_system_B2.json)、[reports/B2_power_system_v2_review.md](../reports/B2_power_system_v2_review.md)、[reports/power_system_v2_B2/checks.json](../reports/power_system_v2_B2/checks.json)、[electronics/kicad_power_system_v2_B2/mochi_power_system_v2_B2.kicad_pro](../electronics/kicad_power_system_v2_B2/mochi_power_system_v2_B2.kicad_pro)、[config/power_system_v2_B2.json](../config/power_system_v2_B2.json) |
| 5000mAh组包的准确型号、PCM/NTC、尺寸、最大电流和保护资料闭合 | 待完成 | [reports/power_risks.md](../reports/power_risks.md)、[config/power_B2.json](../config/power_B2.json)、[docs/B2_supplier_questions.md](../docs/B2_supplier_questions.md)、[research/b2_completion/battery_candidates.json](../research/b2_completion/battery_candidates.json) |
| 充电、升压、检测及USB-C电路明确型号、额定值、功率路径和故障保护，形成可评审原理图 | 待完成 | [electronics/wireless_power_plan.md](../electronics/wireless_power_plan.md)、[electronics/power_architecture_B2.md](../electronics/power_architecture_B2.md)、[reports/b2/power_screening.json](../reports/b2/power_screening.json)、[electronics/power_network_B22.json](../electronics/power_network_B22.json)、[reports/B22_power_design_review.md](../reports/B22_power_design_review.md)、[reports/b22/network_checks.json](../reports/b22/network_checks.json)、[reports/b22/power_model_tests.json](../reports/b22/power_model_tests.json)、[electronics/kicad_B22/mochi_power_B22.kicad_sch](../electronics/kicad_B22/mochi_power_B22.kicad_sch)、[reports/b22/kicad_verification.json](../reports/b22/kicad_verification.json)、[reports/b22/kicad_erc.json](../reports/b22/kicad_erc.json)、[electronics/power_network_B23.json](../electronics/power_network_B23.json)、[electronics/kicad_B23/mochi_power_B23.kicad_sch](../electronics/kicad_B23/mochi_power_B23.kicad_sch)、[research/b23/pin_audit.json](../research/b23/pin_audit.json)、[reports/B23_power_design_review.md](../reports/B23_power_design_review.md)、[reports/b23/logic_checks.json](../reports/b23/logic_checks.json)、[reports/b23/kicad_verification.json](../reports/b23/kicad_verification.json)、[electronics/power_network_B23b.json](../electronics/power_network_B23b.json)、[electronics/kicad_B23b/mochi_power_B23b.kicad_sch](../electronics/kicad_B23b/mochi_power_B23b.kicad_sch)、[research/b23b/pin_audit.json](../research/b23b/pin_audit.json)、[reports/B23b_continuity_review.md](../reports/B23b_continuity_review.md)、[reports/b23b/continuity_checks.json](../reports/b23b/continuity_checks.json)、[reports/b23b/kicad_verification.json](../reports/b23b/kicad_verification.json)、[electronics/power_network_B24.json](../electronics/power_network_B24.json)、[electronics/kicad_B24/mochi_power_B24.kicad_sch](../electronics/kicad_B24/mochi_power_B24.kicad_sch)、[reports/B24_charge_review.md](../reports/B24_charge_review.md)、[reports/b24/charge_tests.json](../reports/b24/charge_tests.json)、[reports/B2_charge_monitor_review.md](../reports/B2_charge_monitor_review.md)、[reports/charge_monitor_B2/checks.json](../reports/charge_monitor_B2/checks.json)、[reports/B2_charge_session_review.md](../reports/B2_charge_session_review.md)、[reports/charge_session_B2/checks.json](../reports/charge_session_B2/checks.json)、[reports/B2_power_integration_review.md](../reports/B2_power_integration_review.md)、[reports/power_integration_B2/checks.json](../reports/power_integration_B2/checks.json)、[electronics/kicad_power_integration_B2/mochi_power_integration_B2.kicad_pro](../electronics/kicad_power_integration_B2/mochi_power_integration_B2.kicad_pro)、[config/B2_current_power.json](../config/B2_current_power.json)、[reports/B2_recovery_review.md](../reports/B2_recovery_review.md)、[reports/recovery_B2/checks.json](../reports/recovery_B2/checks.json)、[electronics/kicad_recovery_B2/mochi_recovery_supply_B2.kicad_pro](../electronics/kicad_recovery_B2/mochi_recovery_supply_B2.kicad_pro)、[config/recovery_B2.json](../config/recovery_B2.json)、[reports/B2_control_domain_review.md](../reports/B2_control_domain_review.md)、[reports/control_domain_B2/checks.json](../reports/control_domain_B2/checks.json)、[electronics/kicad_control_domain_B2/mochi_control_domain_B2.kicad_pro](../electronics/kicad_control_domain_B2/mochi_control_domain_B2.kicad_pro)、[config/control_domain_B2.json](../config/control_domain_B2.json)、[reports/B2_compact_sequencer_review.md](../reports/B2_compact_sequencer_review.md)、[reports/compact_sequencer_B2/checks.json](../reports/compact_sequencer_B2/checks.json)、[electronics/kicad_compact_sequencer_B2/mochi_compact_sequencer_B2.kicad_pro](../electronics/kicad_compact_sequencer_B2/mochi_compact_sequencer_B2.kicad_pro)、[config/compact_sequencer_B2.json](../config/compact_sequencer_B2.json)、[reports/B2_power_system_review.md](../reports/B2_power_system_review.md)、[reports/power_system_B2/checks.json](../reports/power_system_B2/checks.json)、[electronics/kicad_power_system_B2/mochi_power_system_B2.kicad_pro](../electronics/kicad_power_system_B2/mochi_power_system_B2.kicad_pro)、[config/power_system_B2.json](../config/power_system_B2.json)、[reports/B2_power_system_v2_review.md](../reports/B2_power_system_v2_review.md)、[reports/power_system_v2_B2/checks.json](../reports/power_system_v2_B2/checks.json)、[electronics/kicad_power_system_v2_B2/mochi_power_system_v2_B2.kicad_pro](../electronics/kicad_power_system_v2_B2/mochi_power_system_v2_B2.kicad_pro)、[config/power_system_v2_B2.json](../config/power_system_v2_B2.json) |
| 精确板型、孔位、接口、线束尺寸及采购/询价入口闭合；未知价格不填造数 | 待完成 | [research/bom.json](../research/bom.json)、[research/b2/component_library.json](../research/b2/component_library.json)、[reports/b2/component_library_verification.json](../reports/b2/component_library_verification.json)、[reports/b2_completion/component_verification.json](../reports/b2_completion/component_verification.json) |

## B3 详细机械与虚拟装配闭合 · 部分完成

保持原外观和尺寸，让真实选型件具有完整固定、走线和可维护的装配路径。

前置验收：B2。

| 验收项 | 状态 | 可检查证据 / 当前缺口记录 |
|---|---|---|
| 概念装配、代理件、静态/活动范围及通道预检已有基线 | 已有证据 | [reports/geometry_check.json](../reports/geometry_check.json)、[docs/assembly_concept.md](../docs/assembly_concept.md)、[output/cad/mochi_assembly_P01.step](../output/cad/mochi_assembly_P01.step) |
| 闭合107.5mm深度与90mm目标的差异，验证选定填充厚度及最坏公差；不能擅自扩大外观 | 待完成 | [reports/geometry_check.md](../reports/geometry_check.md)、[reports/core_depth_diagnosis.md](../reports/core_depth_diagnosis.md)、[reports/core_depth/diagnosis.json](../reports/core_depth/diagnosis.json)、[reports/B3_core_depth_review.md](../reports/B3_core_depth_review.md)、[reports/core_depth_B3/checks.json](../reports/core_depth_B3/checks.json)、[config/core_depth_B3.json](../config/core_depth_B3.json)、[output/cad/core_depth_B3/mochi_core_depth_B3_CD1.step](../output/cad/core_depth_B3/mochi_core_depth_B3_CD1.step) |
| 真实接口/孔位、全部紧固承力、舵盘/线束弯曲、USB定位、天线净空与拆装路径完成并复检 | 待完成 | [docs/modeling.md](../docs/modeling.md)、[reports/wireless_geometry.json](../reports/wireless_geometry.json)、[reports/B3_mechanical_detail_review.md](../reports/B3_mechanical_detail_review.md)、[reports/mechanical_detail_B3/checks.json](../reports/mechanical_detail_B3/checks.json)、[output/cad/core_depth_B3_MD1/mochi_core_B3_MD1.step](../output/cad/core_depth_B3_MD1/mochi_core_B3_MD1.step)、[reports/B3_rrc1130_mechanical_review.md](../reports/B3_rrc1130_mechanical_review.md)、[reports/mechanical_detail_B3/rrc1130_checks.json](../reports/mechanical_detail_B3/rrc1130_checks.json)、[output/cad/core_rrc1130_B3_MD2/mochi_core_rrc1130_B3_MD2.step](../output/cad/core_rrc1130_B3_MD2/mochi_core_rrc1130_B3_MD2.step) |
| 详细版参数源、装配STEP及打印件STL与报告一一对应，检查通过且无未处置机械阻断项 | 待完成 | [reports/export_verification.json](../reports/export_verification.json) |

## B4 供电与散热虚拟验证 · 部分完成

使用有来源的输入及不确定性范围，找出电池、电源与毛绒隔热的设计风险。

前置验收：B2、B3。

| 验收项 | 状态 | 可检查证据 / 当前缺口记录 |
|---|---|---|
| 峰值电流、续航及集总热敏感性脚本可运行，负载/热阻假设明确标记 | 已有证据 | [config/wireless_analysis.json](../config/wireless_analysis.json)、[scripts/analyze_wireless.py](../scripts/analyze_wireless.py)、[reports/wireless_power_thermal.md](../reports/wireless_power_thermal.md) |
| 输入更新为所选器件/材料的可信范围，包含电池内阻、效率、线阻与同时峰值的最坏组合 | 待完成 | [reports/power_risks.md](../reports/power_risks.md)、[config/power_thermal_B4.json](../config/power_thermal_B4.json)、[reports/B4_power_thermal_review.md](../reports/B4_power_thermal_review.md)、[reports/power_thermal_B4/peak_sag_matrix.csv](../reports/power_thermal_B4/peak_sag_matrix.csv) |
| 25/30/35℃ × 待机/语音/关机充电 × 封闭/自然通风及堵塞退化，完成稳态/瞬态分析和风险处置 | 待完成 | [reports/wireless_power_thermal.md](../reports/wireless_power_thermal.md)、[reports/B4_power_thermal_review.md](../reports/B4_power_thermal_review.md)、[reports/power_thermal_B4/steady_thermal_matrix.csv](../reports/power_thermal_B4/steady_thermal_matrix.csv)、[reports/power_thermal_B4/fault_thermal_matrix.csv](../reports/power_thermal_B4/fault_thermal_matrix.csv) |
| 按所选电池/器件限制评估裕量，保留专业评审及实测项，不能以条件模型签发安全结论 | 待完成 | [reports/power_risks.md](../reports/power_risks.md)、[reports/B4_power_thermal_review.md](../reports/B4_power_thermal_review.md)、[reports/power_thermal_B4/checks.json](../reports/power_thermal_B4/checks.json) |

## B5 Body固件与模拟闭环 · 部分完成

建立可编译的身体固件与可复现模拟，让远程意图始终服从本地安全状态。

前置验收：B2。

| 验收项 | 状态 | 可检查证据 / 当前缺口记录 |
|---|---|---|
| NetworkManager、ControlGate、BLE分片及管理Schema的宿主机测试通过 | 已有证据 | [reports/body_host_tests.json](../reports/body_host_tests.json)、[reports/body_framing_tests.json](../reports/body_framing_tests.json)、[reports/body_protocol_tests.json](../reports/body_protocol_tests.json)、[firmware/body/tests/test_ble_framing.py](../firmware/body/tests/test_ble_framing.py) |
| ESP-IDF应用真实构建；显示/触摸/舵机/音频/传感适配、状态机及安全停机具备测试证据 | 待完成 | [firmware/body/README.md](../firmware/body/README.md)、[firmware/body/include/peripheral_hal.hpp](../firmware/body/include/peripheral_hal.hpp)、[firmware/body/include/body_state_machine.hpp](../firmware/body/include/body_state_machine.hpp)、[firmware/esp32s3_app/CMakeLists.txt](../firmware/esp32s3_app/CMakeLists.txt)、[firmware/esp32s3_app/main/main.cpp](../firmware/esp32s3_app/main/main.cpp)、[firmware/esp32s3_app/main/esp_peripherals.hpp](../firmware/esp32s3_app/main/esp_peripherals.hpp)、[reports/B5_firmware_core_review.md](../reports/B5_firmware_core_review.md)、[reports/B5_esp32s3_target_review.md](../reports/B5_esp32s3_target_review.md)、[reports/body_firmware_B5/checks.json](../reports/body_firmware_B5/checks.json)、[reports/body_firmware_B5/esp32s3_build_checks.json](../reports/body_firmware_B5/esp32s3_build_checks.json) |
| Wi-Fi配网/重连/WSS、BLE发现绑定/GATT及鉴权接口实现；不支持的射频/加密边界明确分列 | 待完成 | [docs/BLE_interface.md](../docs/BLE_interface.md)、[docs/wireless_architecture.md](../docs/wireless_architecture.md)、[docs/BRAIN_HANDOFF.md](../docs/BRAIN_HANDOFF.md)、[docs/body_brain_bridge.md](../docs/body_brain_bridge.md)、[reports/brain_handoff_check.json](../reports/brain_handoff_check.json)、[docs/BODY_TO_BRAIN_REPLY_073.md](../docs/BODY_TO_BRAIN_REPLY_073.md)、[reports/native_host/with_tls.json](../reports/native_host/with_tls.json)、[protocol/body/host-hello.example.json](../protocol/body/host-hello.example.json)、[protocol/brain_073_reference/manifest.json](../protocol/brain_073_reference/manifest.json)、[reports/B5_native_host_review.md](../reports/B5_native_host_review.md)、[firmware/esp32s3_app/main/esp_wireless.hpp](../firmware/esp32s3_app/main/esp_wireless.hpp)、[firmware/esp32s3_app/main/ble_framing_codec.hpp](../firmware/esp32s3_app/main/ble_framing_codec.hpp)、[firmware/esp32s3_app/main/esp_brain_wss.hpp](../firmware/esp32s3_app/main/esp_brain_wss.hpp)、[reports/B5_esp32s3_target_review.md](../reports/B5_esp32s3_target_review.md)、[reports/B5_body_brain_joint_review.md](../reports/B5_body_brain_joint_review.md)、[reports/native_host/joint_brain_080.json](../reports/native_host/joint_brain_080.json) |
| 提交并运行Wokwi工程，测试动画/舵机/触摸/故障与离线；Body夹具契约闭环及Brain版本适配有独立结果 | 待完成 | [docs/wireless_simulation_plan.md](../docs/wireless_simulation_plan.md)、[docs/body_brain_bridge.md](../docs/body_brain_bridge.md)、[docs/BRAIN_HANDOFF.md](../docs/BRAIN_HANDOFF.md)、[reports/brain_handoff_check.json](../reports/brain_handoff_check.json)、[docs/BODY_TO_BRAIN_REPLY_073.md](../docs/BODY_TO_BRAIN_REPLY_073.md)、[reports/native_host/with_tls.json](../reports/native_host/with_tls.json)、[protocol/body/host-hello.example.json](../protocol/body/host-hello.example.json)、[protocol/brain_073_reference/manifest.json](../protocol/brain_073_reference/manifest.json)、[reports/B5_native_host_review.md](../reports/B5_native_host_review.md)、[reports/B5_body_brain_joint_review.md](../reports/B5_body_brain_joint_review.md)、[reports/native_host/joint_brain_080.json](../reports/native_host/joint_brain_080.json)、[firmware/wokwi/wokwi.toml](../firmware/wokwi/wokwi.toml)、[firmware/wokwi/diagram.json](../firmware/wokwi/diagram.json)、[firmware/wokwi/scenario.yaml](../firmware/wokwi/scenario.yaml)、[firmware/wokwi/README.md](../firmware/wokwi/README.md)、[reports/body_firmware_B5/esp32s3_build_checks.json](../reports/body_firmware_B5/esp32s3_build_checks.json)、[reports/body_firmware_B5/wokwi_run.log](../reports/body_firmware_B5/wokwi_run.log) |

## B6 原始外观还原与虚拟样机交付 · 部分完成

严格还原原始奶油团子小狗外观，形成完整可复现的虚拟交付包。

前置验收：B3、B4、B5。

| 验收项 | 状态 | 可检查证据 / 当前缺口记录 |
|---|---|---|
| 对照原始参考图建立毛绒、垂耳、薄荷蝴蝶结、黑面罩和紫色眼睛的可编辑外观模型 | 待完成 | [references/01_Original_Multiangle.png](../references/01_Original_Multiangle.png)、[references/02_Original_Six_Views_and_Expressions.png](../references/02_Original_Six_Views_and_Expressions.png)、[config/appearance_B6.json](../config/appearance_B6.json)、[cad/build_appearance_B6.py](../cad/build_appearance_B6.py)、[output/cad/appearance_B6/mochi_appearance_B6_AP1.step](../output/cad/appearance_B6/mochi_appearance_B6_AP1.step)、[reports/appearance_B6/checks.json](../reports/appearance_B6/checks.json) |
| 输出正/侧/背/顶/底、剖视及爆炸图，并与内部结构一致；工程投影不冒充外观渲染 | 待完成 | [output/appearance_B6/contact_sheet_7views.png](../output/appearance_B6/contact_sheet_7views.png)、[output/appearance_B6/01_front.png](../output/appearance_B6/01_front.png)、[output/appearance_B6/06_cutaway_with_B3_MD1.png](../output/appearance_B6/06_cutaway_with_B3_MD1.png)、[output/appearance_B6/07_exploded_with_B3_MD1.png](../output/appearance_B6/07_exploded_with_B3_MD1.png) |
| 标准版交付包含最终BOM、源文件、STEP/STL、固件模拟、装配及检查报告，清单校验与重建说明完整 | 待完成 | [reports/B6_virtual_delivery_review.md](../reports/B6_virtual_delivery_review.md)、[output/VIRTUAL_DELIVERY_PACKAGE.html](../output/VIRTUAL_DELIVERY_PACKAGE.html)、[reports/delivery_package_B6/manifest.json](../reports/delivery_package_B6/manifest.json) |

## B7 后续专业评审与实体测试 · 后续另行开展

后续另行授权硬件采购后，完成专业电池/充电评审、实测温升与机电耐久验证。

前置验收：B6。

| 验收项 | 状态 | 可检查证据 / 当前缺口记录 |
|---|---|---|
| 专业电池、电源与充电安全评审和硬件异常保护测试 | 后续实测 | [reports/power_risks.md](../reports/power_risks.md) |
| 环境温升/充电/堵塞、峰值供电、射频/天线、机构动作/耐久及拆装实测 | 后续实测 | [docs/wireless_simulation_plan.md](../docs/wireless_simulation_plan.md) |

## X1 4G扩展预留与可行性闭合 · 部分完成

V1不安装4G；独立验证未来扩展能否保持原尺寸、供电与散热预算。

前置验收：B2、B3、B4。

| 验收项 | 状态 | 可检查证据 / 当前缺口记录 |
|---|---|---|
| 两版CAD、三载板候选、SIM/天线/拆卸预算及独立电源/UART方案已建立 | 已有证据 | [config/wireless.json](../config/wireless.json)、[output/cad/wireless/mochi_wifi_ble_P02.step](../output/cad/wireless/mochi_wifi_ble_P02.step)、[output/cad/wireless/mochi_4g_expansion_eval_P02.step](../output/cad/wireless/mochi_4g_expansion_eval_P02.step)、[reports/4g_feasibility.md](../reports/4g_feasibility.md) |
| 最终模块频段/运营商、载板/SIM/天线/接头/电源件准确选型并重新进行几何及电热分析 | 待完成 | [reports/4g_feasibility.md](../reports/4g_feasibility.md)、[electronics/wireless_power_plan.md](../electronics/wireless_power_plan.md) |
| 得出带限制的扩展结论；不满足时给出原尺寸内候选修改方案，不擅自扩大身体 | 待完成 | [reports/4g_feasibility.md](../reports/4g_feasibility.md) |

- 当前前部布局只是预算代理体下的几何候选；不等于实际天线、供电或热验证通过。
- 本阶段是虚拟可行性；真实网络/RF与峰值电流测试仍在B7。

## 缺口清单及关闭条件

| 编号 | 阶段 | 优先级 | 工作项 | 验收时如何关闭 |
|---|---|---|---|---|
| BODY-001 | B2 | P0 | 闭合LP954896电池版本及NTC/PCM疑点 | 准确SKU、供应商图纸、NTC曲线/公差、保护额定值与尺寸均有来源，不能用无NTC替代。 |
| BODY-002 | B2 | P0 | 冻结充电/升压/USB-C及硬件保护方案 | 准确厂家引脚/功率路径与额定值闭合；完成充电资格、硬件许可、线束/传感失效诊断及保护隔离；全部候选故障整改后复检，并标明待专业评审。 |
| BODY-003 | B2 | P0 | 匹配板卡修订、接口和准确订货选项 | 逐件尺寸、孔位、排针/插头、线缆及最大功耗有图纸来源；替换CAD占位值。 |
| BODY-004 | B3 | P0 | 解决机芯深度及填充层冲突 | 在原始外观尺寸约束内达到声明的内部目标；若90mm目标需调整，先提交候选布局及填充/热影响，不自行视作通过。 |
| BODY-005 | B3 | P1 | 完成固定、线束、公差与拆装路径 | 全部实体件有承力/紧固路径，真实线束与工具空间可用，舵机全范围/USB/天线/机芯拆出逐项复检。 |
| BODY-006 | B4 | P1 | 补全可信供电与热输入 | 所选器件功耗/效率、电池内阻、材料/填充导热、接触与通风边界有来源或清晰上下界。 |
| BODY-007 | B4 | P1 | 完成规定工况与故障电热分析 | 覆盖三环境/三状态/两结构及通风退化、同时峰值和瞬态，风险整改后重算；不伪造实测结论。 |
| BODY-008 | B5 | P1 | 建立实际ESP-IDF应用及外设适配 | 工具链安装先获授权；目标固件构建成功，显示/动作/输入/音频/传感器状态机与持续安全停机可测试。 |
| BODY-009 | B5 | P1 | 实现网络管理和BLE管理接口 | 配网、绑定、鉴权、重连、离线与控制拒绝路径有代码和分层测试；无线/手机实测另列B7。 |
| BODY-010 | B5 | P1 | 建立并运行Wokwi工程 | 包含工程配置和运行日志，动画/舵机/触摸/故障情景可复现，所有不支持外设明确Mock。 |
| BODY-011 | B6 | P2 | 按原图重建毛绒外观 | 可编辑外观源与七类视图齐全，奶油/焦糖/薄荷/紫色眼睛等风格符合原图。 |
| BODY-012 | B6 | P2 | 收拢完整虚拟交付包 | B2至B5验收完成，文件清单、版本/哈希、重建命令、装配和全部剩余实测项一致。 |
| BODY-013 | X1 | P1 | 闭合4G扩展真实件与电热/RF预算 | 实际SKU/运营商/载板/天线和独立支路明确；重新比较空间/峰值/续航/温升并给出条件可行或修改方案。 |
| BODY-014 | B5 | P1 | 冻结Body与Brain消息边界并建立Body夹具 | 版本映射/错误语义与动作状态有Body独立验证；如后续联合测试，单列版本和结果，不混用两边评测。 |
| BODY-015 | B7 | later | 专业评审和实物验证 | 后续获采购授权后另行实施；在此之前不能声称可生产、已安全或实际续航/温升达标。 |

当前不购买硬件。B7不属于当前纯虚拟开发的完成门槛，但在产品安全、实体使用或生产结论前必须另行完成。4G V1不装配；任何扩展约束不满足时先给出问题及候选修改方案，不能直接扩大身体。
