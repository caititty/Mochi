#!/usr/bin/env python3
"""Publish B2.3 evidence, corrections, and unresolved acceptance blockers."""
from pathlib import Path
import csv
import hashlib
import json
from html import escape
from urllib.parse import quote

ROOT=Path(__file__).resolve().parents[1]
def main():
    source=ROOT/'electronics/power_network_B23.json';d=json.loads(source.read_text())
    n=json.loads((ROOT/'reports/b23/kicad_verification.json').read_text())
    logic=json.loads((ROOT/'reports/b23/logic_checks.json').read_text())
    sha=hashlib.sha256(source.read_bytes()).hexdigest()
    assert n['network_sha256']==logic['source_sha256']==sha
    assert n['status']=='CONNECTIVITY_PASS_DESIGN_OPEN' and logic['status']=='CHECKS_PASS_DESIGN_OPEN'
    out=ROOT/'reports/b23';out.mkdir(exist_ok=True)
    urls={
        'SN74LVC2G08DCUR':'https://www.ti.com/product/SN74LVC2G08',
        'SN74LVC2G00DCUR':'https://www.ti.com/product/SN74LVC2G00/part-details/SN74LVC2G00DCUR',
        'SN74LVC1G17DBVR':'https://www.ti.com/product/SN74LVC1G17/part-details/SN74LVC1G17DBVR',
        'TPD2E2U06DCKR':'https://www.ti.com/product/TPD2E2U06/part-details/TPD2E2U06DCKR',
        'MMBT3904LT1G':'https://www.digikey.com/en/products/detail/onsemi/MMBT3904LT1G/919601'}
    with (out/'candidate_instances.csv').open('w',newline='') as f:
        fields=['ref','part','role','population','value_ohm','value_F','voltage_rating_V','source_ids','purchase_or_inquiry_url','unit_price']
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
        for c in d['components']:
            row={k:c.get(k,'') for k in fields};row['population']=c.get('population','CANDIDATE');row['source_ids']=';'.join(c['source_ids']);row['purchase_or_inquiry_url']=urls.get(c['part'],'');writer.writerow(row)
    a=logic['arithmetic']
    lines=['# B2.3 运行侧硬件联锁候选与引脚勘误 · 2026-11-28','',
       '**本轮交付已生成；B2.3整体和B2主阶段均未验收。当前禁止作为接线/生产或安全依据。** B2.2的电源草案发现源引脚错误及不受支持的ILIM值，已弃用；其ERC零错误及连接一致性结果不能证明原理图正确。本轮保留旧数据以便追溯，使用独立B2.3工程。','',
       '## 必须纠正的上一版问题','',
       '| 实例/项目 | B2.2错误 | B2.3修正 | 厂家定位 |','|---|---|---|---|',
       '| U7 TPS3808G01DBVR | 3脚当SENSE、5脚当MR | 3脚MR_N接VBAT、5脚SENSE接分压 | [B225](../research/b22/sources/tps3808.pdf) 第4页DBV表 |',
       '| U8/U9 TMP390A2DRLR | 2脚当GND、3脚当SETB | 2脚SETB、3脚GND | [B213](../research/b2/sources/tmp390.pdf) 第3页 |',
       '| U10 SN74LVC1G74DCUR | 将3脚反相输出用作RUN_ARMED | 5脚Q接RUN_ARMED；3脚Q_N未用 | [B226](../research/b22/sources/sn74lvc1g74.pdf) 第4页，已目视复核反相横线 |',
       '| R3 / BQ25895 ILIM | 1kΩ算得约0.355A，手册明确ILIM不支持低于500mA | 候选改604Ω；仍由上游限制、非已验证充电电流 | [B209](../research/b2/sources/bq25895.pdf) 第4页及电气表 |','',
       '新增[独立厂家引脚对照表](../research/b23/pin_audit.json)记录13种准确封装的引脚、页码及原文SHA。对照表为人工录入并需后续专业复核；反相用`_N`规范化，不依赖PDF文字抽取保留横线。旧网络作为负例，准确检出U7/U8/U9/U10四个实例。','',
       '## 本轮可检查交付','',
       '| 项目 | 文件/结果 |','|---|---|',
       f'| 候选端子网络 | [JSON](../electronics/power_network_B23.json)，{n["components_compared"]}个候选实例、{n["named_nets_compared"]}个命名网络 |',
       '| 原生工程 | [KiCad工程](../electronics/kicad_B23/mochi_power_B23.kicad_pro)、[根原理图](../electronics/kicad_B23/mochi_power_B23.kicad_sch)，根页+7张子页及本地符号库 |',
       '| 图纸评审入口 | [本地评审HTML](../output/B23_POWER_REVIEW.html)，含全部原生页面预览与报告入口 |',
       '| 实际原生输出 | [SVG/PNG页面](../output/electronics/kicad_B23/)、[实际网表](../output/electronics/kicad_B23/actual_netlist.xml) |',
       f'| 网表/原生ERC | [汇总](b23/kicad_verification.json)、[全部ERC](b23/kicad_erc.json)：逐引脚一致；{n["erc_errors"]}个错误、{n["erc_warnings"]}条未关闭警告，无豁免或忽略检查 |',
       f'| 源引脚与门级检查 | [检查脚本](../scripts/check_power_logic_B23.py)、[结果](b23/logic_checks.json)：{len(logic["audited_instances"])}个器件实例对照；32组健康/故障布尔组合；共{len(logic["checks"])}项条件检查 |',
       '| 门级事件轨迹 | [CSV](b23/logic_trace.csv)，不是实物波形或SPICE时序 |',
       '| 候选清单/新增资料 | [96个实例CSV](b23/candidate_instances.csv)、[新增4份资料及哈希](../research/b23/download_manifest.json)；价格、未知MPN/封装均留空 |','',
       'SPDT开关、无源件和连接器仍未冻结。新增芯片的封装尺寸不代表PCB尺寸；本轮没有把新电路塞入旧整机CAD，也没有扩大原身体。旧整机STEP/干涉/电热报告均不能为本电路背书。','',
       '## 已接入的运行侧候选电路','',
       '1. U13使用双NAND和SPDT先断后合触点形成消抖锁存。U14/U15形成复位优先的“已经见到OFF”记忆；上电ON不自动运行。开关准确SKU、触点时序和线束仍待确定。',
       '2. U11/U12合并欠压、两路硬件温控、主eFuse故障和USB禁止条件。任何已被正确检测的故障会撤销运行许可并清除OFF记忆；恢复后需要本地OFF→ON。',
       '3. U10的正确Q输出与U16/U17连接；U19单独缓冲升压EN，保留1kΩ默认下拉。运行使能不能由手机接口直接置位。Pololu高电平阈值、启动和输出电压对SG90的兼容性仍未验证。',
       '4. Q1通过电阻监测原始VBUS，U18整形后否决运行。它不依赖CC控制器先启动；这是USB存在候选检测，不授予USB电流，也不构成充电电压资格。',
       '5. R39物理发布连接默认为DNP，R40下拉BUILD_RUN_AUTH。声明装配下主运行保持关闭；测试里的“连接已安装”只是合成夹具条件，远程命令不能改变此条件。',
       '6. D1采用TPD2E2U06DCKR作CC并联ESD候选，两侧CC属于相同直流网络。它没有提供串联OVP或持续故障隔离；不能因8条CC标签警告消失便认为接口保护通过。','',
       '## 条件算术和模型边界','',
       f'- 604Ω及1%电阻、KILIM 320/355/390条件筛查：{a["BQ_ILIM_screening_A"][0]:.3f}/{a["BQ_ILIM_screening_A"][1]:.3f}/{a["BQ_ILIM_screening_A"][2]:.3f}A。约0.5A上游eFuse可能先限流；串联限流与充电DPM的稳定性、实际充电电流和计时器仍未求解。B2.2的低ILIM充电速度推断撤回。',
       f'- 一个10kΩ开关上拉在4.2V闭合时为{a["closed_switch_pullup_current_at_4p2V_A"]*1000:.3f}mA。USB检测47kΩ上拉电流上限名义值{a["USB_NPN_collector_pullup_at_4p2V_A"]*1e6:.1f}µA，另有门电路/监控器电流；不据此计算整机续航。',
       f'- 假定VBUS=4.35V、VBE=0.95V，计入输入电阻角点的基极预算约{a["USB_NPN_base_current_at_4p35V_assumed_VBE0p95_A"]*1e6:.1f}µA。手册饱和参数的试验电流与此不同，该预算不构成USB检测阈值或动态保证。',
       '- 门级模型读取实际网络的引脚连接，迭代AND/NAND/缓冲器，并按U10正确引脚执行异步清零和上升沿捕获；32组组合只覆盖这些布尔信号已被正确采样后的稳定态。',
       '- 未模拟电源缓升/跌落、传播/恢复建立时间、机械先断后合最坏间隔、开漏上拉RC、USB热插拔阈值和温度响应滞后。没有运行SPICE、硬件或新的整机热仿真。','',
       '## 已复现且未解决的阻断项','',
       '| 问题 | 当前结果/影响 | 后续目标 |','|---|---|---|',
       '| 开关公共线断开 | 门级模型确认：两个触点都开路可保留原ON锁存，已经运行时可能继续运行 | 增加连续性/编码触点诊断和锁存；兼容正常切换间隙，修正后重新故障注入 |',
       '| 温控输出断线/卡高/掉电 | 上拉可能被误读为OK；本轮门级输入假定健康信号已被正确产生 | 检测线束与传感器失电/短路/卡高；考虑测点热耦合和诊断覆盖 |',
       '| 充电硬件逻辑 | INPUT_ALLOW_HW、CHARGE_ALLOW_HW仍下拉关闭；CE驱动、源资格延时和充电会话故障锁存未实现 | 独立充电电源域设计，未知/Default源不开放，故障后不自动重试 |',
       '| I2C断电隔离 | TCA9406只作资料评估，未加入电路；要求VCCA≤VCCB且有内部10k上拉，不能直接套用两路有独立误差的3.3V电源 | 调整电源或另选无需此约束的器件；处理欠压/断电回灌与总线挂起 |',
       '| CC/VBUS保护及屏蔽 | CC只有并联候选；VBUS TVS、限流/熔断配合、屏蔽连接未选型 | 结合有效脉冲、寄生、持续故障及器件限制完成协调，而非将ESD钳位值直接当DC安全值 |',
       '| 主负载/各支路 | MAIN_5V尚无具体主板、舵机、功放分支；4G仍不安装 | 原尺寸内选定载板/接口及支路保护，重做电流、空间及热预算 |',
       '| 充电时手机状态 | 当前关机充电候选策略关闭ESP32，BLE/Wi-Fi不可用，尚未满足充电中实时状态读取 | 比较低功耗管理域、只保留硬件充电指示等候选，并分别核算供电/温升；不擅自宣称需求已完成 |',
       '| 电池资料/板型与热输入 | 既有厂家冲突、NTC返回节点、膨胀/脉冲、PCB和材料信息缺失 | 保持B2未冻结，补齐资料后驱动B3/B4 |','',
       '剩余4条ERC警告来自CHASSIS_TBD与MAIN_5V：各1条孤立引脚标签+1条单次全局标签。其他功能缺口不会全部由ERC报出，必须继续按上表验收。','',
       '## 接续任务与复现','',
       '下一步B2.3b先解决开关公共线和温控健康链的连续性/失效诊断，再补充电源资格、锁存与隔离电路。B2.3a这次交付是可检查的运行侧候选和勘误，不是完整B2.3验收。后续仍保留专业电池/充电评审及实体温升、故障与机构测试。没有新软件安装、硬件采购或Brain改动。','',
       '```sh',
       '.venv/bin/python scripts/build_power_network_B23.py',
       '.venv/bin/python scripts/check_power_logic_B23.py',
       '.venv/bin/python scripts/build_kicad_power_B23.py',
       '.venv/bin/python scripts/run_kicad_power_checks_B23.py',
       '.venv/bin/python scripts/write_power_report_B23.py','```','']
    (ROOT/'reports/B23_power_design_review.md').write_text('\n'.join(lines))
    pages=[]
    for p in sorted((ROOT/'output/electronics/kicad_B23').glob('*.png')):
        png='electronics/kicad_B23/'+quote(p.name)
        svg='electronics/kicad_B23/'+quote(p.with_suffix('.svg').name)
        pages.append(f'<figure><a href="{svg}"><img src="{png}" alt="{escape(p.stem)}"></a><figcaption>{escape(p.stem)} · 点击打开原生SVG</figcaption></figure>')
    page='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Mochi Body B2.3a 电源候选审查</title><style>body{max-width:1400px;margin:32px auto;padding:0 24px;background:#f7f5ef;color:#252a34;font:16px/1.7 system-ui}a{color:#4656a8}.note{background:#fff1d9;border-left:5px solid #b84d27;padding:18px 24px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:20px}figure{margin:0;background:white;border:1px solid #ccc;padding:12px}img{width:100%;height:auto}figcaption{font-size:13px}h1{line-height:1.3}@media(max-width:500px){main{display:block}figure{margin-bottom:20px}}</style>
