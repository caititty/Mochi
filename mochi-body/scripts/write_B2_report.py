#!/usr/bin/env python3
"""Render B2 electrical screening figures and review report from explicit inputs."""
import csv
import json
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from analyze_power_B2 import ntc_resistance

ROOT = Path(__file__).resolve().parents[1]


def main():
    cfg = json.loads((ROOT/'config/power_B2.json').read_text())
    result = json.loads((ROOT/'reports/b2/power_screening.json').read_text())
    library = json.loads((ROOT/'research/b2/component_library.json').read_text())
    bom = json.loads((ROOT/'research/bom.json').read_text())
    out = ROOT/'output/previews'; out.mkdir(exist_ok=True)
    plt.rcParams.update({'font.family':'DejaVu Sans','font.size':10,'axes.spines.top':False,
                         'axes.spines.right':False,'figure.facecolor':'#faf8f2','axes.facecolor':'#faf8f2'})
    fig, axes = plt.subplots(1,2,figsize=(12,4.8),layout='constrained')
    ts = np.linspace(-10,70,600)
    for ax, charger in zip(axes,['BQ25895','BQ25606']):
        ax.axvspan(0,45,color='#e0e9df',alpha=.65,label='Pack published 0-45 C charging range')
        subset = [n for n in cfg['ntc_analysis']['networks'] if n['charger']==charger]
        for n, color in zip(subset,['#a76e46','#536d9b']):
            rr = np.array([ntc_resistance(t,10000,3380) for t in ts])
            rp = 1/(1/rr+1/n['bottom_ohm'])
            label = '103AT reference divider' if 'reference' in n['id'] else 'B3380 project candidate'
            ax.plot(ts,rp/(n['top_ohm']+rp),label=label,color=color,lw=2)
        thresholds = cfg['ntc_analysis']['comparators'][charger]
        for name in ['cold_stop','hot_stop']:
            q=thresholds[name][1];ax.axhline(q,color='#777f78',ls='--',lw=.9)
            ax.text(67,q+.011,name.replace('_',' '),ha='right',fontsize=9)
        ax.set(xlim=(-10,70),ylim=(.2,.9),xlabel='NTC temperature (C), single-Beta model',
               ylabel='TS / REGN voltage ratio',title=charger)
        ax.legend(loc='lower left',fontsize=8,frameon=False)
    fig.suptitle('B2 NTC matching: electrical model only, no thermal-lag or hardware validation',fontsize=13)
    fig.savefig(out/'B2_ntc_comparison.png',dpi=180);plt.close(fig)

    current = list(csv.DictReader((ROOT/'reports/b2/current_screening.csv').open()))
    fig, axes = plt.subplots(1,3,figsize=(12,4.6),layout='constrained')
    for ax, radio in zip(axes,['none','LTE_only','GSM_capable']):
        grid=np.array([[next(float(r['conditional_battery_A']) for r in current
                             if r['radio']==radio and float(r['vcell_V'])==v
                             and float(r['host_5V_A'])==i and float(r['efficiency'])==.85)
                        for i in [.5,1,1.6]] for v in [3,3.3,3.7,4.2]])
        img=ax.imshow(grid,cmap='YlOrRd',vmin=0,vmax=8,aspect='auto')
        for y in range(4):
            for x in range(3):
                ax.text(x,y,f'{grid[y,x]:.2f}'+('*' if grid[y,x]>3 else ''),ha='center',va='center',
                        color='white' if grid[y,x]>5 else '#27352d',fontsize=12)
        ax.set(xticks=range(3),xticklabels=['0.5','1.0','1.6'],yticks=range(4),yticklabels=['3.0','3.3','3.7','4.2'],
               xlabel='Host 5V current assumption (A)',ylabel='Pack voltage scenario (V)',
               title={'none':'Wi-Fi/BLE budget','LTE_only':'LTE supply budget: 3.8V x 2A','GSM_capable':'GSM supply budget: 3.8V x 3A'}[radio])
    fig.colorbar(img,ax=axes,label='Conditional pack current (A)',shrink=.8)
    fig.suptitle('85% conversion assumption; * exceeds 3A continuous rating. Pulse permission unknown.',fontsize=12)
    fig.savefig(out/'B2_current_screening.png',dpi=180);plt.close(fig)

    lines=['# B2.1 标准版选型与电源审查 · 2026-11-28','',
           '**本轮技术调研与条件校核已交付，B2阶段仍未验收。** 未采购硬件、未新增软件；未修改Brain。本轮没有用元件库替换已交付整机装配，也没有给出电气安全或可生产结论。未执行原理图ERC或SPICE仿真。','',
           f'当前统一BOM为{len(bom["items"])}条；新增23项厂家/原作者技术资料，归档有文件头/格式检查及SHA-256。订货价格没有重新报价，不以缺项推算整机成本。','',
           '## 本轮决定与证据','',
           '| 项目 | 已取得的证据 | 决定及未闭合项 |','|---|---|---|',
           '| 电池 | LP954896公开图纸明确PCM、10kΩ±1%/B3380 NTC、5000mAh最小及3A持续放电 | 替换旧DNK调研候选；网页/图纸的线规与充电电流冲突，B值容差/R-T表、PCM恢复电压疑点、NTC返回节点与膨胀/脉冲数据尚缺，不能采购放行 |',
           '| 充电 | BQ25895与自主式BQ25606手册/EVM原理图可检查 | 保留BQ25895作为优先IC候选，现成模块未选；关机充电默认值、硬件限流和完整原理图未闭合 |',
           '| USB-C | GCT USB4105-GF-A有原厂B4图；TUSB320LAI有CC检测资料 | 仅5V sink候选；不将连接器额定值当源授予电流，入口ESD/限流/回灌仍待设计 |',
           '| 机芯/电池遥测 | TMP117数据手册、独立硬件开关TMP390资料 | 增加E17电池表面遥测候选，避免加载TS网络；固定/热耦合/阈值未设计，尚未进入P0.2装配 |','',
           '资料入口：[BOM](../research/BOM.md)、[归档及哈希](../research/b2/download_manifest.json)、[电源架构](../electronics/power_architecture_B2.md)、[原始参数](../config/power_B2.json)。','',
           '## 机械资料收敛','',
           '| 对象 | 可复核内容 | B3需处理 |','|---|---|---|',
           '| Waveshare族板 | PCB63.3×25.4×1.6mm、四个Ø2孔；孔距59.7×21.8mm；原厂STEP含排针高度约13.35mm | N16R8订货版本对应关系、插头/支架/工具和回灌；不能只用裸WROOM尺寸 |',
           '| MAX98357A | 原厂Eagle板框17.78×19.05mm且无机械通孔；原厂STEP高度2.5701mm | 公开模型与商品页/预焊端子版本不一致，禁止将该高度当最新装配上限或新增螺丝孔 |',
           '| MAX17048 | 原厂Eagle25.40×20.32mm、两Ø2.54孔；STEP高度6.37mm | 商品页公差/修订与线束待匹配；不可默认整机大电流经JST-PH穿过小板 |',
           '| LP954896 | 图纸本体上限97×48.5×9.8mm，线长50±3mm，无接头 | 本体上限不含膨胀/老化、布线与接头；不能用更窄电池就宣称机芯深度已解决 |',
           '| DFR0030 | 原厂原理图确认TTP223-BA6，板框22×30mm | 明显大于原16×12mm预算；孔位/高度未闭合，要重新布局或另选可溯源板 |','',
           '元件库提供6个STEP，全部在生成时重新导入并检查有效性/包络。来源、原作者归属和限制见[元件库记录](../research/b2/component_library.json)及[检查报告](b2/component_library_verification.json)。参数在[component_library_B2.json](../config/component_library_B2.json)，脚本在[build_component_library_B2.py](../cad/build_component_library_B2.py)。','',
           '**P0.1/P0.2整机仍是旧选型基线**，新增E17、触摸板变化和电池/端子细节尚未回写。107.5mm机芯深度超过90mm目标、12/16mm填充冲突仍未解决，不能沿用旧几何零交叠宣称新选型装得下。','',
           '## NTC与充电边界条件计算','',
           '使用`R(T)=R25·exp(B·(1/T−1/T25))`和TS分压关系。公开图纸没有B容差和R-T表，因此±1/3/5%仅为敏感性假设；没有包含传感器热滞后、自热、引线泄漏或实际安装温差。','',
           '| 电阻网络 | 名义冷停℃ | 名义热停℃ | B±1%假设下冷停范围℃ | 同情景热停范围℃ |','|---|---:|---:|---:|---:|']
    for n in result['ntc_networks']:
        bounds=n['beta_tolerance_scenarios'][1]['trip_bounds_C'];fmt=lambda a:f'{a[0]:.2f}～{a[1]:.2f}'
        lines.append(f'| {n["id"]} | {n["nominal_trip_C"]["cold_stop"]:.2f} | {n["nominal_trip_C"]["hot_stop"]:.2f} | {fmt(bounds["cold_stop"])} | {fmt(bounds["hot_stop"])} |')
    lines += ['',
              'BQ25895的5.97k/44.7k候选在该假设下有电气窗口余量，不能替代未知B容差或热耦合验证；它还有独立的热启动边界，名义37.41℃，不能把热停与可开始充电温度混为一谈。BQ25606名义2～42℃解需要负并联电阻，故不能用相同两电阻拓扑获得该窗口。','',
              '图中全部曲线使用B3380近似；“103AT reference divider”仅表示沿用其参考电阻值，不表示模拟了103AT本身。','',
              '![NTC电气条件比较](../output/previews/B2_ntc_comparison.png)','',
              'BQ25895上电默认2.048A略高于冲突资料中保守采用的2.0A比较上限；不能依靠主控关机前写入0.512A保证下一次插电。输入功率上界研究与硬件限制尚未变成可验证的电路。BQ25606低电流候选1.1kΩ在手册条件及电阻1%角点下约0.511～0.722A；该芯片10h计时器、冷温降额和弱USB源可能导致充电不完整，未承诺充满时间。','',
              '## 并发电流筛查','',
              '3A是候选包持续额定，不是建议工作点；4～4.5A是PCM过流检测范围，不能当作许可脉冲。未知脉冲曲线时，超3A情景没有被证明可接受。','',
              '| 压力预算 | 情景数 | 超过3A持续额定 |','|---|---:|---:|']
    for radio,r in result['current_by_radio'].items():lines.append(f'| {radio} | {r["cases"]} | {r["over_continuous_ceiling"]} |')
    lines += ['',
              '矩阵使用4个电池电压×3个主机5V电流假设×3个转换效率×3种无线供电能力预算，共108组。LTE 2A/GSM 3A是模块电源能力要求，不是平均语音电流；低于3A的算术结果也未覆盖全部走线、电池内阻和真实负载阶跃。','',
              '![电池侧电流条件预算](../output/previews/B2_current_screening.png)','',
              '结果不支持默认把该3A包用于4G并发峰值。候选修改路径：限制动作与音频/网络并发、优化效率、或选有NTC和更高真实额定值的同空间组包；这些都必须重新验证空间、供电、续航与热，不能扩大外观来跳过约束。','',
              '原始结果：[完整JSON](b2/power_screening.json)、[108行情景CSV](b2/current_screening.csv)。本轮没有新增CFD或实测温升，B4既有集总热模型也没有用新选型冒充校准。','',
              '## B2剩余验收门槛','',
              '1. **BODY-001**：厂家澄清准确订货图纸、NTC返回节点/R-T/B容差、PCM恢复电压、线束/接头及老化最大尺寸；不发送询价，不采购。可交给用户的[资料澄清清单](../docs/B2_supplier_questions.md)已整理。',
              '2. **BODY-002**：完成板级电源原理图、准确器件及默认/失效行为，证明关机充电、电流识别、TS和独立硬件否决不会被绕过；当前只是候选架构。',
              '3. **BODY-003**：匹配真实模块修订；INMP441板型、SG90完整安装/电流数据、屏幕订货选项、端子/线束仍未闭合。',
              '4. B3接收新元件库后重排并复检；B4接收真实输入后重算。B2不能标为已完成，当前已完成的是B2.1资料归档和条件方案审查。','']
    (ROOT/'reports/B2_selection_review.md').write_text('\n'.join(lines))
    print('B2 review and two figures written.')


if __name__=='__main__':main()
