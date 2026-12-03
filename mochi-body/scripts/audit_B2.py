#!/usr/bin/env python3
"""Audit the original four B2 acceptance gates, preserving all known unknowns.

Exit 0: evidence integrity OK (does NOT mean B2 complete).
Exit 1: inconsistent, missing or stale evidence.
Exit 2 with --require-complete: evidence intact but at least one freeze gate open.
"""
import argparse
import hashlib
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(root, path):
    return json.loads((root/path).read_text())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def evaluate(root=ROOT):
    bom = read(root, 'research/bom.json')
    sources = read(root, 'research/sources.json')
    power = read(root, 'config/power_B2.json')
    battery = power['selection']['battery']
    pointer_path=root/'config/B2_current_power.json'
    pointer=json.loads(pointer_path.read_text()) if pointer_path.exists() else dict(revision='B2.4',network='electronics/power_network_B24.json',native_report='reports/b24/kicad_verification.json',tests='reports/b24/charge_tests.json')
    network = read(root, pointer['network'])
    native = read(root, pointer['native_report'])
    tests = read(root, pointer['tests'])
    model = read(root, 'reports/b2_completion/component_verification.json')
    items = {r['id']:r for r in bom['items']}
    source_ids = {r['id'] for r in sources}
    integrity = []
    for folder in ('b2','b22','b23','b23b','b2_completion','charge_monitor_B2','recovery_B2','b2_sourcing'):
        for r in read(root, f'research/{folder}/download_manifest.json')['files']:
            if r['status'] == 'ARCHIVED':
                p = root/r['file']
                integrity.append(dict(check=f'archive:{r["id"]}',
                                      passed=p.is_file() and sha(p)==r['sha256']))
    for r in model['exports']:
        p = root/r['file']
        integrity.append(dict(check=r['file'],passed=p.is_file() and sha(p)==r['sha256']))
    for path, digest in model['source_hashes'].items():
        p = root/path
        integrity.append(dict(check=path,passed=p.is_file() and sha(p)==digest))
    integrity.append(dict(check='component configuration current',passed=
                         sha(root/'config/component_library_B2_completion.json')==model['config_sha256']))
    integrity.append(dict(check='network matches native report',passed=
                         sha(root/pointer['network'])==native['network_sha256']))
    for r in native['native_project_files']:
        p=root/r['file']
        integrity.append(dict(check=r['file'],passed=p.is_file() and sha(p)==r['sha256']))
    # B2.4 evidence includes the C++ implementation and fixtures. A PASS JSON
    # alone is insufficient if code or schematic has since changed.
    for r in read(root,'reports/b24/evidence_manifest.json')['files']:
        p=root/r['file']
        integrity.append(dict(check='B24:'+r['file'],passed=p.is_file() and sha(p)==r['sha256']))
    standard = sorted((r for r in items.values() if r['id'].startswith('E')),key=lambda r:r['id'])
    monitor_manifest=root/'reports/charge_monitor_B2/evidence_manifest.json'
    if monitor_manifest.exists():
        for r in json.loads(monitor_manifest.read_text())['files']:
            p=root/r['file']
            integrity.append(dict(check='CM1:'+r['file'],passed=p.is_file() and sha(p)==r['sha256']))
    session_manifest=root/'reports/charge_session_B2/evidence_manifest.json'
    if (root/'config/charge_session_B2.json').exists():
        integrity.append(dict(check='CS1 evidence manifest exists',passed=session_manifest.is_file()))
        if session_manifest.is_file():
            for r in json.loads(session_manifest.read_text())['files']:
                p=root/r['file']
                integrity.append(dict(check='CS1:'+r['file'],passed=p.is_file() and sha(p)==r['sha256']))
    ip_manifest=root/'reports/power_integration_B2/evidence_manifest.json'
    if pointer['revision']=='IP1':
        integrity.append(dict(check='IP1 evidence manifest exists',passed=ip_manifest.is_file()))
        if ip_manifest.is_file():
            for r in json.loads(ip_manifest.read_text())['files']:
                p=root/r['file'];integrity.append(dict(check='IP1:'+r['file'],passed=p.is_file() and sha(p)==r['sha256']))
    rc_manifest=root/'reports/recovery_B2/evidence_manifest.json'
    if (root/'config/recovery_B2.json').exists():
        integrity.append(dict(check='RC1 evidence manifest exists',passed=rc_manifest.is_file()))
        if rc_manifest.is_file():
            for r in json.loads(rc_manifest.read_text())['files']:
                p=root/r['file'];integrity.append(dict(check='RC1:'+r['file'],passed=p.is_file() and sha(p)==r['sha256']))
    cb_manifest=root/'reports/control_domain_B2/evidence_manifest.json'
    if (root/'config/control_domain_B2.json').exists():
        integrity.append(dict(check='CB1 evidence manifest exists',passed=cb_manifest.is_file()))
        if cb_manifest.is_file():
            for r in json.loads(cb_manifest.read_text())['files']:
                p=root/r['file'];integrity.append(dict(check='CB1:'+r['file'],passed=p.is_file() and sha(p)==r['sha256']))
    csq_manifest=root/'reports/compact_sequencer_B2/evidence_manifest.json'
    if (root/'config/compact_sequencer_B2.json').exists():
        integrity.append(dict(check='CSQ1 evidence manifest exists',passed=csq_manifest.is_file()))
        if csq_manifest.is_file():
            for r in json.loads(csq_manifest.read_text())['files']:
                p=root/r['file'];integrity.append(dict(check='CSQ1:'+r['file'],passed=p.is_file() and sha(p)==r['sha256']))
    ps_manifest=root/'reports/power_system_B2/evidence_manifest.json'
    if (root/'config/power_system_B2.json').exists():
        integrity.append(dict(check='PS1 evidence manifest exists',passed=ps_manifest.is_file()))
        if ps_manifest.is_file():
            for r in json.loads(ps_manifest.read_text())['files']:
                p=root/r['file'];integrity.append(dict(check='PS1:'+r['file'],passed=p.is_file() and sha(p)==r['sha256']))
    ps2_manifest=root/'reports/power_system_v2_B2/evidence_manifest.json'
    if (root/'config/power_system_v2_B2.json').exists():
        integrity.append(dict(check='PS2 evidence manifest exists',passed=ps2_manifest.is_file()))
        if ps2_manifest.is_file():
            for r in json.loads(ps2_manifest.read_text())['files']:
                p=root/r['file'];integrity.append(dict(check='PS2:'+r['file'],passed=p.is_file() and sha(p)==r['sha256']))
    ps3_manifest=root/'reports/power_system_v3_B2/evidence_manifest.json'
    if (root/'config/power_system_v3_B2.json').exists():
        integrity.append(dict(check='PS3 evidence manifest exists',passed=ps3_manifest.is_file()))
        if ps3_manifest.is_file():
            for r in json.loads(ps3_manifest.read_text())['files']:
                p=root/r['file'];integrity.append(dict(check='PS3:'+r['file'],passed=p.is_file() and sha(p)==r['sha256']))
    catalog_ok = (len(items)==len(bom['items']) and len(source_ids)==len(sources)
                  and all(set(r['source_ids'])<=source_ids for r in bom['items'])
                  and bom['status']=='RESEARCH_BOM_NOT_PURCHASE_RELEASE')
    pack_missing = list(battery['blockers'])
    required_pack = ('procurement_revision_confirmed','ntc_rt_table_file',
                     'ntc_reference_node','pcm_corrected_spec_file','swelling_allowance_mm',
                     'ntc_B_tolerance_fraction')
    pack_missing += [f'Unclosed field: {k}' for k in required_pack if battery.get(k) is None or battery.get(k) is False]
    for key in ('ntc_rt_table_file','pcm_corrected_spec_file'):
        if battery.get(key) and not (root/battery[key]).is_file():
            pack_missing.append(f'Missing referenced file: {key}')
    if battery.get('procurement_revision_confirmed') is not True:
        pack_missing.append('Exact supplier order revision not confirmed')
    for key in ('capacity_min_mAh','nominal_voltage_V','max_continuous_discharge_A','ntc_R25_ohm','ntc_B_K'):
        if not isinstance(battery.get(key),(float,int)) or battery[key]<=0:
            pack_missing.append(f'Missing or invalid pack rating: {key}')
    # A missing field cannot be changed into a pass merely by deleting blockers.
    power_missing = [dict(id=r['id'],state=r['state'],note=r.get('note',''))
                     for r in network['unresolved_blocks']]
    power_ready = (not power_missing and network['release_status']=='VIRTUAL_DESIGN_FROZEN'
                   and native['erc_errors']==0 and native['erc_warnings']==0
                   and tests['status']=='PASS')
    part_missing = [dict(id=r['id'],part=r['manufacturer_part'],status=r['selection_status'],
                         missing=r['unresolved']) for r in standard
                    if r['selection_status']!='FROZEN_VIRTUAL' or r['unresolved']]
    gates = [
        dict(id='B2-A1',name='统一BOM与可追踪来源',met=catalog_ok,missing=[] if catalog_ok else ['BOM/source integrity']),
        dict(id='B2-A2',name='5000mAh电池资料闭合',met=not pack_missing,missing=pack_missing),
        dict(id='B2-A3',name='可评审且设计闭合的电源方案',met=power_ready,missing=power_missing),
        dict(id='B2-A4',name='准确板型、孔位、接口和线束',met=not part_missing,missing=part_missing)
    ]
    intact = all(r['passed'] for r in integrity)
    ready = intact and all(g['met'] for g in gates)
    return dict(date=read(root,'config/stages.json')['updated'],integrity_status='PASS' if intact else 'FAIL',
                freeze_status='READY_FOR_VIRTUAL_REVIEW' if ready else 'NOT_READY',
                b2_complete_eligible=ready,safety_approval=False,manufacturing_release=False,
                gates=gates,integrity_checks=integrity,standard_parts=standard,
                power_summary=dict(revision=pointer['revision'],instances=len(network['components']),nets=native['named_nets_compared'],
                                   erc_errors=native['erc_errors'],erc_warnings=native['erc_warnings'],
                                   host_assertions=tests['checks'],fault_input_combinations=tests['fault_combinations']),
                geometry_summary=model,
                limitations=['Host assertions and ERC do not prove physical protection or a functioning charger.',
                             'Current integrated reference is not product-released; default charge authorization remains DNP.',
                             'New component models are not integrated into P0.2 assemblies.',
                             'Professional review and physical tests remain B7; no safety approval is issued.'])


