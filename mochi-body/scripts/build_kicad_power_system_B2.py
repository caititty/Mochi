#!/usr/bin/env python3
"""Generate native KiCad 10.0.8 schematic for PS1 (CSQ1 + split aux + TCA9406 I2C + 3x TPS2553 host branches)."""
import json
from pathlib import Path
import uuid
import build_kicad_compact_sequencer_B2 as csq

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'electronics/kicad_power_system_B2'
PROJECT = 'mochi_power_system_B2'
base = csq.base
base.PROJECT = PROJECT
base.uid = lambda key: str(uuid.uuid5(uuid.NAMESPACE_URL, 'mochi-body/PS1/' + key))


def typ(c, pin):
    role = c['role']
    if role == 'aux_control_ldo':
        return {'1': 'power_in', '2': 'power_in', '3': 'power_out', '4': 'no_connect', '5': 'no_connect'}[pin]
    if role in ('aux_inrush_limiter', 'host_branch_switch'):
        return {'1': 'power_in', '2': 'power_in', '3': 'input', '4': 'open_collector', '5': 'passive', '6': 'power_out'}[pin]
    if role == 'i2c_isolator':
        return {'1': 'bidirectional', '2': 'power_in', '3': 'power_in', '4': 'bidirectional',
                '5': 'bidirectional', '6': 'input', '7': 'power_in', '8': 'bidirectional'}[pin]
    if role == 'boost_module_interface':
        return {'VIN': 'power_in', 'GND': 'power_in', 'VOUT': 'power_out', 'EN': 'input'}[pin]
    if role == 'host_load_interface':
        name = c.get('pin_names', {}).get(pin, pin)
        if name == '3V3_OUT':
            return 'power_out'
        if name in ('5V_IN', 'GND'):
            return 'power_in'
        return 'bidirectional'
    return csq.typ(c, pin)


base.typ = typ


def symbol(c, embedded=True):
    return base.library_symbol(c, embedded).replace('Mochi_B22:', 'Mochi_PS1:').replace('Mochi_CSQ1:', 'Mochi_PS1:')


def instance(c, x, y, path, tag):
    s = base.instance(c, x, y, path, tag).replace('Mochi_B22:', 'Mochi_PS1:').replace('Mochi_CSQ1:', 'Mochi_PS1:')
    return s.replace('(dnp no)', '(dnp yes)') if c.get('population') == 'DNP' else s


def header(ident, title):
    return base.header(ident, title).replace('B2.2 DRAFT', 'PS1 SYSTEM BENCH').replace('2026-11-28', '2026-11-30')


