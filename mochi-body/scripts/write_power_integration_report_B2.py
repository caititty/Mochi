#!/usr/bin/env python3
"""Publish integrated reference results without issuing a product/safety release."""
import hashlib
import html
import json
import os
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1]


def main():
    out=ROOT/'reports/power_integration_B2';r=json.loads((out/'checks.json').read_text())
    cfg=json.loads((ROOT/'config/power_integration_B2.json').read_text());net=json.loads((ROOT/'electronics/power_integration_B2.json').read_text())
    assert r['status']=='CHECKS_PASS_DESIGN_OPEN'
    target=ROOT/'output/electronics/power_integration_B2'
    runtime=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node'
    if (runtime/'bin/node').is_file():
        env=os.environ.copy();env['NODE_PATH']=str(runtime/'node_modules')
        subprocess.run([str(runtime/'bin/node'),str(ROOT/'scripts/render_kicad_previews_B22.cjs'),str(target)],cwd=ROOT,env=env,
                       capture_output=True,text=True,check=True,timeout=180)
    n=r['native'];ic_count=sum(c['ref'].startswith('U') for c in net['components'])
    lines=['# B2电源参考合图 · IP1 · 2026-11-29','',
           '**已把主电源、检测、会话锁存、阶段请求、健康逻辑和三路实际驱动连接在同一套候选原理图中。RIP1充电授权、R39运行授权保持DNP，当前声明装配禁止运行和充电。B2仍未验收。**','',
           f'这是一份验证参考实现，不是产品选型冻结：{n["instances"]}个候选/契约实例中有{ic_count}个IC、{n["named_nets"]}个命名网络。分立逻辑的面积、成本、静态电流和故障复杂度必须收敛，不能直接假设原机芯放得下，也不扩大外观。','',
           '## 这次实际闭合的连接','',
           '- 移除CM1/CS1的两个逻辑边界符号，将其真实引脚与B2.4主电源直接连入同一网表；原B2.4、CM1和CS1文件作为历史/独立基线保留。',
           '- 输入、通路、CE三路请求改由独立D触发器记忆，只有本地OFF或AON复位清除；健康故障先撤销实际使能，请求不随使能掉落，避免漏记故障的组合竞态。实际纳秒级传播竞争仍未验证。',
           '- 保护后电压、充电输入电压各有资格延时和启动超时；只有前级就绪才产生后级请求，后级已请求后再失压会撤权并锁存。命令顺序也有门电路检查。',
           '- CS_HEALTH_OK已有硬件门输出来源，包含电池欠压、包/机芯温控、开关诊断、输入保护/限流故障、源资格、阶段轨、顺序和超时条件。模型仍假设这些上游观察真实可信，未把它们当成已证明的传感安全。',
           '- 为旧CS_HEALTH_OK单线卡高反例增加另一路聚合与异步撤销路径，并直接参与最终使能。它是针对该线故障的处置，不是独立冗余安全证明；公共输入、同芯片及传感器失效仍可能同时影响两路。',
           '- 三路使能现在由真实逻辑输出连接U2 EN/UVLO、U3 EN和U32输入；R29/R30/R68及合图后的CM上拉按扇出候选改为10k。所有未装授权连接仍保持缺省禁止。','',
           '## 候选控制策略的显式差别','',
           '1. 恢复采用CS1本地确认：撤销请求、低压静置资格及有效OFF-seen后，还须本地开关新的OFF→ON。没有声称检测到USB插头机械拔出。当前参考中，本地OFF也清除阶段请求并停止充电。',
           '2. 将1.5A/3A两种有效Rp统一用于固定最低预算，二者互变不再单独锁故障；下降到默认/未知/未附着仍撤权并锁存。这不同于历史B2.4“任一电流等级变化均锁存”的宿主机契约，旧C++测试不能充当本策略测试。',
           f'3. R5=37.4k对应已归档TPS2553表的上界0.7708A，再加USB控制电流0.020A压力假设，条件预算约{r["conditional_input_budget_A"]:.4f}A，小于1.5A。这里没有将3A当作实际使用电流，也没有把平均/静态限流表当作浪涌或电池峰值保证。','',
           '## 原生检查与理想模型','',
           f'KiCad {n["version"]}逐引脚检查：{n["instances"]}实例、{n["named_nets"]}网络相符，{n["explicit_no_connect_count"]}个声明NC逐项匹配；ERC为{n["erc_errors"]}错误/{n["erc_warnings"]}警告，无规则忽略或排除。DNP与原生工程一致。4条警告继承了尚未闭合的机壳/主负载接口，未掩盖。','',
           f'{len(r["checks"])}项声明检查通过，包含{r["permission_combinations"]}组最终使能切集组合条件、{len(r["scenarios"])}项场景检查；不是实际硬件覆盖率。阶段健康、常见故障、限流标志、源降级、轨失压、持续请求、掉压恢复、本地确认、AON欠压和DNP关闭均在所列假设下检查。','',
           '模型遍历实际控制门及触发器引脚；主电源转换、CC芯片和远端温控没有被伪装成器件级仿真。上游观察按声明输入注入，电源轨用50/400ms建立时间夹具、10ms步长。源与轨阈值在集成模型中使用名义值；全边界的输入偏置/迟滞范围在CM1/CS1独立报告中。未模拟亚毫秒竞态、所有异步排列、寄生参数、EMI或真实温升。','',
           '| 场景 | 声明性质 |','|---|---|']
    lines += [f'| {s["name"]} | {"满足模型性质" if s["passed"] else "未满足"} |' for s in r['scenarios']]
    lines += ['','## 已整改并复检的延时问题','',
              '参数复核发现一次合图覆盖错误：误把CM1的100k定时电阻当作输出上拉改为10k。现已把覆盖限定到明确的4个输出上拉，并逐一校验所有固定延时CT电阻。早期原网表和检查已在[历史说明](power_integration_B2/history/README.md)标为无效开发记录，不作为合法电路结果。',
              '', '修正该CT连接后，重新构造180nF候选的理想控制图扫描，36组资格/电容/建立时间条件仍有7组早超时；复算记录见[修正后的历史摘要](power_integration_B2/history/corrected_180nF_summary.json)。没有将旧错误结果冒充已修正验证。',
              '',f'将启动超时电容候选调整为330nF，按180nF资料表时间及选定/参考电容比进行条件敏感性缩放。改后{r["timing_corners"]}组正常建立条件全部到达充电状态，{r["stalled_timing_corners"]}组停滞条件全部进入禁止并保持锁存。仍不构成真实MLCC、负载和传播条件下的最短/最长时间保证。',
              '', '这项调整延长了部分故障的等待时间，必须与限流发热、热开关滞后及B4能量/温升分析共同评审；不能单凭“扫描通过”签发允许长时间短路的结论。330nF的准确MPN、有效电容、温度/偏压/漏电及板面积尚未冻结。','',
              '## 尚未闭合的故障与产品约束','',
              '**公共健康失真反例仍存在。** 同时强制两个聚合输出为正常时，温控输入实际异常而理想图仍可能保持CE使能。这包括公共器件/输入失效的风险；不能把单线卡高用例的整改称为完整单故障安全。',
              '', 'CM1的13组伪正常观察、远端温控IC单独失电/卡正常、替代回流、湿漏及芯片故障等仍未闭合；默认授权DNP只限制当前候选使用，不能代替产品故障诊断。',
              '', '**低电池恢复充电尚未实现。** 控制域仍取VBAT_PROT；PCM切断后，没有已验证的USB自供控制与恢复路径。当前不能声称整机可以自行给保护已断开的电池恢复充电，必须与准确组包的NTC返回/保护恢复资料一并解决。',
              '', '新增电路合图也没有闭合：电池NTC/PCM/版本、充电默认/看门狗/DPDM与瞬态、未供电故障引脚的状态与回灌、ESD/TVS和屏蔽、I2C隔离、实际主负载分支、精确无源MPN、PCB、天线净空、拆装和温升。三种环境和毛绒隔热分析仍须用最终器件与布局重新计算。',
              '',f'参考架构现有{ic_count}个IC，不应直接冻结为紧凑低成本产品方案。可进一步评估厂家成熟的[LTC2937六路EEPROM序列器](https://www.analog.com/en/products/ltc2937.html)或[TPS38700序列器](https://www.ti.com/product/TPS38700)等紧凑实现；后者的监测配套和OTP/掉电配置需单独核实。本轮仅作后续候选入口，没有选定替代、编造尺寸/报价或安装配置软件。','',
              '## 当前交付与复现','',
              '- [可编辑IP1工程](../electronics/kicad_power_integration_B2/mochi_power_integration_B2.kicad_pro) · [原理图预览](../output/B2_POWER_INTEGRATION_REVIEW.html)',
              '- [合图网络](../electronics/power_integration_B2.json) · [参数](../config/power_integration_B2.json) · [当前电源指针](../config/B2_current_power.json)',
              '- [检查JSON](power_integration_B2/checks.json) · [正常时序CSV](power_integration_B2/integration_trace.csv) · [条件扫描](power_integration_B2/timing_corners.csv) · [停滞扫描](power_integration_B2/stalled_timing_corners.csv)',
              '- [BOM](../research/BOM.md) · [完整B2验收](B2_completion_review.md)','',
              '```sh','.venv/bin/python scripts/build_power_integration_B2.py','.venv/bin/python scripts/build_kicad_power_integration_B2.py',
              '.venv/bin/python scripts/check_power_integration_B2.py','.venv/bin/python scripts/write_power_integration_report_B2.py','```','',
              '所有实际使能的测试都使用明确的“测试专用授权连接已装”夹具；没有修改项目内RIP1/R39的DNP声明。当前没有购买/连接硬件、没有物理固件部署，也没有修改Brain。专业评审与实物测试仍在B7保留。','']
    report=ROOT/'reports/B2_power_integration_review.md';report.write_text('\n'.join(lines))
    figures=[]
    for svg in sorted(target.glob('*.svg')):
        png=svg.with_suffix('.png');preview=png if png.exists() else svg
        figures.append(f'<figure><a href="electronics/power_integration_B2/{html.escape(svg.name)}"><img loading="lazy" src="electronics/power_integration_B2/{html.escape(preview.name)}" alt="{html.escape(svg.stem)}"></a><figcaption>{html.escape(svg.stem)}</figcaption></figure>')
    page=ROOT/'output/B2_POWER_INTEGRATION_REVIEW.html'
    page.write_text('''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Mochi IP1参考合图</title><style>body{font:16px/1.7 system-ui;color:#263b43;background:#f8f5ee;max-width:1400px;margin:30px auto;padding:24px}.note{background:#ffe9c3;padding:20px;border-radius:12px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:20px}figure{margin:0;background:white;padding:10px}img{width:100%}a{color:#12646a}</style><h1>Mochi Body · IP1电源参考合图</h1><p class="note"><b>RIP1及R39保持DNP，B2未验收；不是可接线/生产方案。</b> 主电源、CM1、CS1、阶段请求及实际驱动已合图。302实例、79IC、187网络，ERC0错误/4警告。体积、成本及公共故障仍是阻断项。</p><p>330nF候选复检：36组正常建立和72组停滞条件满足声明模型性质。公共健康输出同时误报时仍存在使能反例；未执行SPICE或实物/温升验证。</p><p><a href="../reports/B2_power_integration_review.md">报告、整改过程与反例</a> · <a href="../electronics/kicad_power_integration_B2/mochi_power_integration_B2.kicad_pro">可编辑工程</a> · <a href="../reports/power_integration_B2/integration_trace.csv">时序轨迹</a> · <a href="B2_REVIEW.html">B2验收总览</a></p><main>'''+''.join(figures)+'</main></html>')
    paths=[ROOT/p for p in ['config/power_integration_B2.json','config/power_integration_groups_B2.json','config/B2_current_power.json',
           'electronics/power_integration_B2.json','electronics/power_network_B24.json','electronics/charge_monitor_B2.json','electronics/charge_session_B2.json',
           'research/power_integration_B2/bom_overrides.json','research/charge_session_B2/pin_audit.json',
           'scripts/build_power_integration_B2.py','scripts/build_kicad_power_integration_B2.py','scripts/check_power_integration_B2.py',
           'scripts/power_integration_model_B2.py','scripts/write_power_integration_report_B2.py','scripts/review_timeout_history_B2.py','scripts/kicad_network_review.py',
           'scripts/build_kicad_power_B24.py','scripts/build_kicad_power_B23.py','scripts/build_kicad_power_B22.py',
           'scripts/build_kicad_charge_monitor_B2.py','scripts/build_kicad_charge_session_B2.py']]
    paths += [report,page,out/'checks.json',out/'tests.json',out/'native_verification.json',out/'erc.json',out/'integration_trace.csv',out/'timing_corners.csv',out/'stalled_timing_corners.csv']
    paths += [p for p in (ROOT/'electronics/kicad_power_integration_B2').iterdir() if p.is_file()]
    paths += [p for p in target.iterdir() if p.is_file()]
    paths += [p for p in (out/'history').iterdir() if p.is_file()]
    (out/'evidence_manifest.json').write_text(json.dumps(dict(scope='Reference artifact integrity, not electrical/safety approval',files=[dict(file=str(p.relative_to(ROOT)),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(set(paths))]),indent=2)+'\n')
    print(json.dumps(dict(report='reports/B2_power_integration_review.md',sheets=len(figures),ICs=ic_count,as_built_charge='DNP',safety_approval=False)))


if __name__=='__main__':main()