def assert_stage_claim(data, root=ROOT):
    stage = next(s for s in data['stages'] if s['id']=='B2')
    if stage['status']=='complete':
        result=evaluate(root)
        if not result['b2_complete_eligible']:
            raise ValueError('B2 cannot be marked complete: original freeze gates/evidence are still open')


def write_report(result, root=ROOT):
    out = root/'reports/b2_completion'
    out.mkdir(parents=True,exist_ok=True)
    (out/'acceptance.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    met=sum(g['met'] for g in result['gates'])
    p=result['power_summary']
    lines=[f'# B2完整验收审计 · {result["date"]}','',
           f'**B2未完成：原始四项验收条件中{met}项满足，{4-met}项仍开放。** 文件一致性为{result["integrity_status"]}，虚拟冻结为{result["freeze_status"]}。未改变验收要求，不按文件数或测试断言数换算完成率。','',
           '本轮补充了真实元件证据、独立CAD及可执行验收门槛；未完成的电源硬件工作仍属于本项目待实现事项，不全部归因于厂家。','',
           '| 原始验收项 | 结论 |','|---|---|']
    lines += [f'| {g["id"]} {g["name"]} | {"满足" if g["met"] else "未满足"} |' for g in result['gates']]
    lines += ['','## 本轮新增交付','',
              '- Pololu官方尺寸PDF、钻孔DXF及族STEP，带原始URL、大小与SHA256；新增Huawen电池规格书及来源说明。',
              '- 15处孔位在STEP/DXF间对应，其中2安装孔、4电源焊接孔、9排针孔；生成2份可重导入STEP和工程孔位图。',
              '- 更新统一BOM的E09来源与几何事实；当前候选型号和原外观尺寸保持。',
              '- 三种电池比较、逐件选型矩阵、实际待实现电路任务及自动冻结检查。','',
              '- [CM1独立检测基线](B2_charge_monitor_review.md)：5个IC、7页原理图；238组条件电阻故障场景发现13组伪正常观察输出。后续已接入IP1，独立文件保留为基线。','',
              '- [CS1独立本地确认锁存基线](B2_charge_session_review.md)：12个IC、7页原理图。其健康/请求接口已在IP1中接入门电路；本地确认仍不证明USB物理拔线。','',
              '- [IP1当前参考合图](B2_power_integration_review.md)连接主电源、检测、锁存、阶段请求/超时及三路驱动。初始180nF的7组早超时已保留，330nF候选按声明条件复检；79IC架构仍需成本/空间与故障收敛。','',
              '- [RC1恢复供电评估](B2_recovery_review.md)：独立USB优先MUX候选、IP1双重启动阻断、196处电池域引脚清单及请求契约；未接入主电源，恢复充电未实现，保留掉压/启动压力反例。','',
              '- [CB1控制域迁移与核算](B2_control_domain_review.md)：190处迁移、5处真实电池保留、1处CE上拉改接USB；独立40页分支保留ERC1错误/4警告，RRC4仍DNP。辅助源未冻结，保证最大电流仍未知；当前主电源仍为IP1。','',
              '- [CSQ1紧凑时序收敛评估](B2_compact_sequencer_review.md)：1颗LTC2937IUHE#PBF+16颗安全/确认/恢复门替换47IC分立充控，总IC从80降至50（-37.5%）、AON IC从72降至42、启动超150mA组数从36降至21/135；R39/RIP1/RRC4/RRC5均DNP，保留ERC1错误/4警告，辅助源与电池恢复许可仍待闭合。','',
              '- [PS1拆分辅助供电、I2C隔离与主机分支评估](B2_power_system_review.md)：U5专供CC（峰值13.13mA），新增UAUX1(TLV704)+UAUX2(TPS2553 RILIM=210kΩ)将控制域浪涌硬钳位≤150mA（两路超150mA均降至0/135，最坏软充1.203ms）；新增TCA9406(3.3V≤5.0V/关机高阻≤2µA)与3路TPS2553主机保护分支；56IC/32页，MAIN_5V两警告合法消除（ERC1错/2警告），TLV704 4.48V/35℃压差、VBUS TVS与电池恢复许可仍待闭合。','',
              '- [PS2端口TVS、屏蔽泄放与零警告收敛](B2_power_system_v2_review.md)：新增USB-C外壳1MΩ||4.7nF Y/2kV RC泄放、12V截止VBUS_TVS钳位（V_C_max≤19.9V低于TPS259470 23V与TLV704 24V上限）及TMP390远端热滞回审计；256实例/56IC/33页，原生KiCad ERC首次收敛至1错/0警告（唯一错误为已声明DNP隔离域RRC4）；20V持续滥用保险丝、具体TVS料号、TLV704低压差与LP954896外部资料仍待闭合。','',
              '- [PS3零压差LDO、20V熔断与RRC1130电池集成](B2_power_system_v3_review.md)：按用户批准接入已归档原厂件——TI TPS7B8133QDGNRQ1（40V/45V，150mA/150℃压差≤650mV，4.48V下+530mV裕量）、Bourns SF-1206F300-2 3A快断熔断器 + Vishay SMBJ12A 20V滥用协同、德国RRC1130认证硬壳电池（P/N 110019，3.80V/3810mAh/<60mΩ，IEC62133/UL2054/CCC）与RRC-MC11-90-2座；258实例/56IC/34页，原生KiCad ERC维持1错（RRC4 DNP）/0警告，R39/RIP1/RRC4/RRC5继续DNP。','',
              '## 当前电源证据与限制','',
              f'当前{p["revision"]}包含{p["instances"]}个候选/契约实例和{p["nets"]}个网络；原生ERC为{p["erc_errors"]}错误/{p["erc_warnings"]}警告。声明检查为{p["host_assertions"]}条、源故障场景为{p["fault_input_combinations"]}组；这是不同检查口径，不能解释为硬件覆盖率。历史C++及独立子电路证据继续保留。','',
              '**尚无可工作充电电路闭合结论。** [IP1参考合图](B2_power_integration_review.md)已连接主电源、检测、锁存和三路门驱动；公共故障、异步电气、准确电池及79IC参考架构的成本/空间仍开放，RIP1及R39保持DNP。不能把本地确认称为USB物理拔线，也不能把门电路合图当成安全批准。', '',
              '| 电源未实现/未闭合块 | 当前状态 |','|---|---|']
    lines += [f'| {r["id"]} | {r["state"]} |' for r in result['gates'][2]['missing']]
    lines += ['','## 电池缺口','']+[f'- {v}' for v in result['gates'][1]['missing']]
    lines += ['','电池替代比较见[JSON](../research/b2_completion/battery_candidates.json)。Huawen文件由厂家编写、TI论坛用户托管，最低容量4800mAh；有更明确的PCM恢复/B值公差，也仍缺NTC返回和曲线/当前订货证明，因此未替换现候选。','',
              '## 标准版逐件选型矩阵','',
              '下表直接来自统一BOM；芯片/族板/旧装配尺寸不会自动升级为准确在售模块尺寸。E16/E17分别是机芯/电池表面遥测测点。','',
              '| ID/型号 | 已核对事实 | 尚缺内容 |','|---|---|---|']
    for r in result['standard_parts']:
        lines.append(f'| {r["id"]} {r["manufacturer_part"]} | {r["verified_parameters"]} | {r["unresolved"]} |')
    lines += ['','## CAD、重建与验收门槛','',
              '新增族STEP实测包络约40.640×15.240×5.485mm，含电位器，不把它当作固定输出F5的完整装配上限。PDF孔/边公差已入参数；DXF单位未声明，通过1600×600mil板框校准为英寸。旧P0.2装配及干涉结果没有覆盖这些新增几何。','',
              '- [CAD参数](../config/component_library_B2_completion.json) · [脚本](../cad/build_component_library_B2_completion.py) · [孔位图](../output/cad/components_B2_completion/pololu_drill_view.svg)',
              '- [族STEP](../output/cad/components_B2_completion/pololu_U3V70x_FAMILY_VENDOR.step) · [PCB STEP](../output/cad/components_B2_completion/pololu_U3V70x_PCB_15_HOLES.step)',
              '- [机械验证JSON](b2_completion/component_verification.json) · [验收JSON](b2_completion/acceptance.json) · [设计任务关闭条件](../docs/B2_closure_actions.md)',
              '', '运行 `.venv/bin/python scripts/run_B2_review.py`重跑本轮审查；不联网、不安装软件。正常退出只表示文件/声明检查通过。运行 `.venv/bin/python scripts/audit_B2.py --require-complete`，存在开放验收项时退出码为2；不得将其改为PASS以交付。', '',
              '仅把stages.json改成complete也会被阶段校验拒绝。虚拟冻结资格仍不是安全或生产批准。电池/充电专业评审和温升等实测继续在B7保留；未购买硬件、未联系厂家、未修改Brain。','']
    (root/'reports/B2_completion_review.md').write_text('\n'.join(lines))
    # Compact local review hub, using real generated geometry and existing drawings.
    esc=html.escape
    cards=''.join(f'<article><strong>{esc(g["id"])}</strong><h2>{esc(g["name"])}</h2><p>{"满足" if g["met"] else "未满足"}</p></article>' for g in result['gates'])
    links=[('../reports/B2_completion_review.md','完整审计和逐件矩阵'),('../research/BOM.md','统一BOM'),
           ('B2_POWER_INTEGRATION_REVIEW.html','IP1当前参考合图'),
           ('B2_RECOVERY_REVIEW.html','RC1独立恢复供电评估'),
           ('B2_CONTROL_DOMAIN_REVIEW.html','CB1控制域迁移与电流核算'),
           ('B2_COMPACT_SEQUENCER_REVIEW.html','CSQ1紧凑时序收敛与双路径评估'),
           ('B2_POWER_SYSTEM_REVIEW.html','PS1拆分辅助供电、I2C隔离与主机分支评估'),
           ('B2_POWER_SYSTEM_V2_REVIEW.html','PS2端口TVS、屏蔽RC与零警告收敛'),
           ('B2_POWER_SYSTEM_V3_REVIEW.html','PS3零压差LDO、20V熔断与RRC1130电池集成'),
           ('B2_CHARGE_SESSION_REVIEW.html','CS1本地确认会话锁存'),
           ('B2_CHARGE_MONITOR_REVIEW.html','CM1关机充电检测前端与反例'),
           ('B24_POWER_REVIEW.html','当前电源原理图与契约'),('../docs/B2_closure_actions.md','剩余设计与外部资料'),
           ('cad/components_B2_completion/pololu_U3V70x_FAMILY_VENDOR.step','原厂族STEP'),
           ('cad/components_B2_completion/pololu_U3V70x_PCB_15_HOLES.step','参数化PCB STEP')]
    document='''<!doctype html><html lang="zh-CN"><meta charset="utf-8"><title>Mochi Body B2完整审计</title>
<style>body{font:16px/1.65 system-ui,sans-serif;color:#243047;background:#f7f6f0;max-width:1080px;margin:48px auto;padding:24px}h1{font-size:34px}h2{font-size:18px}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px}article{background:white;padding:18px;border-radius:12px;border:1px solid #d4d9d0}strong{color:#6b4c12}.notice{padding:20px;background:#fff0ce;border-radius:12px}img{width:100%;background:white;margin-top:24px}a{color:#1e5d66}li{margin:8px 0}</style>
<h1>Mochi Body · B2完整验收审计</h1><p>2026-11-29 / 维持原始外观及尺寸 / Wi-Fi与BLE标准版</p>
<p class="notice"><b>'''+f'B2虚拟冻结资格：{esc(result["freeze_status"])}；{met}项满足，{4-met}项开放。'+'''</b> 文件一致性通过不表示电路可工作，也不表示安全批准。实际未闭合工作以完整报告为准。</p>
<div class="cards">'''+cards+'''</div><h2>本轮补齐的实际几何</h2><p>15孔在原厂STEP/DXF间交叉核对，仅红色2孔用于安装。族STEP含电位器，仍需匹配固定输出F5版本。原整机装配尚未更新。</p><img src="cad/components_B2_completion/pololu_drill_view.svg" alt="Pololu原厂资料对应孔位工程图"><ul>'''
    document+=''.join(f'<li><a href="{esc(u)}">{esc(label)}</a></li>' for u,label in links)
    document+='</ul><p>重建：.venv/bin/python scripts/run_B2_review.py。严格验收门槛：scripts/audit_B2.py --require-complete；当前应退出2。</p></html>'
    (root/'output/B2_REVIEW.html').write_text(document)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--require-complete',action='store_true')
    args=parser.parse_args()
    result=evaluate()
    write_report(result)
    print(json.dumps(dict(integrity=result['integrity_status'],freeze=result['freeze_status'],
                          gates_met=sum(g['met'] for g in result['gates']),gates_total=4,
                          safety_approval=False)))
    if result['integrity_status']!='PASS':
        print(json.dumps([x for x in result['integrity_checks'] if not x['passed']]))
        raise SystemExit(1)
    if args.require_complete and not result['b2_complete_eligible']:
        raise SystemExit(2)


if __name__=='__main__':
    main()
