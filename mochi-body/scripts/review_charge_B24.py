#!/usr/bin/env python3
"""Publish CE wiring checks, executable-contract evidence and open gaps."""
from pathlib import Path
from html import escape
from urllib.parse import quote
import hashlib,json,csv
ROOT=Path(__file__).resolve().parents[1]
def main():
    out=ROOT/'reports/b24';source=ROOT/'electronics/power_network_B24.json';d=json.loads(source.read_text());p={c['ref']:c for c in d['components']}
    native=json.loads((out/'kicad_verification.json').read_text());tests=json.loads((out/'charge_tests.json').read_text())
    audit=json.loads((ROOT/'research/b24/pin_audit.json').read_text());spec={s['part']:s for s in audit['specifications']};checks=[]
    def ck(n,v):checks.append(dict(check=n,passed=bool(v)))
    ck('source current in native report',native['network_sha256']==hashlib.sha256(source.read_bytes()).hexdigest())
    for c in d['components']:
        if c.get('part') in spec:ck(c['ref']+' manufacturer pins',c['pin_names']==spec[c['part']]['pins'])
    for s in spec.values():ck(s['part']+' source SHA',hashlib.sha256((ROOT/s['file']).read_bytes()).hexdigest()==s['sha256'])
    ck('CE pullup in battery domain',p['R22']['pins']=={'1':'VBAT_PROT','2':'CHG_CE_N'} and p['R22']['value_ohm']==47000)
    ck('CE and path controls separated',p['U3']['pins']['3']=='CHARGE_PATH_ALLOW_HW' and p['U32']['pins']['2']=='CHARGE_CE_ALLOW_HW')
    ck('CE default pulldown',p['R68']['pins']=={'1':'CHARGE_CE_ALLOW_HW','2':'GND'})
    ck('host tests pass',tests['status']=='PASS' and tests['fault_combinations']==256)
    ck('ERC violations retained',native['erc_errors']==0 and native['erc_warnings']==4 and native['erc_exclusions_empty'] and native['erc_ignored_checks_empty'])
    ck('not released',not d['manufacturing_release'] and not d['review_approved'] and not d['hardware_implemented'])
    ck('14 native pages',len(list((ROOT/'output/electronics/kicad_B24').glob('*.svg')))==14)
    failures=[x['check'] for x in checks if not x['passed']]
    result=dict(status='FAIL' if failures else 'CHECKS_PASS_DESIGN_OPEN',scope='CE connectivity/source identity and host-contract evidence only',checks=checks,failures=failures,
        ce_screening=dict(sink_budget_A=4.2/(47000*.99)+1e-6,off_voltage_lower_V=3.0-(10e-6+1e-6)*47000*1.01,
        note='Conditional arithmetic with table leakage/test conditions; PCB/charger leakage and all power transitions require validation.'))
    (out/'charge_review_checks.json').write_text(json.dumps(result,indent=2)+'\n')
    with (out/'candidate_instances.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=['ref','part','role','value_ohm','source_ids','unit_price']);w.writeheader()
        for c in d['components']:w.writerow(dict(ref=c['ref'],part=c['part'],role=c['role'],value_ohm=c.get('value_ohm',''),source_ids=','.join(c['source_ids']),unit_price=''))
    text=f'''# B2.4 充电时序契约与CE电路候选 · 2026-11-29

**本轮交付为可执行宿主机契约和CE电路候选，B2仍未冻结。** 没有GPIO、实际源/电压检测器、关机控制电源、独立硬件会话锁存、SPICE或实物验证；输入/通路/CE许可没有真实驱动，默认下拉关闭。没有安装软件、购买硬件或修改Brain及原外观。

## 修改与验证

- 分离U2输入开关、U3精密限流通路和充电器CE许可。U32为SN74LVC1G06DBVR开漏反相器，/CE由R22的47kΩ上拉至电池域，避免USB控制电源下电时同时失去上拉；R68下拉保证未驱动时不主动拉低CE。
- 按TUSB320 GPIO模式表：OUT1/OUT2=HH为未连接Default，HL为已连接Default，LH为1.5A，LL为3A；仅后两者可进入源资格。仍需独立确认UFP、VBUS、电源和本地健康，不可只看OUT2。[厂家手册](../research/b2/sources/tusb320lai.pdf) 第13页表3。
- 新宿主机模型先确认源资格，再分别等待受保护输入、充电输入稳定，最后允许CE拉低。测试夹具使用300ms资格、100ms稳定、2000ms超时、200ms真实拔出确认；这些是合成测试值，不是可发布参数。
- 使能后温控/电池/限流/控制电源/源角色或电流声明异常、轨电压丢失、数据过期及时间回退会关闭输出并锁存。正常信号恢复不能解除锁存；需本地新鲜输入确认USB缺席及电压已低，持续满足拔出时间后重新资格。短暂缺席或只有逻辑拔出不够。
- 保留旧B2.2模型的反例：使能后电流声明降级，再恢复1.5A，会在未拔插时再次充电。新模型将该情景锁存到真实拔出。旧模型文件和历史证据保持不变。
- 源代码：[模型](../firmware/body/include/charge_sequence_model.hpp)、[测试](../firmware/body/tests/charge_sequence_checks.cpp)。本轮编译通过256组故障输入组合及边界/超时/降级/恢复检查，报告共{tests['checks']}项断言（含重复场景建立断言），不是安全覆盖率。[测试结果](b24/charge_tests.json)、[实际执行轨迹](b24/charge_trace.csv)。

## 电路文件

[可编辑工程](../electronics/kicad_B24/mochi_power_B24.kicad_pro) · [网络JSON](../electronics/power_network_B24.json) · [原生网表/ERC](b24/kicad_verification.json) · [图纸评审](../output/B24_POWER_REVIEW.html) · [159个候选/契约实例](b24/candidate_instances.csv)

159个实例、103个网络，14张原生页面；实际ERC为0错误/4条未关闭警告，仍是CHASSIS_TBD、MAIN_5V的标签问题，没有豁免。厂家引脚对照与网表一致性不验证器件物理功能。

## CE电平的条件筛查

资料复用[B232](../research/b22/sources/sn74lvc1g06.pdf) 第6页及[B209](../research/b2/sources/bq25895.pdf) 电气表；[厂家订货入口](https://www.ti.com/product/SN74LVC1G06/part-details/SN74LVC1G06DBVR)，价格/库存不作为已确认采购信息。

取电池3.0～4.2V、47kΩ±1%、门Ioff 10µA及BQ输入漏电1µA作条件算术：拉低预算约{result['ce_screening']['sink_budget_A']*1e6:.2f}µA，低于门在100µA测试条件；门的VOL最大0.1V与BQ VIL 0.4V有名义裕量。关断高电平下界约{result['ce_screening']['off_voltage_lower_V']:.3f}V，高于BQ VIH 1.3V。但BQ漏电表有特定上拉条件，不能直接推广到所有电池电压；PCB漏电、掉电瞬态、残余输入电容与回灌仍待闭合，不能据此放行。

## 仍缺什么

1. 将三路许可契约落实到关机仍工作的独立硬件控制，设计检测器、去抖/滞回及会话锁存。模型没有部署到ESP32；当前ESP32关机意味着它无法执行此模型。
2. 配合BQ的默认寄存器、DPDM、看门狗、DPM和保护链时序验证。CE关闭只禁止充电，不代表BQ内部SYS功率路径被断开。
3. 完成I2C断电隔离、VBUS/CC保护及实际负载分支；继承B2.3b的芯片卡正常、单芯片失电、动态健康证明和低压接口缺口。
4. 电池版本/NTC返回节点与PCM疑点、准确板型/线束/被动件、空间及电热仍未定型。关机充电中BLE实时状态依然未实现。新增电路尚未回写整机CAD，外观尺寸未扩大。

运行复现（Body目录，使用现有环境）：

```sh
.venv/bin/python scripts/build_charge_network_B24.py
.venv/bin/python scripts/test_charge_sequence.py
.venv/bin/python scripts/build_kicad_power_B24.py
.venv/bin/python scripts/run_kicad_power_checks_B24.py
.venv/bin/python scripts/review_charge_B24.py
```

PNG另用工具说明中的已有Node/Sharp脚本，参数为`output/electronics/kicad_B24`。电池、充电及温升仍保留专业评审与实物测试。
'''
    report=ROOT/'reports/B24_charge_review.md';report.write_text(text)
    cards=[]
    for f in sorted((ROOT/'output/electronics/kicad_B24').glob('*.png')):
        url='electronics/kicad_B24/'+quote(f.name);svg='electronics/kicad_B24/'+quote(f.with_suffix('.svg').name)
        cards.append(f'<figure><a href="{svg}"><img src="{url}" alt="{escape(f.stem)}"></a><figcaption>{escape(f.stem)}</figcaption></figure>')
    page=ROOT/'output/B24_POWER_REVIEW.html';page.write_text('''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Mochi B2.4充电候选</title><style>body{max-width:1400px;margin:32px auto;padding:24px;background:#f7f5ef;font:16px/1.7 system-ui}.note{background:#fff0d8;padding:20px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:20px}figure{margin:0;background:white;padding:12px}img{width:100%}</style><h1>B2.4 充电时序与CE候选</h1><p class="note">宿主机契约及候选电路；独立硬件控制、实际检测/锁存未实现，不能用于接线或生产。256组故障输入组合检查通过；原生ERC仍有4条警告。</p><p><a href="../reports/B24_charge_review.md">报告与限制</a> · <a href="../electronics/kicad_B24/mochi_power_B24.kicad_pro">可编辑工程</a></p><main>'''+''.join(cards)+'</main></html>')
    paths=[source,report,page,out/'charge_review_checks.json',out/'charge_tests.json',out/'charge_trace.csv',out/'kicad_verification.json',out/'kicad_erc.json',out/'candidate_instances.csv',ROOT/'research/b24/pin_audit.json',ROOT/'firmware/body/include/charge_sequence_model.hpp',ROOT/'firmware/body/tests/charge_sequence_checks.cpp']
    paths += [ROOT/'scripts'/s for s in ['build_charge_network_B24.py','test_charge_sequence.py','build_kicad_power_B24.py','run_kicad_power_checks_B24.py','review_charge_B24.py']]
    paths += [ROOT/x['file'] for x in native['native_project_files']]
    (out/'evidence_manifest.json').write_text(json.dumps(dict(scope='Review artifact integrity only',files=[dict(file=str(f.relative_to(ROOT)),sha256=hashlib.sha256(f.read_bytes()).hexdigest()) for f in paths]),indent=2)+'\n')
    print(json.dumps(dict(status=result['status'],checks=len(checks),failures=failures)))
    if failures:raise SystemExit(1)
if __name__=='__main__':main()
