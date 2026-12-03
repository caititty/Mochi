#!/usr/bin/env python3
"""Review delivery for the real-pin, disconnected observation front end."""
import hashlib
import html
import json
import os
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def main():
    report_dir=ROOT/'reports/charge_monitor_B2'
    result=json.loads((report_dir/'checks.json').read_text())
    cfg=json.loads((ROOT/'config/charge_monitor_B2.json').read_text())
    ranges=json.loads((report_dir/'threshold_bounds.json').read_text())['channels']
    assert result['status']=='CHECKS_PASS_DESIGN_OPEN'
    # Use the already available desktop runtime. Never download/install tools.
    runtime=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node'
    node=runtime/'bin/node'
    if node.is_file():
        env=os.environ.copy();env['NODE_PATH']=str(runtime/'node_modules')
        subprocess.run([str(node),str(ROOT/'scripts/render_kicad_previews_B22.cjs'),
                        str(ROOT/'output/electronics/charge_monitor_B2')],cwd=ROOT,env=env,check=True,capture_output=True,text=True,timeout=120)
    n=result['native']
    lines=['# B2关机充电检测前端 · CM1 · 2026-11-29','',
           '**已交付真实引脚的候选检测子电路；未接通充电许可，B2仍未验收。** 这次实现的是独立硬件观察信号，主电源的会话锁存、完整时序和故障隔离仍待实现。','',
           '## 实际新增设计','',
           '- 电池保护输出VBAT_PROT为5个IC供电，声明分析范围3.0～4.2V；不依赖ESP32运行。没有把一个宿主机状态机当成独立控制电路。',
           '- 4个TLV6700DDCR：原始USB电压窗口、保护后电压窗口、充电输入电压窗口，以及USB控制电源/CC电流资格组合检测。',
           '- TPS3808G30DBVR：以源静态资格接MR，CT经100k接电池域，形成180/300/420ms最小/典型/最大资格延时。不是精确300ms定时器。',
           '- 32个候选/契约实例中：5个IC、21个阻值候选、5个电容候选、1个逻辑边界符号。JCM1没有实际连接器型号，不代表新增独立载板或已选物理接头。',
           '- DDC与DBV封装的引脚图和表已核对。独立引脚审计文件不由电路生成器重写。','',
           '## 检查结果与反例','',
           f'原生KiCad {n["version"]}检查：{n["instances"]}个实例、{n["named_nets"]}个命名网络逐引脚一致，ERC为{n["erc_errors"]}错误/{n["erc_warnings"]}警告；没有排除或忽略的规则。默认被忽略的4类检查已显式启用。','',
           f'{len(result["checks"])}项结构/参数/模型条件检查通过。对17个分压/外部上拉电阻的开短路，在7个输入场景下检查{result["resistor_fault_cases"]}组条件直流场景，找到**{result["false_valid_counterexample_cases"]}组异常输入伪正常观察输出**。这是未覆盖故障，不是保护通过数量；也不是完整电路已经发生危险充电的仿真结果。','',
           '| 输入场景 | 元件故障 | 伪正常观察输出 |','|---|---|---|']
    for r in result['counterexamples']:
        lines.append(f'| {r["scenario"]} | {r["ref"]} {r["fault"]} | {r["false_valid_observations"]} |')
    lines += ['','完整场景见[resistor_faults.csv](charge_monitor_B2/resistor_faults.csv)。电阻开路以1e18Ω、短路以1e-6Ω做直流极限近似；不等同真实失效阻抗。仅分析分压/外部上拉故障，未声称覆盖输出上拉、芯片失电、卡正常、焊接、替代回流或多重故障。','',
              '## 条件阈值与接口负载','',
              '| 监测通道 | 上升阈值范围/V | 下降阈值范围/V |','|---|---:|---:|']
    for r in ranges:
        fmt=lambda v:f'{v[0]:.3f}～{v[1]:.3f}'
        lines.append(f'| {r["name"]} | {fmt(r["rising_input_V"])} | {fmt(r["falling_input_V"])} |')
    lines += ['','上表是电阻±0.1%、比较器参考上下界和条件输入偏置扫值的计算，保留迟滞。不是硬件实测或SPICE结果。UV通道上升用于恢复、下降用于失压；OV通道上升用于过压、下降用于恢复。参考与偏置规格的测试条件见配置，不能将某些测试点的电流上界当成所有工作点的额外厂家保证。','',
              f'CC_OUT1低电平经分压后的条件最高约{result["source_low_sense_range_V"][1]:.3f}V；默认/未连接高电平在已声明±20µA漏电压力扫值下，条件最低约{result["source_high_sense_range_V"][0]:.3f}V。此处高态计算包含原主板R18=10k的加载；没有再次安装一只R18。',
              f'CC低态上拉负载保守上界约{result["cc_sink_upper_bound_A"]*1000:.3f}mA；MR高态按4个开漏漏电和外部1µA负载假设，最低约{result["mr_high_conditional_min_V"]:.3f}V。后续实际控制器负载必须重新核对。','',
              f'新增分压会将OUT1本身的高电平加载到条件约{result["loaded_cc_out1_high_range_V"][0]:.3f}～{result["loaded_cc_out1_high_range_V"][1]:.3f}V，不能继续假设它是3.3V数字高态。本子电路通过模拟阈值读取，未把它直接接到ESP32数字输入；若增加其他负载或改成I2C模式，必须重新设计。','',
              '## 与主电源的真实关系','',
              '本子电路与[B2.4主电源](../electronics/kicad_B24/mochi_power_B24.kicad_pro)尚未合并。输入网络名称已对应原始VBUS、保护后VBUS、CHG_IN、VBAT_PROT、VUSB_3V3和CC_OUT1_N，属于后续可以接入的候选前端。当前没有给INPUT_ALLOW_HW、CHARGE_PATH_ALLOW_HW、CHARGE_CE_ALLOW_HW添加驱动；原候选的默认禁止态保留。',
              '', '检测正常后可再次资格延时，这只是观察信号恢复。它**没有**实现异常锁存到实际拔出，也没有处理1.5A与3A之间变化的会话锁存；因此不允许将CM_SOURCE_QUALIFIED直接接到任一使能。延时轨迹为理想事件模型，没有承诺实际传播、噪声、欠压和上电毛刺的最大截止时间。','',
              '## 本轮范围外及下一项关闭条件','',
              '1. 把检测前端合入主电源，并实现具有真实驱动的独立会话锁存、三路使能/超时和实际拔出复位。不能直接将观察输出当作许可。',
              '   当前TUSB320由USB域供电，VBUS掉压时CC观察可能一并失效；VBUS低不能单独证明线缆真正拔出。必须为B2.4的拔出恢复契约落实可验证的检测依据，不能把供电掉压/恢复当作已证明的物理拔插。',
              '2. 处置本次13个条件反例及IC输出卡正常/失电等故障，明确采用诊断、冗余、独立保护或评审接受的处置依据。',
              '3. 3.0V以下、PCM断开及低电池恢复充电仍未资格化；独立控制的供电恢复路径须与准确组包资料共同设计。',
              '4. 精确无源MPN/封装、PCB、ESD/TVS/屏蔽、主负载分支、传感故障、I2C隔离及充电IC行为继续开放。',
              '5. 新增元件尚未进入整机CAD或电热模型，不能假设有空间、天线净空和散热裕量。没有扩大外观，也没有安装4G。',
              '6. 电池/充电专业评审、温升、动态异常和实物测试仍在B7保留；不购买硬件、不标记可生产或安全。','',
              '## 文件和复现','',
              '- [可编辑KiCad工程](../electronics/kicad_charge_monitor_B2/mochi_charge_monitor_B2.kicad_pro) · [网络JSON](../electronics/charge_monitor_B2.json) · [参数](../config/charge_monitor_B2.json)',
              '- [与B2.4充电契约的接口边界](../docs/charge_monitor_interface_B2.md)：输出是VBAT域，不能直接当3.3V GPIO；未提供的等级/拔出/健康/新鲜度字段不得伪装为正常。',
              '- [原理图预览](../output/B2_CHARGE_MONITOR_REVIEW.html) · [检查JSON](charge_monitor_B2/checks.json) · [引脚来源审计](../research/charge_monitor_B2/pin_audit.json)',
              '- [阈值计算](charge_monitor_B2/threshold_bounds.json) · [资格延时轨迹](charge_monitor_B2/qualification_trace.csv) · [BOM](../research/BOM.md)',
              '', '从Body目录依次运行：','', '```sh',
              '.venv/bin/python scripts/build_charge_monitor_B2.py',
              '.venv/bin/python scripts/build_kicad_charge_monitor_B2.py',
              '.venv/bin/python scripts/check_charge_monitor_B2.py',
              '.venv/bin/python scripts/write_charge_monitor_report_B2.py',
              '```','',
              '全部使用现有已授权工具，未安装新软件。审查结果CHECKS_PASS_DESIGN_OPEN表示所声明的检查通过，不能作为整机保护完成或B2完成。','']
    report=ROOT/'reports/B2_charge_monitor_review.md';report.write_text('\n'.join(lines))
    target=ROOT/'output/electronics/charge_monitor_B2'
    figures=[]
    for svg in sorted(target.glob('*.svg')):
        png=svg.with_suffix('.png');preview=png if png.is_file() else svg
        figures.append(f'<figure><a href="electronics/charge_monitor_B2/{html.escape(svg.name)}"><img src="electronics/charge_monitor_B2/{html.escape(preview.name)}" alt="{html.escape(svg.stem)}"></a><figcaption>{html.escape(svg.stem)}</figcaption></figure>')
    page=ROOT/'output/B2_CHARGE_MONITOR_REVIEW.html'
    page.write_text('''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Mochi Body关机充电检测前端</title><style>body{font:16px/1.7 system-ui;background:#f8f5ee;color:#253441;max-width:1400px;margin:30px auto;padding:24px}.note{background:#ffe9c3;padding:20px;border-radius:12px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:20px}figure{margin:0;background:white;padding:10px}img{width:100%}a{color:#12646a}h1{font-size:30px}</style><h1>Mochi Body · 关机充电检测前端 CM1</h1><p class="note"><b>候选子电路，未接充电使能，B2未验收。</b> 5个IC，7页原理图，原生ERC 0错误/0警告。238组条件电阻故障场景中发现13组伪正常观察输出，不构成保护通过。</p><p><a href="../reports/B2_charge_monitor_review.md">完整报告与反例</a> · <a href="../electronics/kicad_charge_monitor_B2/mochi_charge_monitor_B2.kicad_pro">可编辑工程</a> · <a href="../reports/charge_monitor_B2/resistor_faults.csv">全部故障场景</a> · <a href="B2_REVIEW.html">B2完整审计</a></p><main>'''+''.join(figures)+'</main><p>独立观察信号没有会话锁存，不能直接驱动充电许可。电池低压恢复、动态、PCB与空间/温升均未验收。</p></html>')
    paths=[cfgpath for cfgpath in [ROOT/'config/charge_monitor_B2.json',ROOT/'electronics/charge_monitor_B2.json',
           ROOT/'research/charge_monitor_B2/pin_audit.json',ROOT/'research/charge_monitor_B2/download_manifest.json',
           ROOT/'research/charge_monitor_B2/bom_overrides.json',ROOT/'electronics/power_network_B24.json',
           ROOT/'scripts/build_charge_monitor_B2.py',ROOT/'scripts/build_kicad_charge_monitor_B2.py',
           ROOT/'scripts/check_charge_monitor_B2.py',ROOT/'scripts/write_charge_monitor_report_B2.py',
           ROOT/'scripts/build_kicad_power_B22.py',ROOT/'docs/charge_monitor_interface_B2.md',report,page,report_dir/'checks.json',report_dir/'erc.json',
           report_dir/'threshold_bounds.json',report_dir/'resistor_faults.csv',report_dir/'qualification_trace.csv']]
    paths += [p for p in (ROOT/'electronics/kicad_charge_monitor_B2').iterdir() if p.is_file()]
    paths += [p for p in target.iterdir() if p.is_file()]
    (report_dir/'evidence_manifest.json').write_text(json.dumps(dict(scope='Source/artifact integrity, not safety approval',files=[dict(file=str(p.relative_to(ROOT)),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(set(paths))]),indent=2)+'\n')
    print(json.dumps(dict(report='reports/B2_charge_monitor_review.md',drawings=len(figures),safety_approval=False)))


if __name__=='__main__':main()