def main():
    OUT.mkdir(exist_ok=True)
    d = json.loads((ROOT / 'electronics/power_system_B2.json').read_text())
    parts = {c['ref']: c for c in d['components']}
    groups = []
    for g in d['groups']:
        ics = [r for r in g['refs'] if r.startswith(('U', 'Q'))]
        ps = [r for r in g['refs'] if r not in ics]
        max_ics = 1 if 'UL1' in ics else 6
        chunks = max(1, (len(ics) + max_ics - 1) // max_ics, (len(ps) + 9) // 10)
        for i in range(chunks):
            groups.append(dict(
                name=g['name'] + (f' [{i+1}]' if chunks > 1 else ''),
                ics=ics[i * max_ics:(i + 1) * max_ics],
                ps=ps[i * 10:(i + 1) * 10],
            ))
    flags = [
        dict(ref='#PWRPS' + str(i), part='NORMAL WIRING SUPPLY ASSUMPTION', role='power_flag',
             source_ids=[], pins={'1': net}, pin_names={'1': 'SUPPLY'}, virtual=True)
        for i, net in enumerate(['VBUS_RAW', 'VBAT_PROT', 'GND', 'PACK_SENSOR_VDD',
                                 'PACK_SENSOR_GND', 'CORE_SENSOR_VDD', 'CORE_SENSOR_GND'], 1)
    ]
    groups.append(dict(name='Normal-wiring boundary assumptions', ics=[], ps=[]))

    rid = base.uid('root')
    rows = [
        header(rid, 'Mochi PS1 power system bench (split aux + TCA9406 + host branches)'),
        '(lib_symbols)',
        base.text('PS1 / SPLIT AUX + TCA9406 I2C + 3x HOST BRANCHES / R39 RIP1 RRC4 RRC5 DNP / MAIN IS IP1', 210, 18, 1.1),
        base.text('56 ICs (-30% vs CB1 80 ICs); 0/135 startup rows >150mA on both aux LDOs; MAIN_5V warnings resolved.', 210, 29, 0.9),
    ]
    for index, g in enumerate(groups, 2):
        name = g['name']
        filename = f'{index - 1:02}_sheet.kicad_sch'
        sid = base.uid(filename + '/sheet')
        fid = base.uid(filename + '/file')
        refs = g['ics'] + g['ps']
        fs = flags if index == len(groups) + 1 else []
        child = [
            header(fid, name),
            '(lib_symbols',
            *[symbol(parts[r]) for r in refs],
            *[symbol(c) for c in fs],
            ')',
            base.text('PS1 CANDIDATE: isolated power system bench. R39/RIP1/RRC4/RRC5 stay DNP. Not for hardware.', 210, 15, 0.9),
        ]
        for i, r in enumerate(g['ics']):
            ix, iy = (115, 130) if r == 'UL1' else (75 + (i % 2) * 125, 60 + (i // 2) * 65)
            child.append(instance(parts[r], ix, iy, '/' + rid + '/' + sid, filename))
        for i, r in enumerate(g['ps']):
            x, y = (85 + (i % 3) * 110, 55 + (i // 3) * 45) if not g['ics'] else (295 + (i % 2) * 75, 40 + (i // 2) * 40)
            child.append(instance(parts[r], x, y, '/' + rid + '/' + sid, filename))
        for i, c in enumerate(fs):
            child.append(instance(c, 75 + (i % 3) * 120, 75 + (i // 3) * 70, '/' + rid + '/' + sid, filename))
        child += [
            base.text('OPEN: TLV704 4.48V/35C dropout, VBUS TVS, CHASSIS_TBD shield, remote TMP390 failed-normal, LP954896 recovery & B7 tests.', 210, 260, 0.8),
            ')',
        ]
        (OUT / filename).write_text('\n'.join(child) + '\n')
        x, y = 20 + 130 * ((index - 2) % 3), 43 + 16 * ((index - 2) // 3)
        rows.append(
            f'(sheet (at {x} {y}) (size 118 10) (stroke (width .1524) (type default)) (fill (color 0 0 0 0)) '
            f'(uuid {base.q(sid)}) (property "Sheetname" {base.q(name)} (at {x} {y - 0.8} 0) {base.effects(0.75)}) '
            f'(property "Sheetfile" {base.q(filename)} (at {x} {y + 10.8} 0) {base.effects(0.7)}) '
            f'(instances (project {base.q(PROJECT)} (path {base.q("/" + rid)} (page {base.q(index)})))))'
        )
    rows += ['(sheet_instances (path "/" (page "1")))', ')']
    (OUT / (PROJECT + '.kicad_sch')).write_text('\n'.join(rows) + '\n')
    rules = {k: 'warning' for k in ['single_global_label', 'four_way_junction', 'simulation_model_issue', 'footprint_filter']}
    (OUT / (PROJECT + '.kicad_pro')).write_text(json.dumps({'erc': {'erc_exclusions': [], 'rule_severities': rules}}, indent=2) + '\n')
    (OUT / 'Mochi_PS1.kicad_sym').write_text('\n'.join([
        '(kicad_symbol_lib (version 20241209) (generator "mochi_body")',
        *[symbol(c, False) for c in [*parts.values(), *flags]],
        ')',
    ]) + '\n')
    (OUT / 'sym-lib-table').write_text(
        '(sym_lib_table (version 7) (lib (name "Mochi_PS1") (type "KiCad") '
        '(uri "${KIPRJMOD}/Mochi_PS1.kicad_sym") (options "") (descr "PS1 power system candidate")))\n'
    )
    reports = ROOT / 'reports/power_system_B2'
    reports.mkdir(exist_ok=True)
    (reports / 'sheet_index.json').write_text(
        json.dumps([dict(file=f'{i + 1:02}_sheet.kicad_sch', title=g['name']) for i, g in enumerate(groups)], indent=2) + '\n'
    )
    print(json.dumps(dict(
        sheets=len(groups) + 1,
        instances=len(parts),
        ICs=sum(c['ref'].startswith('U') for c in parts.values()),
        DNP=['R39', 'RIP1', 'RRC4', 'RRC5'],
    )))


if __name__ == '__main__':
    main()
