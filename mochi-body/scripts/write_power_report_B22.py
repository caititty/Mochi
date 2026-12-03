#!/usr/bin/env python3
"""Publish the scope and open gaps alongside B2.2 generated design evidence."""
from pathlib import Path
import csv
import hashlib
import json

ROOT=Path(__file__).resolve().parents[1]


def main():
    d=json.loads((ROOT/'electronics/power_network_B22.json').read_text())
    check=json.loads((ROOT/'reports/b22/network_checks.json').read_text())
    model=json.loads((ROOT/'reports/b22/power_model_tests.json').read_text())
    native=json.loads((ROOT/'reports/b22/kicad_verification.json').read_text())
    assert native['status']=='CONNECTIVITY_PASS_DESIGN_OPEN'
    assert native['erc_exclusions_empty'] and native['erc_ignored_checks_empty']
    assert native['network_sha256']==hashlib.sha256((ROOT/'electronics/power_network_B22.json').read_bytes()).hexdigest()
    a=check['arithmetic'];out=ROOT/'reports/b22'
    # This is a candidate-instance list, including logical ports, not a released purchase BOM.
    with (out/'candidate_instances.csv').open('w',newline='') as f:
        fields=['ref','part','role','value_ohm','value_F','value_H','source_ids','selection_status','unit_price']
        w=csv.DictWriter(f,fieldnames=fields);w.writeheader()
        for c in d['components']:
            row={k:c.get(k,'') for k in fields};row['source_ids']=';'.join(c['source_ids']);row['unit_price']='';w.writerow(row)
    lines=['# B2.2 电源端子网络与行为验证 · 2026-11-28','',
           '**本轮已交付原生可编辑KiCad电源草案、逐引脚连接核对、实际ERC、条件计算和电源行为参考模型；B2整阶段未验收。** 原理图仍有功能缺口，不构成可照接/可生产电路。已按用户授权在Body的`tools/`内使用KiCad 10.0.8，未安装到系统应用目录；未购买硬件、未改写Brain或原始外观。本轮未执行SPICE或硬件测试。','',
           f'网络包含{check["candidate_components"]}个候选实例（含逻辑接口和未选料无源件）、{check["nets"]}个网络。通过{len(check["checks"])}项网络/算术检查，宿主机参考模型通过{model["checks"]}项断言（含256组局部故障布尔组合）；不能将这些数量当成实体测试或安全覆盖率。','',
           f'KiCad实际导出的网表与声明网络逐引脚一致：{native["components_compared"]}个实例、{native["named_nets_compared"]}个命名网络。原生ERC为**{native["erc_errors"]}个错误、{native["erc_warnings"]}条未关闭警告**，实际退出码{native["native_erc_exit_code"]}。零错误不能代替完整电路验收。','',
           '## 可检查交付','',
           '| 交付 | 文件 |','|---|---|',
           '| 可编辑端子网络、参数及未实现块 | [power_network_B22.json](../electronics/power_network_B22.json) |',
           '| 原生可编辑KiCad工程（根页+4张子页及项目符号库） | [工程](../electronics/kicad_B22/mochi_power_B22.kicad_pro)、[根原理图](../electronics/kicad_B22/mochi_power_B22.kicad_sch)、[生成脚本](../scripts/build_kicad_power_B22.py) |',
           '| 实际原生ERC与网表对比 | [汇总](b22/kicad_verification.json)、[全部ERC](b22/kicad_erc.json)、[执行日志](b22/kicad_execution.json)、[实际网表](../output/electronics/kicad_native/actual_netlist.xml) |',
           '| 原生页面预览（同目录有SVG） | [充电](../output/electronics/kicad_native/mochi_power_B22-Charger%20and%20NTC.png)、[输入](../output/electronics/kicad_native/mochi_power_B22-USB%20CC,%20OVP%20and%20input%20limit.png)、[安全](../output/electronics/kicad_native/mochi_power_B22-Main%20disconnect%20and%20safety%20candidates.png)、[接口](../output/electronics/kicad_native/mochi_power_B22-External%20interfaces%20and%20remaining%20blocks.png) |',
           '| 连接关系XML（非原生原理图） | [B22_connectivity.xml](../output/electronics/B22_connectivity.xml) |',
           '| 分立候选实例清单（未选料和价格留空） | [candidate_instances.csv](b22/candidate_instances.csv) |',
           '| 充电、输入、安全端子图 | [充电PNG](../output/electronics/B22_charger_pins.png)、[输入PNG](../output/electronics/B22_input_pins.png)、[安全PNG](../output/electronics/B22_safety_pins.png)；同目录保留可编辑SVG |',
           '| 网络与条件计算结果 | [network_checks.json](b22/network_checks.json) |',
           '| 电源行为模型与宿主机测试 | [模型](../firmware/body/include/power_supervisor_model.hpp)、[测试](../firmware/body/tests/power_model_checks.cpp)、[结果](b22/power_model_tests.json) |',
           '| 实际运行模型导出的轨迹 | [CSV](b22/power_model_trace.csv)、[PNG](../output/electronics/B22_power_model_trace.png) |',
           '| 新增11项厂家资料 | [清单与哈希](../research/b22/download_manifest.json) |','',
           '所有图示都是设计草案。手工生成的`B22_connectivity.xml`只是连接交换文件；`kicad_native/actual_netlist.xml`才是本轮KiCad实际导出的网表。工程符号保留厂家引脚编号，封装均未发布，不能用于PCB生产。图中的默认态由外围偏置和待实现的许可逻辑共同决定。','',
           '## 原生ERC范围与未关闭项','',
           '没有豁免项，也没有忽略的检查。将KiCad默认忽略的single_global_label、four_way_junction、simulation_model_issue及footprint_filter四类提升为warning后重跑，得到14条警告；默认设置依据见[官方源码](https://github.com/KiCad/kicad-source-mirror/blob/10.0.8/eeschema/erc/erc_settings.cpp)。未人为放宽引脚规则。','',
           '| 网络 | 警告 | 对应缺口 |','|---|---|---|',
           '| CC1_RAW、CC2_RAW、CC1_PROTECTED、CC2_PROTECTED | 每网1条孤立引脚标签+1条单次全局标签，共8条 | CC ESD器件及协调未设计，不能直接跨接消警告 |',
           '| CHASSIS_TBD | 同上，共2条 | 屏蔽壳的EMI/ESD连接未确定 |',
           '| RUN_ARMED | 同上，共2条 | 本地锁存输出尚未接入完整硬件许可逻辑 |',
           '| MAIN_5V | 同上，共2条 | 该电源子工程尚未加入实际主负载及各支路 |','',
           '本轮还修正连接网格和接口编号，补充I2C上拉及本地锁存复位/时钟默认下拉。三处虚拟电源标记明确表示外部USB、电池和GND来源假设，不计入63个候选实例，也不是已实现的故障许可驱动器。它们不验证电源来源、NTC返回节点或实物供电能力。电源子工程的ERC未覆盖显示/舵机/射频等整机连接。','',
           '工具来源、安装包哈希及只读签名核验：[环境记录](b22/kicad_environment.json)；[项目内工具说明](../tools/README.md)。工程之外未安装桌面应用或修改系统签名/信任策略。','',
           '## 本轮发现并修改的问题','',
           '1. **输入限流单点故障的条件预算超限。** 初稿的约1A上游eFuse与下游精密限流开关组合，在下游开关短路后不能保持所采用的保守2A充电比较上限。现改用6.65kΩ的约0.5A上游档，BQ ILIM候选改1kΩ；下游TPS2553保留37.4kΩ档作为另一层限制。原稿在[历史网络](../electronics/history/power_network_B22_initial.json)保留。',
           '2. **升压默认关断偏置错误。** 原厂U3V70F5自带100kΩ上拉，外部同值100kΩ下拉会形成分压。现改1kΩ下拉候选；使能驱动器仍未实现，不能把分压计算当成实际关断测试。原厂依据：[Pololu ENABLE说明](https://www.pololu.com/product/2891)。',
           '3. **开发板USB旁路。** 图检查加入了未隔离DEBUG_VBUS直接到MAIN_5V的负例，能够识别其绕过主开关。当前外露USB-C仅为充电口；不能将ESP开发板USB端口直接作为本电源网络的外供电口。实际维修/编程隔离仍待设计。','',
           '| 条件算术 | 结果 | 含义 |','|---|---:|---|',
           f'| OVP比较器/分压/泄漏角点 | {a["OVLO_divider_corner_V"][0]:.3f}～{a["OVLO_divider_corner_V"][1]:.3f}V | 稳态阈值范围，未含动态过冲或线路寄生 |',
           f'| 原1A档下游开关短路负例 | {a["earlier_1A_coarse_negative_fixture_charge_upper_A"]:.3f}A | 超过保守2A比较上限，负例应被识别 |',
           f'| 改版后下游精密开关短路 | {a["no_precision_switch_single_fault_charge_upper_A"]:.3f}A | 给定电池≥2.75V、主负载全关和理想功率换算下的上界 |',
           f'| 改版后上游eFuse短路 | {a["no_coarse_switch_single_fault_charge_upper_A"]:.3f}A | 同一算术条件下，下游限流仍在；不是失效实测 |',
           f'| 5V输入、板载100k上拉、外加1k下拉 | {a["boost_default_EN_V_nominal_5V_input"]:.3f}V | 名义分压；原外加100k时为2.5V，不能认为已低于0.4V |',
           f'| 运行欠压分压 | {a["UV_RUN_nominal_V"]:.3f}V名义值 | 比较器精度/温度/漏电等角点尚未闭合，非发布阈值 |','',
           '限流表使用手册给定条件；TPS25947表含VIN=12V条件，不能把本轮反比电阻近似推广成3～5V下的保证最大值。单点“短路”只移除一个限流层，没有模拟动态导通、故障注入、充电器控制环及电池脉冲响应，因此未形成单故障安全结论。','',
           '**取舍：充电更慢。** BQ输入ILIM的候选目标约0.355A，不能保证达到原host充电目标0.512A；主控断电时也可能进入输入DPM。实际充满时间、计时器和毛绒温升仍需分析/实测，未承诺充电速度。升压5V±4%的厂家数据也不能直接证明SG90可接受其完整电压范围。','',
           '## USB与本地恢复策略','',
           '- 候选V1仅接受已确认的Type-C 1.5A/3A电流声明；Default/未知、USB-A转换及BC1.2路径暂不开放。TUSB GPIO模式OUT1低才可作为上述声明的候选识别条件；不能仅看OUT2。',
           '- USB插入先停主负载，再等源稳定后才请求充电；运行和关机充电不重叠。拔出USB不自动恢复尾巴动作。',
           '- 本地过温、过流、数据无效/陈旧、时钟回退等立即撤销模型许可。运行恢复需要本地OFF→ON；充电温度/硬件故障恢复需要USB会话复位并重新资格检查。',
           '- 未审查配置全部输出关闭，V1 LTE未装配；手机请求不能设置传感器、USB资格、保护限值或清故障。',
           '- 该模型输出是电源许可，**不代替ControlGate动作限位、持续安全检查或真实硬件否决**；还没有接GPIO/ESP-IDF或BLE/App。','',
           '![运行模型导出的参考轨迹](../output/electronics/B22_power_model_trace.png)','',
           '## 未闭合的硬件故障','',
           '| 情景 | 当前证据 | 硬件仍缺什么 |','|---|---|---|',
           '| NTC断短路/参考节点 | B2.1只有电气候选网络，包内返回节点未确认 | 厂家澄清、实物异常波形、TS与保护地关系 |',
           '| 温度通道掉电、断线或卡高 | 模型可按invalid/硬件故障输入停机 | 真实线束连续性/失电检测、卡高诊断及单点故障分析；不能假设开漏悬空就是健康 |',
           '| 保护动作延迟 | 模型按采样事件更新，参考轨迹无模拟器件延迟 | TMP390采样周期、检测/滤波/开关延迟、测点热滞后及最大切断时间 |',
           '| 电源上电/输入源变化 | 有参考状态语义 | 完整许可、资格延时、充电会话故障锁存、复位与消抖电路；当前只有接口契约 |',
           '| 短路/浪涌/反向供电 | 有条件预算与一个图负例 | 环路稳定、去耦、ESR/布线寄生、具体TVS/CC保护与I2C/调试隔离 |','',
           '网络中的HW_LOGIC、CC_ESD、VBUS_TVS、I2C_ISOLATION、SHIELD_TERMINATION五个块明确标为未实现/未选型。所有相关使能保留默认关闭；当前不构成完整板级原理图。','',
           '## 下一步与阶段状态','',
           '继续B2.3：实现硬件许可/故障锁存、资格延时与信号隔离；选择CC/VBUS保护并完成协调；接入实际主负载和各支路，处置14条ERC警告后复检。与此同时闭合电池资料、准确封装、额定值和动态电源/故障模拟输入。新软件仍须事先取得安装许可；本轮KiCad已获得授权并完成项目内安装。',
           '电池厂家资料冲突、板卡修订与B3的深度/填充/线束问题仍未关闭；B2保持进行中。原整机CAD和既有固件策略测试不计作本轮新增结果。','',
           '复现：','',
           '```sh',
           '.venv/bin/python scripts/test_power_model.py',
           '.venv/bin/python scripts/check_power_network_B22.py',
           '.venv/bin/python scripts/build_kicad_power_B22.py',
           '.venv/bin/python scripts/run_kicad_power_checks_B22.py',
           'MPLCONFIGDIR="$PWD/.cache/matplotlib" .venv/bin/python scripts/render_power_review_B22.py',
           '.venv/bin/python scripts/write_power_report_B22.py',
           '```','']
    if (ROOT/'reports/b22/superseded_by_B23.json').exists():
        lines[2:2]=['**已弃用：B2.3发现本版本U7/U8/U9/U10引脚定义错误及BQ ILIM候选值不受支持。旧ERC/一致性结果不代表引脚正确或可接线；请使用[B2.3审查及勘误](B23_power_design_review.md)。**','']
    (ROOT/'reports/B22_power_design_review.md').write_text('\n'.join(lines))
    # Hash the review evidence together; this is integrity, not design certification.
    paths=[ROOT/'electronics/power_network_B22.json',ROOT/'output/electronics/B22_connectivity.xml',
           ROOT/'reports/b22/network_checks.json',ROOT/'reports/b22/power_model_tests.json',
           ROOT/'reports/b22/power_model_trace.csv',ROOT/'reports/b22/kicad_verification.json',
           ROOT/'reports/b22/kicad_erc.json',ROOT/'output/electronics/kicad_native/actual_netlist.xml',
           ROOT/'reports/b22/kicad_environment.json',ROOT/'electronics/kicad_B22/sym-lib-table',
           ROOT/'firmware/body/include/power_supervisor_model.hpp',ROOT/'firmware/body/tests/power_model_checks.cpp',
           ROOT/'scripts/check_power_network_B22.py',ROOT/'scripts/build_kicad_power_B22.py',
           ROOT/'scripts/run_kicad_power_checks_B22.py']
    paths.extend(ROOT/item['file'] for item in native['native_project_files'])
    manifest={'scope':'B2.2 review evidence integrity only','files':[{'file':str(p.relative_to(ROOT)),
              'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in paths]}
    (out/'evidence_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('B2.2 review report, candidate list and evidence manifest written.')


if __name__=='__main__':main()