<h1>Mochi Body · B2.3a 运行联锁候选</h1><p class="note"><strong>设计未验收，禁止作为接线、生产或安全依据。</strong> B2.2的4个器件实例引脚及BQ ILIM选值错误已纠正。当前仍有开关公共线断线、温控健康链诊断、充电逻辑及保护/隔离缺口。</p>
'''+f'<p>{n["components_compared"]}个候选实例 · {n["named_nets_compared"]}个网络 · 原生ERC {n["erc_errors"]}错误/{n["erc_warnings"]}警告（全部保留） · 32组条件故障布尔组合。R39物理授权连接为DNP，默认禁止运行。</p>'+'''
<p><a href="../reports/B23_power_design_review.md">完整审查与勘误</a> · <a href="../electronics/kicad_B23/mochi_power_B23.kicad_pro">可编辑KiCad工程</a> · <a href="../reports/b23/logic_checks.json">引脚与门级证据</a> · <a href="../reports/phase_status.md">阶段看板</a></p><main>'''+''.join(pages)+'</main></html>'
    (ROOT/'output/B23_POWER_REVIEW.html').write_text(page)
    retired={'status':'SUPERSEDED_DO_NOT_USE','current_report':'reports/B23_power_design_review.md',
             'reason':'Incorrect source pin identities in U7/U8/U9/U10; unsupported below-500mA BQ ILIM candidate. Old ERC/connectivity checks do not validate function.',
             'old_evidence_preserved':True}
    (ROOT/'reports/b22/superseded_by_B23.json').write_text(json.dumps(retired,indent=2)+'\n')
    paths=[source,ROOT/'research/b23/pin_audit.json',ROOT/'research/b23/download_manifest.json',
           out/'logic_checks.json',out/'logic_trace.csv',out/'candidate_instances.csv',out/'kicad_verification.json',out/'kicad_erc.json',
           ROOT/'output/electronics/kicad_B23/actual_netlist.xml',ROOT/'scripts/build_power_network_B23.py',
           ROOT/'scripts/build_kicad_power_B23.py',ROOT/'scripts/check_power_logic_B23.py',ROOT/'scripts/run_kicad_power_checks_B23.py']
    paths += [ROOT/'reports/B23_power_design_review.md',ROOT/'output/B23_POWER_REVIEW.html',ROOT/'electronics/kicad_B23/sym-lib-table']
    paths += sorted((ROOT/'output/electronics/kicad_B23').glob('*.svg'))
    paths += sorted((ROOT/'output/electronics/kicad_B23').glob('*.png'))
    paths += [ROOT/r['file'] for r in n['native_project_files']]
    manifest={'scope':'B2.3 evidence integrity only; no safety approval','files':[{'file':str(p.relative_to(ROOT)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in paths]}
    (out/'evidence_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('B2.3 report, 96-row candidate list, B2.2 supersession and evidence manifest written.')

if __name__=='__main__':main()
