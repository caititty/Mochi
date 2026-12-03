#!/usr/bin/env python3
"""Deliver the CS1 local-ack circuit and its explicitly conditional evidence."""
import hashlib
import html
import json
import os
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def main():
    out=ROOT/'reports/charge_session_B2'
    result=json.loads((out/'checks.json').read_text());cfg=json.loads((ROOT/'config/charge_session_B2.json').read_text())
    assert result['status']=='CHECKS_PASS_DESIGN_OPEN'
    target=ROOT/'output/electronics/charge_session_B2'
    runtime=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node'
    if (runtime/'bin/node').is_file():
        env=os.environ.copy();env['NODE_PATH']=str(runtime/'node_modules')
        subprocess.run([str(runtime/'bin/node'),str(ROOT/'scripts/render_kicad_previews_B22.cjs'),str(target)],
                       cwd=ROOT,env=env,check=True,capture_output=True,text=True,timeout=120)
    n=result['native']
    lines=['# B2独立会话锁存候选 · CS1 · 2026-11-29','',
           '**本轮已交付真实器件引脚的本地确认锁存子电路。未合并主电源、未接三路使能，B2仍未验收。**','',
           '## 明确的恢复策略候选','',
           '本方案不把VBUS掉压称作“物理拔线”。原始VBUS和CHG_IN进入低压资格窗口、三路充电请求全部撤销、本地开关监测有效并经过静置资格后，还需要现有本地开关新的OFF→ON边沿。没有新加外观按钮。源恢复、请求重发或电池域恢复本身不会解除本模型中的锁存。','',
           '这是一项显式的候选策略变更：[B2.4宿主机模型](../firmware/body/include/charge_sequence_model.hpp)描述的是确认脱离后的自动复位，而CS1增加本地确认；旧模型保留为历史证据，不能将其原测试当作本方案通过。CS1仍未成为实际固件或整机行为，也没有声称已经实现USB物理拔出检测。','',
           '## 真实候选电路','',
           '- 2个TLV6700DDCR监测VBUS_RAW/CHG_IN的低压条件，输出为独立观察；本条件不是USB插头机械存在检测。',
           '- 2个TPS3808G30DBVR串联资格延时，CT各经100k接VBAT；按资料表180/300/420ms场景相加，条件静置区间为360～840ms。不是已实测保证的截止/复位时间。',
           '- 另1个TPS3808G30DBVR监督电池逻辑域；1个SN74LVC1G74DCUR存储会话授权，CLR异步禁止，PRE保持无效；使用Q引脚5，反向Q引脚3未连接。',
           '- 6个双路LVC逻辑器件组合请求、健康、静置和授权。43个实例包括12个IC、18个阻值候选、12个电容候选和1个逻辑边界符号；不等于43件已批准采购物料。',
           '- 本地边沿、OFF-seen及开关有效性来自B2.4硬件节点，未给手机/Brain/网络提供复位输入。CS_HEALTH_OK及请求上游仍是待实现接口，缺省下拉；三路实际充电许可仍没有驱动。','',
           '## 原生检查与理想器件图验证','',
           f'KiCad {n["version"]}：{n["instances"]}实例、{n["named_nets"]}命名网络逐引脚相符；ERC为{n["erc_errors"]}错误/{n["erc_warnings"]}警告，未忽略或排除规则。3个声明NC引脚逐一匹配原生网表，未笼统忽略所有未连接网络。','',
           f'共{len(result["checks"])}项来源/连接/条件检查，包括{result["event_assertions"]}条事件断言；另外穷举{result["combinational_conditions"]}组组合输入条件，并检查{result["delay_corners"]}组资格/AON延时组合。不同计数不相加成所谓安全覆盖率。','',
           '事件检查包括：提前切换不能复位；一直保持ON时，静置后来满足也不能复位；静置后新的OFF→ON才可建立授权；充电请求有效期间健康失败撤销记忆及输出；信号恢复/撤销请求/重发请求不能重新授权；掉压恢复但开关保持ON不能复位；2.5V欠压事件及恢复不能自行复位；开关监测或OFF-seen缺失时不能确认；非物理请求输入组合不能代替本地边沿。','',
           '这些结果来自实际声明的逻辑门、触发器引脚连接图与理想定时器场景。没有执行SPICE、器件级瞬态、亚稳态、所有异步先后关系、传感器/晶体管失效或实物测试。低电源区未将不确定输出强制算成安全低态。','',
           '## 尚未解决的反例与电气限制','',
           '**CS_HEALTH_OK仍未实现，且本锁存不诊断该接口卡正常。** 检查保留了上游存在真实故障、该输入却仍报告正常时授权保持的反例；因此不能把锁存模型通过当成温控/电池/源安全链闭合。CM1已有的13组伪正常观察反例也没有被本子电路消除。','',
           '外部输入下拉及AON输出上拉已按扇出复核：在声明的5µA/逻辑输入漏电压力值下，CS_HEALTH_OK的两个输入若用100k下拉可能达到约1V，不能当成确定低态；现改10k。AON的两个输入负载用100k上拉也会使条件高态裕量不足，现改10k。以上是条件电平筛查，尚未闭合所有3.0～4.2V、温度、动态和电源斜率条件。','',
           '| 未驱动输入 | 输入扇出 | 下拉/Ω | 条件最高电压/V |','|---|---:|---:|---:|']
    for r in result['open_input_screening']:
        lines.append(f'| {r["net"]} | {r["input_loads"]} | {r["pulldown_ohm"]} | {r["conditional_highest_V"]:.4f} |')
    lines += ['',f'AON条件最低高态约{result["conditional_aon_high_min_V"]:.3f}V。输出10k下拉在10µA断电漏电压力值下的条件电压约{result["conditional_output_off_voltage_V"]:.3f}V；这不证明整条使能链的上电/欠压无毛刺。特别是器件POR、低压输出驱动、CLR恢复与CLK的时序仍需复核。','',
              '| 低压通道 | 下降时进入资格/V | 上升时退出资格/V |','|---|---:|---:|']
    for ref,b in result['threshold_bounds'].items():
        fmt=lambda x:f'{x[0]:.4f}～{x[1]:.4f}'
        lines.append(f'| {ref} | {fmt(b["falling_V"])} | {fmt(b["rising_V"])} |')
    lines += ['','阈值含电阻±0.1%和条件偏置扫值；不是USB规范符合性结论。串联延时的负载、MR内部上拉、模拟输出建立及传播尚未形成全边界保证，不能仅凭表中延时相加签发硬件最短等待承诺。','',
              '## 静态电流及空间代价','',
              '改用10k默认电阻会增加静态负载。下表仅统计所列外部输入/授权节点处于高态时的下拉电流，不包含IC静态电流、上拉、父电路、无线/音频和开关损耗，不是整机续航或温升仿真。','',
              '| 声明情景 | VBAT/V | 下拉电流/mA | 下拉功耗/mW |','|---|---:|---:|---:|']
    for r in result['dc_pulldown_scenarios']:
        lines.append(f'| {r["scenario"]} | {r["battery_V"]} | {r["pulldown_current_mA"]:.3f} | {r["pulldown_power_mW"]:.3f} |')
    lines += ['','新增12个IC尚未进入详细PCB、CAD和整机电热模型，不能假设原机芯一定放得下，也不扩大身体掩盖问题。后续应比较分立逻辑与紧凑独立控制实现的面积、功耗及验证成本，再冻结方案；本轮没有安装新工具或采购硬件。','',
              '## 剩余关闭条件','',
              '1. 定稿恢复策略，并将CS1、CM1、主电源放入同一连接完整的电路；当前是独立候选块，不能照图直接给玩偶充电。',
              '2. 实现CS_HEALTH_OK的硬件来源、源1.5A/3A变化记忆、热/电池/保护器件失效诊断、分阶段轨监测和超时。不得把该接口接常高或用Mock值替代。',
              '3. 实现三路请求的实际控制源、三路许可驱动和默认禁止协调，解决时序恢复/竞争、复位脉冲及所有电源组合。',
              '4. 评审继承的开关/线束/远端温控故障，处置CM1反例、CS_HEALTH_OK卡正常等失效；低于3.0V及PCM断开恢复仍未资格化。',
              '5. 准确电池资料、无源MPN、PCB、ESD/TVS、I2C/断电隔离、主负载、空间和热预算继续开放。专业电源/电池评审和实物测试留在B7。','',
              '## 文件与复现','',
              '- [可编辑KiCad工程](../electronics/kicad_charge_session_B2/mochi_charge_session_B2.kicad_pro) · [原理图预览](../output/B2_CHARGE_SESSION_REVIEW.html)',
              '- [参数](../config/charge_session_B2.json) · [真实引脚网络](../electronics/charge_session_B2.json) · [静态引脚审计](../research/charge_session_B2/pin_audit.json)',
              '- [检查JSON](charge_session_B2/checks.json) · [事件轨迹CSV](charge_session_B2/session_trace.csv) · [下拉电流CSV](charge_session_B2/dc_pulldown_load.csv)',
              '', '```sh','.venv/bin/python scripts/build_charge_session_B2.py','.venv/bin/python scripts/build_kicad_charge_session_B2.py',
              '.venv/bin/python scripts/check_charge_session_B2.py','.venv/bin/python scripts/write_charge_session_report_B2.py','```','',
              '结论仍为CHECKS_PASS_DESIGN_OPEN，未批准安全、生产或充电使用。','']
    report=ROOT/'reports/B2_charge_session_review.md';report.write_text('\n'.join(lines))
    figures=[]
    for svg in sorted(target.glob('*.svg')):
        png=svg.with_suffix('.png');preview=png if png.is_file() else svg
        figures.append(f'<figure><a href="electronics/charge_session_B2/{html.escape(svg.name)}"><img src="electronics/charge_session_B2/{html.escape(preview.name)}" alt="{html.escape(svg.stem)}"></a><figcaption>{html.escape(svg.stem)}</figcaption></figure>')
    page=ROOT/'output/B2_CHARGE_SESSION_REVIEW.html'
    page.write_text('''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Mochi Body会话锁存候选</title><style>body{font:16px/1.7 system-ui;color:#263b43;background:#f8f5ee;max-width:1400px;margin:30px auto;padding:24px}.note{background:#ffe9c3;padding:20px;border-radius:12px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:20px}figure{margin:0;background:white;padding:10px}img{width:100%}a{color:#12646a}</style><h1>Mochi Body · CS1本地确认会话锁存</h1><p class="note"><b>候选子电路，未接通三路充电许可，B2仍未验收。</b> 低压静置后仍须现有本地开关新的OFF→ON。电压恢复本身不解除理想模型中的锁存；不是USB物理拔出证明。</p><p>12个IC、7页原理图。原生ERC '''+str(n['erc_errors'])+'错误/'+str(n['erc_warnings'])+'''警告；1024组组合条件、27组延时场景。CS_HEALTH_OK等上游未实现，存在卡正常反例；异步/电气/实际供电仍待验证。</p><p><a href="../reports/B2_charge_session_review.md">报告、策略变更与限制</a> · <a href="../electronics/kicad_charge_session_B2/mochi_charge_session_B2.kicad_pro">可编辑工程</a> · <a href="../reports/charge_session_B2/session_trace.csv">理想事件轨迹</a> · <a href="B2_REVIEW.html">B2总审计</a></p><main>'''+''.join(figures)+'</main></html>')
    paths=[ROOT/p for p in ['config/charge_session_B2.json','electronics/charge_session_B2.json','electronics/power_network_B24.json',
           'research/charge_session_B2/pin_audit.json','research/charge_session_B2/bom_overrides.json',
           'scripts/build_charge_session_B2.py','scripts/build_kicad_charge_session_B2.py','scripts/check_charge_session_B2.py',
           'scripts/charge_session_model_B2.py','scripts/kicad_network_review.py','scripts/write_charge_session_report_B2.py',
           'scripts/build_kicad_charge_monitor_B2.py','scripts/build_kicad_power_B22.py']]
    paths += [report,page,out/'checks.json',out/'erc.json',out/'session_trace.csv',out/'dc_pulldown_load.csv']
    paths += [p for p in (ROOT/'electronics/kicad_charge_session_B2').iterdir() if p.is_file()]
    paths += [p for p in target.iterdir() if p.is_file()]
    (out/'evidence_manifest.json').write_text(json.dumps(dict(scope='Artifact integrity only; candidate is not safety approved',files=[dict(file=str(p.relative_to(ROOT)),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(set(paths))]),indent=2)+'\n')
    print(json.dumps(dict(report='reports/B2_charge_session_review.md',sheets=len(figures),safety_approval=False)))


if __name__=='__main__':main()
