#!/usr/bin/env python3
"""Publish bounded supervised-loop evidence and the remaining release blockers."""
from pathlib import Path
from html import escape
from urllib.parse import quote
import csv
import hashlib
import json

ROOT=Path(__file__).resolve().parents[1]
def main():
    source=ROOT/'electronics/power_network_B23b.json';d=json.loads(source.read_text())
    model=json.loads((ROOT/'reports/b23b/continuity_checks.json').read_text())
    native=json.loads((ROOT/'reports/b23b/kicad_verification.json').read_text())
    assert hashlib.sha256(source.read_bytes()).hexdigest()==model['network_sha256']==native['network_sha256']
    assert model['status']=='CONDITIONAL_CHECKS_PASS_DESIGN_OPEN' and native['status']=='CONNECTIVITY_PASS_DESIGN_OPEN'
    out=ROOT/'reports/b23b';out.mkdir(exist_ok=True)
    urls={'TLV7044PWR':'https://www.ti.com/product/TLV7044/part-details/TLV7044PWR',
          'SN74LVC2G14DBVR':'https://www.ti.com/product/SN74LVC2G14/part-details/SN74LVC2G14DBVR',
          'TPS3808G30DBVR':'https://www.ti.com/product/TPS3808/part-details/TPS3808G30DBVR'}
    with (out/'candidate_instances.csv').open('w',newline='') as f:
        fields=['ref','part','role','location','population','value_ohm','value_F','source_ids','purchase_or_inquiry_url','unit_price']
        writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader()
        for c in d['components']:
            row={k:c.get(k,'') for k in fields};row['population']=c.get('population','CANDIDATE');row['source_ids']=';'.join(c['source_ids']);row['purchase_or_inquiry_url']=urls.get(c['part'],'');writer.writerow(row)
    r=model['ranges']
    lines=['# B2.3b 线缆连续性候选与条件验证 · 2026-11-28','',
      '**本轮静态诊断虚拟交付已完成；B2主阶段及整机保护链未验收。** “通过”只指下述明确假设的电阻网络、源引脚/网表和抽象事件检查，不能用于接线、采购放行或生产。未安装软件、未采购硬件、未改Brain及原始外观。','',
      '## 本轮目标与结果','',
      '目标是处置B2.3a已经复现的开关公共线断开仍保留ON的反例，并给温控组件的外部线缆提供开路/硬短路/整板失电检测候选。','',
      f'- 新网络含{native["components_compared"]}个候选/线缆/接口契约实例、{native["named_nets_compared"]}个网络，不等于实物器件采购数量。',
      f'- 厂家引脚对照覆盖{len(model["audited_instances"])}个器件实例；原生网表逐引脚一致，R39 DNP属性保留。实际ERC为{native["erc_errors"]}错误、{native["erc_warnings"]}条未关闭警告，无忽略检查或豁免。',
      f'- {model["range_cases"]}组减少重复后的电阻/线阻/泄漏/压降条件组合，以及{model["fault_types"]}类故障×3档恢复延时共{model["recovery_runs"]}次事件场景符合预期；共{len(model["checks"])}项条件检查。数量不代表安全覆盖率。',
      f'- 另检查{model["boolean_health_combinations"]}组已解析健康信号组合，包含USB与欠压否决及恢复不重启；这些布尔输入不替代前端器件物理验证。',
      '- 在声明模型中，故障切断运行与升压，恢复时保持ON不会启动，随后本地OFF→ON才能恢复。12ms延时负例会产生禁止的自动启动，已实际复现并保留。','',
      '## 可检查文件','',
      '| 内容 | 入口 |','|---|---|',
      '| 当前可视评审 | [HTML](../output/B23b_POWER_REVIEW.html) |',
      '| 可编辑网络/分析输入 | [网络JSON](../electronics/power_network_B23b.json)、[敏感性输入及来源](../config/continuity_B23b.json) |',
      '| 原生CAD电路工程 | [KiCad工程](../electronics/kicad_B23b/mochi_power_B23b.kicad_pro)、[根原理图](../electronics/kicad_B23b/mochi_power_B23b.kicad_sch)，共13张原生页面、SVG/PNG及项目符号库 |',
      '| 实际网表及ERC | [核对汇总](b23b/kicad_verification.json)、[完整ERC](b23b/kicad_erc.json)、[网表](../output/electronics/kicad_B23b/actual_netlist.xml) |',
      '| 静态/事件计算与故障恢复 | [脚本](../scripts/check_continuity_B23b.py)、[结果JSON](b23b/continuity_checks.json)、[范围CSV](b23b/loop_ranges.csv)、[恢复场景CSV](b23b/fault_recovery.csv)、[事件CSV](b23b/event_trace.csv) |',
      '| 候选实例清单与原始资料 | [清单CSV](b23b/candidate_instances.csv)、[独立引脚表](../research/b23b/pin_audit.json)、[新增2份厂家资料及哈希](../research/b23b/download_manifest.json) |','',
      '事件CSV的fixture_id区分独立夹具；每个夹具重置时间，不能把全部行当成一段连续实测波形。全部价格、未知开关/线材/接头/无源件MPN及PCB尺寸保持未确认。','',
      '## 电路修改','',
      '1. **两线编码开关。** 远端常接10kΩ末端电阻（EOL）；SPST开关闭合时并入另一只10kΩ。主板10kΩ上拉后，OFF约为VBAT/2、ON约为VBAT/3；任一指定线缆开路趋向VBAT，硬短路趋向0或VBAT。EOL必须在远端，放在主板上不能检测同样的断线。',
      '2. **有源温控组件。** U8/U9仍为独立TMP390候选，不代替电池包自带PCM/NTC/TS链。温控输出、本地TPS3808欠压监控和AND门正常时才驱动NPN，使主板看到约10kΩ终端。整板供电/回线/信号线丢失，在失电即关断及无其他回路的假设下，回路变为开路。',
      '3. **电压窗口与解码。** U20/U21使用TLV7044PWR PW封装，低/高参考约0.199/0.698×VBAT，开关解码约0.417×VBAT。TLV7044的PW引脚与TLV1704不同，独立引脚表核对VCC=4、VEE=11；没有直接复用另一型号符号。',
      '4. **恢复延时。** U30独立检查原始连续性条件及USB禁止条件，CT经100kΩ接VDD，手册给出180/300/420ms。它的MR不依赖自身延时输出，避免锁在复位状态。原本地欠压U7仍独立存在。',
      '5. **开关滤波。** RC后经双施密特反相器送本地边沿锁存；RUN_READY必须等连续性恢复资格完成。这样在模型中，接回且仍为ON的回路先稳定，随后释放复位时不再出现一次新开机边沿。',
      '6. **默认不运行。** 原R39运行发布连接继续DNP，R40下拉；事件测试中“已安装发布连接”只是独立夹具条件，手机协议没有这些本地硬件输入或清故障权限。','',
      '![条件电阻网络计算范围](../output/electronics/B23b/loop_ranges.png)','',
      '| 接收场景 | V_sense/V_bat计算区间 | 模型解释 |','|---|---:|---|',
      f'| 开关ON | {r["normal_on"]["ratio_min"]:.4f}～{r["normal_on"]["ratio_max"]:.4f} | 窗口内且低于解码阈值 |',
      f'| 开关OFF | {r["normal_off"]["ratio_min"]:.4f}～{r["normal_off"]["ratio_max"]:.4f} | 窗口内且高于解码阈值 |',
      f'| 正常温控回路 | {r["pack_normal"]["ratio_min"]:.4f}～{r["pack_normal"]["ratio_max"]:.4f} | 计入假设VCE压降，仍在窗口内 |',
      f'| 指定外部导线开路 | {r["switch_signal_open"]["ratio_min"]:.4f}～{r["switch_signal_open"]["ratio_max"]:.4f} | 高于窗口 |',
      f'| 接收线硬短路至GND | {r["switch_short_ground"]["ratio_min"]:.4f}～{r["switch_short_ground"]["ratio_max"]:.4f} | 低于窗口 |','',
      '## 输入与证据边界','',
      '- 线阻0.01/1/10Ω、接收总泄漏±1µA、NPN压降0/0.1/0.3V均为敏感性输入，不能称为已选线材或晶体管的保证参数；温控供电/回线丢失的模型显式假定发射器关断且不存在替代回流。',
      '- 比较器40mV阈值误差包络超过B240表中8mV输入失调与25mV滞回之和，但表的电源/共模条件有限；输入偏置/漏电也有仅典型值。此范围不是对3.0～4.2V全域的认证或保证。',
      '- TLV1704资料B239只作排除方案：其低电平最坏值不适合直接保证现有逻辑输入。TLV7044资料B240的低电平350mV是VS=5V、3mA条件，实际电池电压下仍需厂家数据/电路及实体电平核验，不能直接视作已闭合。',
      f'- 条件RC最慢上升约{model["conditional_RC_rise_upper_ms"]:.2f}ms，短于180ms最小资格恢复时间；这依赖所声明C有效值、输出电平及施密特阈值比例，未覆盖全部实物建立/恢复、反复弹跳、寄生、缓升/掉电和电磁干扰。',
      '- 7处虚拟电源标记表达正常接线时的供电假设（含两块远端板）；它们不计入156个实例，也不是断线保护实现。线缆在KiCad中是导体契约，ERC不模拟其断裂或电阻。',
      '- 本轮没有运行SPICE、半导体瞬态、实体测试或新版整机热仿真。旧整机CAD尚未容纳这两块远端板及新增线路；没有以扩大原外观解决空间。','',
      '## 仍未关闭的故障与成本','',
      '| 项目 | 剩余缺口 |','|---|---|',
      '| TMP390单芯片/输出故障 | 芯片单独失电但门/监控仍有电、输出引脚/局部走线开路或卡正常，可能继续呈现正常终端；需独立动态证明测试，当前未实现 |',
      '| 发射器/编码件故障 | NPN C-E短路、端接或开关电阻故障、桥接电阻模拟合法编码、开关触点焊死等可伪装正常/合法位置；静态窗口无法全部区分，已保留正常值混淆反例 |',
      '| 共因与连接故障 | 主板比较器/缓冲器/公共电源故障、替代接地/回灌、湿毛绒漏电、交叉短路及连接器防错未闭合 |',
      '| 功耗与空间 | 低阻末端和NPN基极偏置增加常开电流、远端板自热和PCB面积；需优化并重做B3布局与B4功耗/热输入；未计算整机续航或温升 |',
      '| 充电与手机状态 | 充电源资格、CE驱动、会话锁存、I2C隔离、VBUS保护和充电时App实时状态读取仍未实现 |',
      '| 电池/元件定型 | LP954896的版本/NTC/PCM疑点、实际PCB、线缆/开关/接头、被动件额定值仍待闭合；保持专业评审及实体验证 |','',
      '剩余4条ERC警告仍是CHASSIS_TBD、MAIN_5V各一条孤立标签和一条单次全局标签。零错误不说明上述故障或供电安全通过。','',
      '## 后续目标与复现','',
      '下一项继续B2电源闭合：充电源资格、CE驱动、充电会话故障锁存和断电隔离；动态健康证明、低压逻辑裕量及上述残余故障仍是保护链验收阻断项。B3/B4只能在明确这些条件后更新对应布局/电热报告。','',
      '```sh',
      '.venv/bin/python scripts/build_power_network_B23b.py',
      '.venv/bin/python scripts/check_continuity_B23b.py',
      '.venv/bin/python scripts/build_kicad_power_B23b.py',
      '.venv/bin/python scripts/run_kicad_power_checks_B23b.py',
      'MPLCONFIGDIR="$PWD/.cache/matplotlib" .venv/bin/python scripts/render_continuity_B23b.py',
      '.venv/bin/python scripts/write_power_report_B23b.py','```','']
    lines += ['原生SVG由KiCad生成；修改原理图后，PNG预览另用现有Node/Sharp运行`render_kicad_previews_B22.cjs output/electronics/kicad_B23b`，具体宿主路径见[工具说明](../tools/README.md)。脚本不会安装新软件。','']
    report=ROOT/'reports/B23b_continuity_review.md';report.write_text('\n'.join(lines))
    pages=[]
    for f in sorted((ROOT/'output/electronics/kicad_B23b').glob('*.png')):
        png='electronics/kicad_B23b/'+quote(f.name);svg='electronics/kicad_B23b/'+quote(f.with_suffix('.svg').name)
        pages.append(f'<figure><a href="{svg}"><img src="{png}" alt="{escape(f.stem)}"></a><figcaption>{escape(f.stem)}</figcaption></figure>')
    html='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Mochi Body B2.3b</title><style>body{max-width:1400px;margin:32px auto;padding:0 24px;background:#f7f5ef;color:#282e35;font:16px/1.7 system-ui}a{color:#4656a8}.note{background:#fff0d8;border-left:5px solid #b55732;padding:18px 24px}.range{width:min(100%,1000px)}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:20px}figure{margin:0;background:white;border:1px solid #ccc;padding:12px}figure img{width:100%;height:auto}figcaption{font-size:13px}@media(max-width:500px){main{display:block}figure{margin-bottom:20px}}</style><h1>Mochi Body · B2.3b 连续性候选</h1><p class="note"><strong>本轮条件模型交付完成；B2和整机保护链未验收，不能用于接线或生产。</strong> 指定外部线缆开断/硬短路在模型内可被识别，整块远端板失电分析假定发射器关断且无替代回流。芯片单独失电、卡正常、晶体管短路等仍可能伪装正常，尚无动态证明测试。</p>'''
    html+=f'<p>{native["components_compared"]}个候选/契约实例 · {native["named_nets_compared"]}个网络 · ERC {native["erc_errors"]}错误/{native["erc_warnings"]}警告 · {model["fault_types"]}类故障、{model["recovery_runs"]}次条件恢复场景。</p>'
    html+='''<p><a href="../reports/B23b_continuity_review.md">完整报告与限制</a> · <a href="../electronics/kicad_B23b/mochi_power_B23b.kicad_pro">KiCad工程</a> · <a href="../reports/b23b/continuity_checks.json">计算结果</a> · <a href="../reports/phase_status.md">阶段看板</a></p><img class="range" src="electronics/B23b/loop_ranges.png" alt="条件模型电压范围"><main>'''+''.join(pages)+'</main></html>'
    page=ROOT/'output/B23b_POWER_REVIEW.html';page.write_text(html)
    paths=[source,ROOT/'config/continuity_B23b.json',ROOT/'research/b23b/pin_audit.json',ROOT/'research/b23b/download_manifest.json',
        out/'continuity_checks.json',out/'loop_ranges.csv',out/'fault_recovery.csv',out/'event_trace.csv',out/'candidate_instances.csv',
        out/'kicad_verification.json',out/'kicad_erc.json',ROOT/'output/electronics/kicad_B23b/actual_netlist.xml',report,page]
    paths += [ROOT/'scripts'/s for s in ['build_power_network_B23b.py','check_continuity_B23b.py','build_kicad_power_B23b.py','run_kicad_power_checks_B23b.py','render_continuity_B23b.py']]
    paths += [ROOT/'scripts/build_kicad_power_B22.py',ROOT/'scripts/build_kicad_power_B23.py']
    paths += [ROOT/r['file'] for r in native['native_project_files']]+[ROOT/'electronics/kicad_B23b/sym-lib-table']
    for pattern in ['*.png','*.svg']:paths+=sorted((ROOT/'output/electronics/kicad_B23b').glob(pattern))
    paths += sorted((ROOT/'output/electronics/B23b').glob('*'))
    (out/'evidence_manifest.json').write_text(json.dumps(dict(scope='Artifact integrity only; no safety approval',files=[dict(file=str(p.relative_to(ROOT)),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in paths]),indent=2)+'\n')
    print('B2.3b report, candidate list, local review and evidence manifest written.')
if __name__=='__main__':main()
