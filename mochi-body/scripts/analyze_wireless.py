#!/usr/bin/env python3
"""Conditional energy/current/thermal calculations with explicit assumptions."""
import json,itertools,math
from pathlib import Path
import numpy as np

ROOT=Path(__file__).resolve().parents[1]

def main():
    cfg=json.loads((ROOT/'config/wireless_analysis.json').read_text());t=cfg['thermal']
    runtime=[]
    for variant,mode,i,usable,eta in itertools.product(['wifi_ble','lte_eval'],['idle','voice'],range(3),cfg['usable_energy_fractions'],cfg['lte_regulator_efficiency_scenarios']):
        draw=cfg['body_battery_power_W'][mode][i]
        if variant=='lte_eval':draw+=cfg['lte_module_average_input_W'][mode][i]/eta
        runtime.append({'variant':variant,'mode':mode,'load_index':i,'usable_fraction':usable,'eta_lte':eta,'battery_W':draw,'conditional_runtime_h':cfg['battery_nominal_Wh']*usable/draw})
    p=cfg['peak_budget'];peaks=[]
    for v,body_i,(label,cell_i) in itertools.product(p['vcell_scenarios_V'],p['body_5V_current_scenarios_A'],p['supply_capability_scenarios_A'].items()):
        power=5*body_i/p['conversion_efficiency']+p['modem_voltage_V']*cell_i/p['conversion_efficiency']
        peaks.append({'network_variant':label,'vcell_V':v,'assumed_body_5V_A':body_i,'modem_supply_capability_budget_A':cell_i,'battery_current_budget_A':power/v})
    rows=[];max_residual=0
    for variant,mode,ambient,structure,scenario in itertools.product(['wifi_ble','lte_eval'],t['node_heat_W'],t['ambient_C'],['sealed','vented'],t['scenarios']):
        names=['battery','charger','logic_boost']+(['lte'] if variant=='lte_eval' else [])+['shell']
        ix={n:i for i,n in enumerate(names)};n=len(names);A=np.zeros((n,n));q=np.zeros(n)
        for a,b,g in t['edges_W_K']:
            if a not in ix or b not in ix:continue
            g*=scenario['coupling_scale'];i,j=ix[a],ix[b]
            A[i,i]+=g;A[j,j]+=g;A[i,j]-=g;A[j,i]-=g
        s=scenario
        resistance=(s['plush_thickness_mm']/1000)/(s['effective_k_W_mK']*s['area_m2'])+1/(s['h_W_m2K']*s['area_m2'])
        A[ix['shell'],ix['shell']]+=1/resistance
        if structure=='vented':
            for node,g in t['extra_ambient_conductance_if_vented_W_K'].items():
                if node in ix:A[ix[node],ix[node]]+=g*s['coupling_scale']
        for node in names:
            if node!='shell':q[ix[node]]=t['node_heat_W'][mode][node][s['power_index']]
        rise=np.linalg.solve(A,q);temperatures={node:float(ambient+rise[i]) for node,i in ix.items()}
        residual=float(np.max(np.abs(A@rise-q)));max_residual=max(max_residual,residual)
        assert np.all(rise>=-1e-8) and residual<1e-8
        rows.append({'variant':variant,'mode':mode,'ambient_C':ambient,'structure':structure,'scenario':s['id'],
                     'heat_inputs_W':{node:float(q[i]) for node,i in ix.items()},'conditional_node_C':temperatures,
                     'shell_to_ambient_R_K_W':resistance,'linear_extrapolation_caution':max(temperatures.values())>t['linear_model_caution_above_C']})
    result={'status':'CONDITIONAL_SENSITIVITY_NOT_REAL_TEMPERATURE_PREDICTION','input_status':cfg['status'],
            'thermal_cases':rows,'runtime_scenarios':runtime,'peak_current_budgets':peaks,
            'numerical_balance_max_residual_W':max_residual,'professional_and_physical_validation_required':True}
    (ROOT/'reports/wireless_power_thermal.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    lines=['# 无线版电流、续航与热敏感性分析','',
           '**所有结果均是给定假设下的计算，不是实测温升或CFD结果，不用于安全放行。** 参数完整存于 `config/wireless_analysis.json`。不确定性包括实际模块型号、网络覆盖、平均负载、电池内阻、材料、接触热阻、通风阻力。','',
           '## 电流预算','',
           'LTE-only 2A / GSM-capable 3A来自EC200U硬件手册5.2的电源能力要求；不是平均功耗，也不把BB与RF引脚表中的数值简单相加。主机5V支路0.5/1.0/1.6A是明确的并发负载压力情景，不是SG90厂家电流。换算计入两支路转换效率。','',
           '| 场景 | 电池电压 | 主机5V支路 | 换算电池侧预算 |','|---|---:|---:|---:|']
    for r in peaks:
        if r['vcell_V'] in [3.0,3.7] and r['assumed_body_5V_A']==1.6:
            lines.append(f"| {r['network_variant']} | {r['vcell_V']:.1f} V | 1.6 A（假设） | {r['battery_current_budget_A']:.2f} A |")
    lines+=['','低电压并发预算可能超过当前候选PCM资料的3–5A过流范围。该范围不是额定持续放电保证，不能据此选保险丝。必须取得真实组包、转换器、接头及线束额定值。采用独立可关闭3.8V升降压支路；裸模块不接5V，也不能依赖单节电池在整个SOC范围直接满足3.3V下限。','',
            '瞬态还须验证 `ΔV≈I·R路径 + I·ESR + L·di/dt + ∫(I负载−I调节器)dt/C`；不可只加一个未经测试的电容值就声明抗峰值电流通过。','',
            '## 条件续航范围','',
            '标称18.5Wh乘以0.65/0.8/0.9可用比例，再除以假设电池侧平均功率。下表为所有给定情景的范围，**不是实际续航承诺或统计置信区间**。','',
            '| 版本 | 模式 | 条件小时范围 |','|---|---|---:|']
    for variant,mode in itertools.product(['wifi_ble','lte_eval'],['idle','voice']):
        values=[r['conditional_runtime_h'] for r in runtime if r['variant']==variant and r['mode']==mode]
        lines.append(f'| {variant} | {mode} | {min(values):.2f}–{max(values):.2f} |')
    lines+=['','## 集总热网络','',
            '求解 `G·(T−Tamb)=Q`。节点为电池、充电板、主控/屏幕/功放/升压组合、LTE（扩展版）和外壳。外壳到环境热阻采用 `t/(k·A)+1/(h·A)`。节点耦合、等效导热率、有效面积、自然对流系数和通风增益全部是假设。LTE电输入全部视为局部热是保守情景，未测量RF辐射能量分配。','',
            f'计算 {len(rows)} 组：两版本×三环境温度×三模式×封闭/通风×三组不确定参数。最大数值能量平衡残差 {max_residual:.2e}W仅证明线性方程求解，不证明物理模型正确。','',
            '下表仅显示35℃环境下的电池/充电板/LTE节点。`*`表示任一节点超过60℃，自然对流/辐射/保护行为已可能明显非线性，应看作风险指示，不当作可信实际最高温度。','',
            '| 版本 | 工况 | 结构 | 参数情景 | 电池℃ | 充电板℃ | LTE℃ |','|---|---|---|---|---:|---:|---:|']
    for r in rows:
        if r['ambient_C']!=35:continue
        tc=r['conditional_node_C'];mark=' *' if r['linear_extrapolation_caution'] else ''
        lines.append(f"| {r['variant']} | {r['mode']} | {r['structure']} | {r['scenario']}{mark} | {tc['battery']:.1f} | {tc['charger']:.1f} | {tc['lte']:.1f} |" if 'lte' in tc else f"| {r['variant']} | {r['mode']} | {r['structure']} | {r['scenario']}{mark} | {tc['battery']:.1f} | {tc['charger']:.1f} | — |")
    lines+=['','关机充电情景将主机和LTE热源设为0；软件不能为了App在线而擅自让其常开。扩展版无源结构仍改变导热路径，因此零LTE耗散不代表热模型与标准版完全相同。','',
            '12/16mm填充对应假想改版敏感性，当前CAD已有局部越界。自然通风的数值收益只在所假定的额外导热支路存在时成立；真实毛绒堵塞可能使其退化至封闭情景。','',
            '结论：现有证据不足以确认4G版在原外观内的温升和续航可接受。先取得模块各制式/弱信号真实电流和电池/材料数据，再校准热网络或进行CFD，并保留专业评审及实物受控测试。']
    (ROOT/'reports/wireless_power_thermal.md').write_text('\n'.join(lines)+'\n')
    print(json.dumps({'thermal_cases':len(rows),'runtime_cases':len(runtime),'peak_cases':len(peaks),'max_balance_residual_W':max_residual}))

if __name__=='__main__':main()
