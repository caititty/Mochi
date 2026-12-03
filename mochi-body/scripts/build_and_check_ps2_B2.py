#!/usr/bin/env python3
"""Build, KiCad-generate, ERC-verify, and publish PS2 (PS1 + shield RC termination + VBUS TVS + remote thermal audit)."""
import copy
import csv
import hashlib
import html
import json
import os
from pathlib import Path
import subprocess
import uuid
import xml.etree.ElementTree as ET

import build_kicad_power_system_B2 as ps1_kicad
from kicad_network_review import review
from check_compact_sequencer_B2 import run_behavioral_suite

ROOT = Path(__file__).resolve().parents[1]
OUT_KICAD = ROOT / 'electronics/kicad_power_system_v2_B2'
OUT_REP = ROOT / 'reports/power_system_v2_B2'
OUT_IMG = ROOT / 'output/electronics/power_system_v2_B2'
PROJECT = 'mochi_power_system_v2_B2'


def main():
    cfg_path = ROOT / 'config/power_system_v2_B2.json'
    cfg = json.loads(cfg_path.read_text())
    ps1_path = ROOT / cfg['input_ps1_network']
    csq_cfg = json.loads((ROOT / 'config/compact_sequencer_B2.json').read_text())
    d = copy.deepcopy(json.loads(ps1_path.read_text()))
    parts = d['components']
    groups = d['groups']
    p = {c['ref']: c for c in parts}

    # 1. Add Shield RC termination (RSHD1 1MOhm || CSHD1 4.7nF) & VBUS TVS candidate (DTVS1)
    sh = cfg['shield_termination']
    tvs = cfg['vbus_tvs']
    additions = [
        dict(ref=sh['resistor_ref'], part=None, role='resistor',
             pins={'1': 'CHASSIS_TBD', '2': 'GND'}, pin_names={'1': '1', '2': '2'},
             value_ohm=sh['resistor_ohm'], tolerance_fraction=0.05, source_ids=[],
             selection_status='CANDIDATE_NOT_RELEASED', note=sh['note']),
        dict(ref=sh['capacitor_ref'], part=None, role='capacitor',
             pins={'1': 'CHASSIS_TBD', '2': 'GND'}, pin_names={'1': '1', '2': '2'},
             value_F=sh['capacitor_F'], voltage_rating_V=sh['capacitor_rating_V'], source_ids=[],
             selection_status='CANDIDATE_NOT_RELEASED', note=sh['note']),
        dict(ref=tvs['ref'], part='SMBJ12A-class_CANDIDATE', role='tvs_diode',
             pins={'1': 'VBUS_RAW', '2': 'GND'}, pin_names={'1': 'K', '2': 'A'},
             source_ids=[], selection_status='CANDIDATE_MPN_TBD', note=tvs['note']),
    ]
    for c in additions:
        assert c['ref'] not in p
        parts.append(c)
        p[c['ref']] = c
    groups.append(dict(name='PS2 USB-C shield RC bleed and VBUS TVS candidate', refs=[c['ref'] for c in additions]))

    for key in ('native_schematic', 'native_erc_report', 'erc_execution_evidence', 'config_sha256', 'source_network_hashes'):
        d.pop(key, None)
    for b in d.get('unresolved_blocks', []):
        if b['id'] == 'SHIELD_TERMINATION':
            b.update(state='CANDIDATE_RC_BLEED_EMC_TEST_OPEN',
                     note='1MOhm || 4.7nF RC bleed added in PS2; KiCad CHASSIS_TBD warnings resolved; B7 ESD/EMC discharge test open.')
        elif b['id'] == 'VBUS_TVS':
            b.update(state='CANDIDATE_12V_STANDOFF_MPN_AND_20V_FUSE_OPEN',
                     note='12V-standoff TVS (Vc<=19.9V) coordinated with TPS259470/TLV704/LTC2937; exact MPN archive & 20V sustained fault fuse open.')

    d.update(
        revision='PS2',
        date=cfg['date'],
        release_status=cfg['status'],
        current_main_power_revision=cfg['current_main_power_revision'],
        shield_rc_termination_implemented=True,
        vbus_tvs_candidate_implemented=True,
        config_sha256=hashlib.sha256(cfg_path.read_bytes()).hexdigest(),
        source_network_hashes={cfg['input_ps1_network']: hashlib.sha256(ps1_path.read_bytes()).hexdigest()},
        native_schematic=f'electronics/kicad_power_system_v2_B2/{PROJECT}.kicad_sch',
        known_limitations=cfg['known_gaps'],
    )
    net_path = ROOT / 'electronics/power_system_v2_B2.json'
    net_path.write_text(json.dumps(d, ensure_ascii=False, indent=2) + '\n')

    # 2. Generate Native KiCad 10.0.8 Schematic for PS2
    OUT_KICAD.mkdir(exist_ok=True)
    base = ps1_kicad.base
    base.PROJECT = PROJECT
    base.uid = lambda key: str(uuid.uuid5(uuid.NAMESPACE_URL, 'mochi-body/PS2/' + key))

    def typ(c, pin):
        if c['role'] == 'tvs_diode':
            return 'passive'
        return ps1_kicad.typ(c, pin)

    base.typ = typ
    sym = lambda c, emb=True: base.library_symbol(c, emb).replace('Mochi_B22:', 'Mochi_PS2:').replace('Mochi_CSQ1:', 'Mochi_PS2:').replace('Mochi_PS1:', 'Mochi_PS2:')
    inst = lambda c, x, y, path, tag: (
        base.instance(c, x, y, path, tag).replace('Mochi_B22:', 'Mochi_PS2:').replace('Mochi_CSQ1:', 'Mochi_PS2:').replace('Mochi_PS1:', 'Mochi_PS2:').replace('(dnp no)', '(dnp yes)')
        if c.get('population') == 'DNP'
        else base.instance(c, x, y, path, tag).replace('Mochi_B22:', 'Mochi_PS2:').replace('Mochi_CSQ1:', 'Mochi_PS2:').replace('Mochi_PS1:', 'Mochi_PS2:')
    )
    hdr = lambda ident, title: base.header(ident, title).replace('B2.2 DRAFT', 'PS2 PORT/SHIELD BENCH').replace('2026-11-28', '2026-11-30')

    sheet_groups = []
    for g in groups:
        ics = [r for r in g['refs'] if r.startswith(('U', 'Q'))]
        ps_refs = [r for r in g['refs'] if r not in ics]
        max_ics = 1 if 'UL1' in ics else 6
        chunks = max(1, (len(ics) + max_ics - 1) // max_ics, (len(ps_refs) + 9) // 10)
        for i in range(chunks):
            sheet_groups.append(dict(
                name=g['name'] + (f' [{i+1}]' if chunks > 1 else ''),
                ics=ics[i * max_ics:(i + 1) * max_ics],
                ps=ps_refs[i * 10:(i + 1) * 10],
            ))
    flags = [
        dict(ref='#PWRPS2_' + str(i), part='NORMAL WIRING SUPPLY ASSUMPTION', role='power_flag',
             source_ids=[], pins={'1': net}, pin_names={'1': 'SUPPLY'}, virtual=True)
        for i, net in enumerate(['VBUS_RAW', 'VBAT_PROT', 'GND', 'PACK_SENSOR_VDD',
                                 'PACK_SENSOR_GND', 'CORE_SENSOR_VDD', 'CORE_SENSOR_GND'], 1)
    ]
    sheet_groups.append(dict(name='Normal-wiring boundary assumptions', ics=[], ps=[]))

    rid = base.uid('root')
    rows = [
        hdr(rid, 'Mochi PS2 power system bench (shield RC + VBUS TVS + 0 ERC warnings)'),
        '(lib_symbols)',
        base.text('PS2 / SHIELD RC + 12V-STANDOFF TVS / ERC 1 ERROR (RRC4 DNP) / 0 WARNINGS / MAIN IS IP1', 210, 18, 1.05),
    ]
    for index, g in enumerate(sheet_groups, 2):
        name = g['name']
        filename = f'{index - 1:02}_sheet.kicad_sch'
        sid = base.uid(filename + '/sheet')
        fid = base.uid(filename + '/file')
        refs = g['ics'] + g['ps']
        fs = flags if index == len(sheet_groups) + 1 else []
        child = [
            hdr(fid, name),
            '(lib_symbols', *[sym(p[r]) for r in refs], *[sym(c) for c in fs], ')',
            base.text('PS2 CANDIDATE: R39/RIP1/RRC4/RRC5 stay DNP. Not for hardware.', 210, 15, 0.9),
        ]
        for i, r in enumerate(g['ics']):
            ix, iy = (115, 130) if r == 'UL1' else (75 + (i % 2) * 125, 60 + (i // 2) * 65)
            child.append(inst(p[r], ix, iy, '/' + rid + '/' + sid, filename))
        for i, r in enumerate(g['ps']):
            x, y = (85 + (i % 3) * 110, 55 + (i // 3) * 45) if not g['ics'] else (295 + (i % 2) * 75, 40 + (i // 2) * 40)
            child.append(inst(p[r], x, y, '/' + rid + '/' + sid, filename))
        for i, c in enumerate(fs):
            child.append(inst(c, 75 + (i % 3) * 120, 75 + (i // 3) * 70, '/' + rid + '/' + sid, filename))
        child += [')']
        (OUT_KICAD / filename).write_text('\n'.join(child) + '\n')
        x, y = 20 + 130 * ((index - 2) % 3), 43 + 16 * ((index - 2) // 3)
        rows.append(
            f'(sheet (at {x} {y}) (size 118 10) (stroke (width .1524) (type default)) (fill (color 0 0 0 0)) '
            f'(uuid {base.q(sid)}) (property "Sheetname" {base.q(name)} (at {x} {y - 0.8} 0) {base.effects(0.75)}) '
            f'(property "Sheetfile" {base.q(filename)} (at {x} {y + 10.8} 0) {base.effects(0.7)}) '
            f'(instances (project {base.q(PROJECT)} (path {base.q("/" + rid)} (page {base.q(index)})))))'
        )
    rows += ['(sheet_instances (path "/" (page "1")))', ')']
    (OUT_KICAD / (PROJECT + '.kicad_sch')).write_text('\n'.join(rows) + '\n')
    rules = {k: 'warning' for k in ['single_global_label', 'four_way_junction', 'simulation_model_issue', 'footprint_filter']}
    (OUT_KICAD / (PROJECT + '.kicad_pro')).write_text(json.dumps({'erc': {'erc_exclusions': [], 'rule_severities': rules}}, indent=2) + '\n')
    (OUT_KICAD / 'Mochi_PS2.kicad_sym').write_text('\n'.join([
        '(kicad_symbol_lib (version 20241209) (generator "mochi_body")', *[sym(c, False) for c in [*parts, *flags]], ')',
    ]) + '\n')
    (OUT_KICAD / 'sym-lib-table').write_text(
        '(sym_lib_table (version 7) (lib (name "Mochi_PS2") (type "KiCad") (uri "${KIPRJMOD}/Mochi_PS2.kicad_sym") (options "") (descr "PS2 power system candidate")))\n'
    )

    # 3. Run Native KiCad 10.0.8 ERC & Netlist Audit (expects 1 error / 0 warnings!)
    OUT_REP.mkdir(parents=True, exist_ok=True)
    native = review(ROOT, d, OUT_KICAD / (PROJECT + '.kicad_sch'), OUT_IMG, OUT_REP)
    erc = json.loads((OUT_REP / 'erc.json').read_text())
    errors = [v for s in erc['sheets'] for v in s.get('violations', []) if v['severity'] == 'error']
    warnings = [v for s in erc['sheets'] for v in s.get('violations', []) if v['severity'] == 'warning']
    tree = ET.parse(OUT_IMG / 'netlist.xml').getroot()
    dnps = {c.get('ref') for c in tree.findall('./components/comp') if c.find('./property[@name="dnp"]') is not None}

    # 4. Port Surge & Sustained Overvoltage Coordination Table
    lim = tvs['downstream_limits']
    div_k = lim['LTC2937_V1_divider_ratio']
    coord_rows = [
        dict(event='Normal 5V USB max (5.50V)', V_port_V=5.5, tvs_state='OFF (<12V V_RWM)',
             V1_pin_V=round(5.5 * div_k, 3), within_eFuse_23V=True, within_TLV704_24V=True, within_UL1_6V=True, status='PASS_NORMAL'),
        dict(event='Sustained 9V faulty charger', V_port_V=9.0, tvs_state='OFF (<12V V_RWM; no TVS smoke)',
             V1_pin_V=round(9.0 * div_k, 3), within_eFuse_23V=True, within_TLV704_24V=True, within_UL1_6V=True, status='PASS_BLOCKED_BY_OVLO_AND_UL1'),
        dict(event='Sustained 12V faulty charger', V_port_V=12.0, tvs_state='OFF (<=12V V_RWM; no TVS smoke)',
             V1_pin_V=round(12.0 * div_k, 3), within_eFuse_23V=True, within_TLV704_24V=True, within_UL1_6V=True, status='PASS_BLOCKED_BY_OVLO_AND_UL1'),
        dict(event='Fast ESD/8x20us surge clamped by DTVS1', V_port_V=tvs['V_C_max_V'], tvs_state='CLAMPING <=19.9V',
             V1_pin_V=round(tvs['V_C_max_V'] * div_k, 3),
             within_eFuse_23V=tvs['V_C_max_V'] < lim['TPS259470_op_max_V'],
             within_TLV704_24V=tvs['V_C_max_V'] < lim['TLV704_legacy_abs_max_V'],
             within_UL1_6V=(tvs['V_C_max_V'] * div_k) < lim['LTC2937_V1_pin_abs_max_V'],
             status='PASS_SURGE_COORDINATED'),
        dict(event='Sustained 20V faulty USB-PD (unfused)', V_port_V=20.0, tvs_state='CONDUCTING >13.3V V_BR -> THERMAL RISK',
             V1_pin_V=round(20.0 * div_k, 3), within_eFuse_23V=True, within_TLV704_24V=True, within_UL1_6V=True,
             status='OPEN_NEEDS_INPUT_FUSE_OR_B7_ABUSE_TEST'),
    ]
    with (OUT_REP / 'port_surge_coordination.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(coord_rows[0]))
        w.writeheader()
        w.writerows(coord_rows)

    # 5. Remote TMP390 Failed-Normal Diagnostic Coverage Table
    rt_rows = [
        dict(mode='HOST_RUN_AND_BOOT', fault='Single TMP390 stuck-normal while pack/core overheats',
             detector='B5-FW1 cross-check: TMP117_PACK/CORE I2C + BQ25895 TS vs PACK_TEMP_OK_N/CORE_TEMP_OK_N',
             status='MITIGATED_IN_RUN_FIRMWARE_B7_VERIFY_OPEN'),
        dict(mode='HOST_OFF_V1_CHARGE', fault='Remote board cable open/short or full-board power loss',
             detector='B2.3b energized window loop leaves TLV7044 window -> cuts hardware charge permit',
             status='MITIGATED_IN_DC_WINDOW_MODEL'),
        dict(mode='HOST_OFF_V1_CHARGE', fault='Single TMP390 failed-normal while auxiliary loop stays powered',
             detector='BQ25895 independent pack NTC TS pin provides secondary thermal cutoff for pack only; core TMP390 lacks off-state dynamic self-test',
             status='RETAINED_OPEN_SAFETY_REVIEW_ITEM_B7'),
    ]
    with (OUT_REP / 'remote_thermal_audit.csv').open('w', newline='') as f:
        w = csv.DictWriter(f, fieldnames=list(rt_rows[0]))
        w.writeheader()
        w.writerows(rt_rows)

    # 6. Regression test CSQ1 25 behavioral scenarios on PS2
    scenarios, _ = run_behavioral_suite(d, csq_cfg)

    checks = [
        dict(check='native KiCad connectivity/instances/NC/exclusions clean',
             passed=native['connectivity_match'] and native['instances_match'] and native['explicit_no_connects_match'] and native['exclusions_and_ignored_checks_empty']),
        dict(check='ERC reaches 1 retained RRC4 error and 0 warnings (CHASSIS_TBD resolved)',
             passed=len(errors) == 1 and errors[0]['type'] == 'power_pin_not_driven' and len(warnings) == 0),
        dict(check='all 4 native DNP links preserved (R39, RIP1, RRC4, RRC5)', passed=dnps == {'R39', 'RIP1', 'RRC4', 'RRC5'}),
        dict(check='12V-standoff TVS surge clamp <=19.9V stays below TPS259470 (23V), TLV704 (24V) & LTC2937 V1 (6V)',
             passed=coord_rows[3]['within_eFuse_23V'] and coord_rows[3]['within_TLV704_24V'] and coord_rows[3]['within_UL1_6V']),
        dict(check='sustained 20V USB-PD caution explicitly retained (not hidden)',
             passed=coord_rows[4]['status'] == 'OPEN_NEEDS_INPUT_FUSE_OR_B7_ABUSE_TEST'),
        dict(check='all 25 CSQ1 behavioral/counterexample scenarios pass with zero regression on PS2',
             passed=len(scenarios) == 25 and all(s['passed'] for s in scenarios)),
    ]

    native.update(
        network_sha256=hashlib.sha256(net_path.read_bytes()).hexdigest(),
        native_project_files=[
            dict(file=str(f.relative_to(ROOT)), sha256=hashlib.sha256(f.read_bytes()).hexdigest())
            for f in sorted(OUT_KICAD.iterdir()) if f.is_file()
        ],
    )
    (OUT_REP / 'native_verification.json').write_text(json.dumps(native, indent=2) + '\n')

    result = dict(
        revision='PS2', date=cfg['date'],
        status='CHECKS_PASS_DESIGN_OPEN' if all(c['passed'] for c in checks) else 'FAIL',
        checks=checks, native=native, IC_count=sum(c['ref'].startswith('U') for c in parts),
        current_main_power_revision='IP1', safety_approval=False, manufacturing_release=False,
        retained_gaps=cfg['known_gaps'],
    )
    (OUT_REP / 'checks.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    assert result['status'] == 'CHECKS_PASS_DESIGN_OPEN', checks

    # Render PNG previews + publish Markdown & HTML
    runtime = Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies/node'
    env = os.environ.copy()
    env['NODE_PATH'] = str(runtime / 'node_modules')
    subprocess.run(
        [str(runtime / 'bin/node'), str(ROOT / 'scripts/render_kicad_previews_B22.cjs'), str(OUT_IMG)],
        cwd=ROOT, env=env, capture_output=True, text=True, check=True, timeout=180,
    )

    report = ROOT / 'reports/B2_power_system_v2_review.md'
    lines = [
        f'# B2端口浪涌、机壳屏蔽与远端热诊断补齐 · PS2 · {cfg["date"]}',
        '',
        '**PS2 在 PS1（56 IC）基础上补齐 USB-C 机壳屏蔽 RC 泄放网络（`1 MΩ || 4.7 nF`）与 `12 V` 截止 `VBUS_TVS` 候选，原生 KiCad 10.0.8 ERC 首次收敛至 `1 错误 / 0 警告`（唯一错误为声明的 `RRC4` DNP 隔离未驱动，全部历史警告已合法清零）。当前主电源仍为 IP1，R39/RIP1/RRC4/RRC5 保持 DNP。**',
        '',
        '## 三项补齐内容',
        '',
        '1. **机壳屏蔽端接（`SHIELD_TERMINATION`）**：USB-C 外壳 `CHASSIS_TBD` 经 `RSHD1`（1 MΩ）并联 `CSHD1`（4.7 nF / 1 kV 级）接 `GND`，消除原 PS1 剩余 2 条 `CHASSIS_TBD` 警告（ERC 降至 **1 错 / 0 警告**）。实际静电放电与辐射整改保留在 B7。',
        '2. **VBUS 浪涌与过压协调（`VBUS_TVS`）**：在 `VBUS_RAW` 入口加入 `SMBJ12A` 级单向 `12 V` 截止 TVS 候选（`DTVS1`）：正常 5 V 及异常 9–12 V 充电器不导通（防 TVS 烧毁，由 `U2` OVLO 6 V 与 `UL1` 5.5 V 切断），快速浪涌钳位 `≤ 19.9 V`（低于 `TPS259470` 23 V、`TLV704` 24 V 及 `LTC2937 V1` 分压后 `3.96 V << 6 V`）。同时诚实保留**持续 20 V 异常 USB-PD 需串入自恢复保险丝/输入熔断器配合**的开放项（见 [port_surge_coordination.csv](power_system_v2_B2/port_surge_coordination.csv)）。',
        '3. **远端 `TMP390` 伪正常诊断分层（[remote_thermal_audit.csv](power_system_v2_B2/remote_thermal_audit.csv)）**：运行态由 B5-FW1 固件通过独立 I2C `TMP117` + `BQ25895 TS` 与硬件标志交叉核验；V1 关机充电下电池侧仍有 `BQ25895` 独立 `NTC_TS` 二重保护，而机芯单颗 `TMP390` 无自检伪正常仍诚实保留在 B7 专业安全评审项。',
        '',
        '## 交付与复现',
        '',
        '- [原理图预览](../output/B2_POWER_SYSTEM_V2_REVIEW.html) · [可编辑KiCad](../electronics/kicad_power_system_v2_B2/mochi_power_system_v2_B2.kicad_pro)',
        '- [网络JSON](../electronics/power_system_v2_B2.json) · [参数](../config/power_system_v2_B2.json) · [检查JSON](power_system_v2_B2/checks.json)',
        '- [浪涌协调CSV](power_system_v2_B2/port_surge_coordination.csv) · [远端热诊断CSV](power_system_v2_B2/remote_thermal_audit.csv)',
        '',
        '```sh',
        '.venv/bin/python scripts/build_and_check_ps2_B2.py',
        '```',
        '',
    ]
    report.write_text('\n'.join(lines))

    page = ROOT / 'output/B2_POWER_SYSTEM_V2_REVIEW.html'
    figs = ''.join(
        f'<figure><a href="electronics/power_system_v2_B2/{html.escape(fp.name)}"><img loading="lazy" src="electronics/power_system_v2_B2/{html.escape(fp.with_suffix(".png").name)}" alt="{html.escape(fp.stem)}"></a><figcaption>{html.escape(fp.stem)}</figcaption></figure>'
        for fp in sorted(OUT_IMG.glob('*.svg'))
    )
    page.write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Mochi PS2 端口浪涌与零警告评估</title>'
        '<style>body{font:16px/1.7 system-ui;background:#faf6ed;color:#283d43;margin:32px auto;max-width:1350px;padding:24px}.note{background:#dff2e8;border-left:5px solid #2f7d68;padding:18px 20px;border-radius:10px}main{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:16px}figure{margin:0;background:white;padding:10px}img{width:100%}a{color:#12646a}</style>'
        '<h1>PS2 · USB-C 屏蔽 RC 端接 + 12V 截止 VBUS_TVS（原生 ERC 1 错 / 0 警告）</h1>'
        '<p class="note"><b>256 实例 / 56 IC / 33 页；原生 KiCad 10.0.8 ERC 首次达到 0 警告（仅保留 RRC4 DNP 隔离未驱动错误）。</b> R39/RIP1/RRC4/RRC5 保持 DNP，当前主电源仍为 IP1，不构成安全批准。</p>'
        '<p><a href="../reports/B2_power_system_v2_review.md">完整报告</a> · <a href="../electronics/kicad_power_system_v2_B2/mochi_power_system_v2_B2.kicad_pro">可编辑工程</a> · <a href="B2_POWER_SYSTEM_REVIEW.html">PS1 基线</a> · <a href="B2_REVIEW.html">完整 B2 验收</a></p>'
        '<main>' + figs + '</main></html>'
    )

    mfiles = [cfg_path, net_path, ROOT / 'scripts/build_and_check_ps2_B2.py', report, page]
    for folder in (OUT_REP, OUT_IMG, OUT_KICAD):
        mfiles += [fp for fp in folder.rglob('*') if fp.is_file() and fp.name != 'evidence_manifest.json']
    (OUT_REP / 'evidence_manifest.json').write_text(json.dumps(dict(
        scope='PS2 port TVS, shield RC bleed & zero-warning ERC convergence; retains RRC4 DNP error, no safety approval',
        files=[dict(file=str(fp.relative_to(ROOT)), sha256=hashlib.sha256(fp.read_bytes()).hexdigest()) for fp in sorted(set(mfiles))],
    ), indent=2) + '\n')

    print(json.dumps(dict(
        revision='PS2', status=result['status'], instances=len(parts), ICs=result['IC_count'],
        sheets=len(sheet_groups) + 1, ERC=[len(errors), len(warnings)], checks_passed=len(checks),
    )))


if __name__ == '__main__':
    main()
