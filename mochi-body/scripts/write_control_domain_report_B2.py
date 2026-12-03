#!/usr/bin/env python3
"""Publish CB1's retained electrical error and conditional current ledger."""
import hashlib
import html
import json
import os
from pathlib import Path
import subprocess

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'reports/control_domain_B2'


def main():
    cfg=json.loads((ROOT/'config/control_domain_B2.json').read_text());r=json.loads((OUT/'checks.json').read_text());n=r['native']
    assert r['status']=='CHECKS_PASS_DESIGN_OPEN'
    assert n['network_sha256']==hashlib.sha256((ROOT/'electronics/control_domain_B2.json').read_bytes()).hexdigest()
    target=ROOT/'output/electronics/control_domain_B2'
    runtime=Path.home()/'.cache/codex-runtimes/codex-primary-runtime/dependencies/node';env=os.environ.copy();env['NODE_PATH']=str(runtime/'node_modules')
    subprocess.run([str(runtime/'bin/node'),str(ROOT/'scripts/render_kicad_previews_B22.cjs'),str(target)],cwd=ROOT,env=env,capture_output=True,text=True,check=True,timeout=180)
    report=ROOT/'reports/B2_control_domain_review.md'
    lines=[f'# B2控制域连接与电流核算 · CB1 · {cfg["date"]}','',
      '**CB1是带未装配隔离连接的候选分支。当前主电源仍为IP1。没有闭合恢复充电，尚无可靠的控制域最大电流或辅助源选型冻结结论。**','',
      '## 已完成的连接分类','',
      '全部196处原VBAT_PROT端点逐项分类并导出CSV；没有全局替换电池测量节点。候选连接变化已进入独立可编辑KiCad工程，IP1/RC1历史工程未改写。','',
      '| 类别 | 数量 | 候选处理 |','|---|---:|---|',
      '| 真实电池连接 | 5 | U1 BAT两脚、J2 P+、R11欠压测量上端及C5电池旁路保留VBAT_PROT |',
      '| CE缺省禁止上拉 | 1 | R22改接VUSB_3V3，配合原USB供电U32；实际充电默认/瞬态仍待验证 |',
      '| 控制供电/参考/激励 | 190 | 移至AON_CTRL_CANDIDATE；远端温控供电通过现有线束随迁移 |','',
      '其中U7的VDD/MR迁移，但R11继续感知真实电池；UCS1/UCS2的INA+是控制域存活资格，并非电芯电压检测，随控制电源迁移。电池保护板、TS/NTC及充电BAT路径没有旁路。三项负向检查拒绝把BAT/测量节点换成辅助源，以及擅自装配隔离连接。','',
      f'原生网表：{n["instances"]}个实例、{r["IC_count"]}个IC、{n["named_nets"]}个命名网络、40页。新增1个MUX使分支达到80IC，**不是已精简的产品架构**；现有79IC的成本/空间问题继续开放。','',
      '## 原生检查仍有电源错误','',
      f'KiCad {n["version"]}逐引脚网表相符；ERC **{n["erc_errors"]}错误/{n["erc_warnings"]}警告**。错误为控制域电源输入未被驱动，报告中以U7 VDD代表该域，与RRC4隔离连接保持DNP一致。保留该错误，没有规则豁免、忽略项或虚构AON电源标志。4条主负载/机壳接口警告同样保留。',
      '', 'RRC4、RIP1及R39均不装配。缺省装配不会给迁移控制域供电，也不能充电或运行。预算计算采用明确的“隔离连接未来闭合、USB为控制域供电”的假设；ERC连通性检查与负载压力计算不是可工作电路证明。旧IP1的740项检查及其动态结果不能自动升级为CB1时序证据。','',
      '## 逐件电流账本与规格条件','',
      f'已列出{r["AON_IC_count"]}个控制域IC、{r["direct_USB_IC_count"]}个直接USB控制IC。由各器件资料表电流样本相加得到AON {r["AON_base_IC_table_samples_A"]*1000:.3f}mA、USB直接IC {r["USB_base_IC_table_samples_A"]*1000:.3f}mA；**这只是有条件的表格样本和，不是整机静态电流，也不是保证上限**。主充电器、两个eFuse、精密限流器及LDO/MUX自身的状态电流不能混进这份IC逻辑账本后称为整机耗电。',
      '', '关键限制逐项保留在[IC账本](control_domain_B2/IC_current_ledger.csv)和[参数](../config/control_domain_B2.json)：','',
      '- LVC的ICC=10µA有规定输入/输出负载条件；单个输入位于VCC−0.6V时，相关器件另列ΔICC。将500µA乘以多个非电源轨输入是本轮压力外推，不是厂家保证的多输入公式或真实同时工况。',
      '- TPS3808的6µA来自规定的6.5V/开路/非复位条件；MR内部上拉按70k最小值另作全低压力计算，CT、复位和其它状态电流仍需核实。',
      '- TMP390的1µA是1.62–3.3V范围的平均电流最大值，不能覆盖4.2V电池供电；250µA启动及135µA转换为典型值，不能冒充峰值最大值。',
      '- TLV7044为每通道电流，四通道必须乘4；TLV6700的分电压表格点不证明整个3.0–4.2V范围的所有状态。',
      '- TUSB320的70µA是特定4.5V UFP条件下的典型值，当前3.3V供电的最坏值资料仍缺。LDO/MUX额外留量与逻辑活动电容均注明为假设。','',
      '## 压力计算与保留问题','',
      f'按真实连接识别出{r["LVC_nonrail_endpoint_count"]}处LVC信号输入端点。{r["current_pressure_rows"]}组电流压力行同时列出电阻支路、MR电流、输入漏电、活动及ΔICC；USB选中时的组合结果约为{r["USB_selected_pressure_min_A"]*1000:.2f}–{r["USB_selected_pressure_max_A"]*1000:.2f}mA。低值也包含“其它端全部按低电平”支路叠加，**不是测得或必然可达的待机下限**；高值仍不是保证上限。原20mA假设不能覆盖这些压力输入。',
      '',f'迁移负载加MUX输出电容的标称和为{r["nominal_mux_and_load_capacitance_F"]*1e6:.1f}µF；USB直接输出节点另有{r["nominal_direct_USB_capacitance_F"]*1e6:.1f}µF。C5的10µF留在真实电池端，未误算成辅助源要启动充电的电容。电容有效值、ESR、直流偏压、温度与分布寄生仍未确定。',
      '',f'电容倍率0.5/1/1.2、上升0.5/1.3/5ms及负载组合形成{r["startup_rows"]}组启动压力；其中{r["startup_over_150mA_pressure_rows"]}组超过现有TLV704的150mA额定输出。计算总值范围约{r["startup_pressure_min_A"]*1000:.1f}–{r["startup_pressure_max_A"]*1000:.1f}mA，不是示波波形或SPICE。1.3ms只参考MUX特定工况典型值，0.5/5ms是压力假设；相互级联软启动不能据此视为已验证。',
      '',f'另计算{r["thermal_rows"]}组LDO功耗与热阻压力（25/30/35℃环境，100/200/400K/W假设）。它们只是线性功耗与假设热阻乘积，不能当作毛绒整机温升、实测结温或B4完整工况验证。未把厂家评估板热阻直接套入玩偶。','',
      '## 辅助源决定','',
      '**暂不批准把原TLV704同时扩展为整个迁移控制域电源。** 150mA额定值不能覆盖全部声明启动压力；即便某些行低于150mA，也尚缺全温压差、有效电容、热与峰值边界。现有资料的1.1V dropout最大值限定在100mA和25℃，不是35℃或150mA的保证。',
      '', '候选方向为保留CC独立供电，并为控制域采用可核验启动/限流的独立支路，或在实现紧凑时序块后重新缩小需求。厂家[TPS7A26页面](https://www.ti.com/product/TPS7A26)提供500mA但仅18V输入范围，不能直接当作当前24V级原始USB耐受路径的替换。这里仅记录比较：未选定准确订货件、未画入CB1、未录价格；还需独立上游保护与启动电流控制，不能放到依赖自身许可的CHG_IN之后。','',
      '## 完成与待完成边界','',
      '已完成：196端点分类与候选原生连接、逐件账本、当前20mA假设复核、启动/热压力输入和错误保留。尚未完成：保证最大电流、辅助源选型、实际上电/掉电/回灌、CB1动态时序、准确电池恢复许可与实现、79IC精简及真实PCB/机械/散热。原B2验收仍为1项满足、3项开放。专业评审和实体测试仍在B7。','',
      '- [原理图预览](../output/B2_CONTROL_DOMAIN_REVIEW.html) · [可编辑KiCad](../electronics/kicad_control_domain_B2/mochi_control_domain_B2.kicad_pro)',
      '- [迁移清单](control_domain_B2/migration_plan.csv) · [网络](../electronics/control_domain_B2.json) · [检查及保留问题](control_domain_B2/checks.json)',
      '- [电流压力](control_domain_B2/current_pressure.csv) · [启动压力](control_domain_B2/startup_pressure.csv) · [LDO热压力](control_domain_B2/LDO_thermal_pressure.csv)',
      '- [现有官方PDF提取与哈希](../research/control_domain_B2/source_manifest.json) · [当前主电源IP1](B2_power_integration_review.md)','',
      '```sh','.venv/bin/python scripts/prepare_control_sources_B2.py','.venv/bin/python scripts/build_control_domain_B2.py',
      '.venv/bin/python scripts/build_kicad_control_domain_B2.py','.venv/bin/python scripts/check_control_domain_B2.py',
      '.venv/bin/python scripts/write_control_domain_report_B2.py','```','',
      '本轮未安装软件、采购/连接硬件、联系供应商或修改Brain；原始外观与尺寸约束保持。','']
    report.write_text('\n'.join(lines))
    figures=''.join(f'<figure><a href="electronics/control_domain_B2/{html.escape(p.name)}"><img loading="lazy" src="electronics/control_domain_B2/{html.escape(p.with_suffix(".png").name)}" alt="{html.escape(p.stem)}"></a><figcaption>{html.escape(p.stem)}</figcaption></figure>' for p in sorted(target.glob('*.svg')))
    page=ROOT/'output/B2_CONTROL_DOMAIN_REVIEW.html'
    page.write_text('''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Mochi CB1控制供电候选</title><style>body{font:16px/1.7 system-ui;background:#faf6ed;color:#283d43;margin:32px auto;max-width:1350px;padding:24px}.note{background:#ffe2b0;padding:20px;border-radius:12px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:16px}figure{margin:0;background:white;padding:10px}img{width:100%}a{color:#12646a}</style><h1>CB1 · 控制域迁移与电流核算</h1><p class="note"><b>候选分支保留ERC 1错误/4警告。RRC4、RIP1及R39保持DNP，控制域隔离未供电。</b> 当前主电源仍为IP1；40页310实例/80IC的分支不代表已完成精简或恢复充电。</p><p>196处端点：5处保留真实电池、1处CE上拉接USB、190处迁移控制供电。电流结果是压力账本，保证最大值未知；150mA辅助源尚未获批准。</p><p><a href="../reports/B2_control_domain_review.md">报告、错误与电流边界</a> · <a href="../electronics/kicad_control_domain_B2/mochi_control_domain_B2.kicad_pro">可编辑工程</a> · <a href="B2_REVIEW.html">完整B2验收</a></p><main>'''+figures+'</main></html>')
    files=[ROOT/p for p in ['config/control_domain_B2.json','electronics/control_domain_B2.json','electronics/power_integration_B2.json','electronics/recovery_B2.json',
        'scripts/prepare_control_sources_B2.py','scripts/build_control_domain_B2.py','scripts/build_kicad_control_domain_B2.py','scripts/check_control_domain_B2.py','scripts/write_control_domain_report_B2.py',
        'scripts/build_kicad_power_integration_B2.py','scripts/build_kicad_power_B24.py','scripts/build_kicad_power_B23.py','scripts/build_kicad_power_B22.py','scripts/build_kicad_charge_session_B2.py','scripts/build_kicad_charge_monitor_B2.py','scripts/kicad_network_review.py']]
    files += [report,page]
    for folder in [OUT,target,ROOT/'electronics/kicad_control_domain_B2',ROOT/'research/control_domain_B2']:
        files += [p for p in folder.rglob('*') if p.is_file() and p.name!='evidence_manifest.json']
    for s in json.loads((ROOT/'research/control_domain_B2/source_manifest.json').read_text())['sources']:files.append(ROOT/s['file'])
    (OUT/'evidence_manifest.json').write_text(json.dumps(dict(scope='CB1 conditional wiring/load audit; retained ERC error, no safety approval',files=[dict(file=str(p.relative_to(ROOT)),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(set(files))]),indent=2)+'\n')
    print(json.dumps(dict(report=str(report.relative_to(ROOT)),ERC=[n['erc_errors'],n['erc_warnings']],current_main='IP1',source_frozen=False)))


if __name__=='__main__':main()
