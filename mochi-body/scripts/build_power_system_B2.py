#!/usr/bin/env python3
"""Build PS1: CSQ1 + split current-limited auxiliary supply + TCA9406 I2C isolation + 3x TPS2553 host branches."""
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    cfg_path = ROOT / 'config/power_system_B2.json'
    cfg = json.loads(cfg_path.read_text())
    src_path = ROOT / cfg['input_compact_network']
    d = copy.deepcopy(json.loads(src_path.read_text()))
    parts = d['components']
    groups = d['groups']
    p = {c['ref']: c for c in parts}
    assert len(p) == len(parts)

    # 1. Split auxiliary control domain off U5 (VUSB_3V3):
    #    Move TPS2116 VIN1/MODE, PR1 divider top (RRC1), and VIN1 cap (CRC1) onto dedicated VAUX_USB_3V3.
    aux_ctrl = cfg['aux_supply_split']['control_branch']
    vaux_pre = aux_ctrl['pre_rail']
    vaux_out = aux_ctrl['out_rail']
    assert p['URC1']['pins']['3'] == 'VUSB_3V3' and p['URC1']['pins']['5'] == 'VUSB_3V3'
    p['URC1']['pins']['3'] = vaux_out
    p['URC1']['pins']['5'] = vaux_out
    assert p['RRC1']['pins']['1'] == 'VUSB_3V3'
    p['RRC1']['pins']['1'] = vaux_out
    assert p['CRC1']['pins']['1'] == 'VUSB_3V3'
    p['CRC1']['pins']['1'] = vaux_out

    def add(ref, part, role, pins, names=None, ids=None, **extra):
        assert ref not in p, f'Duplicate ref {ref}'
        c = dict(
            ref=ref, part=part, role=role, pins=pins,
            pin_names=names or {k: k for k in pins},
            source_ids=ids or [],
            selection_status='CANDIDATE_NOT_RELEASED',
            **extra,
        )
        parts.append(c)
        p[ref] = c
        return c

    def group(name, fn):
        start = len(parts)
        fn()
        groups.append(dict(name='PS1 ' + name, refs=[c['ref'] for c in parts[start:]]))

    # 2. Dedicated 24V-tolerant auxiliary control LDO (UAUX1) + precision 110-150mA inrush limiter (UAUX2)
    def build_aux_control_branch():
        add(
            aux_ctrl['ldo_ref'], aux_ctrl['ldo_part'], 'aux_control_ldo',
            {'1': 'GND', '2': 'VBUS_RAW', '3': vaux_pre, '4': None, '5': None},
            {'1': 'GND', '2': 'IN', '3': 'OUT', '4': 'NC1', '5': 'NC2'},
            ['B228'],
        )
        add('CAUX1', None, 'capacitor', {'1': vaux_pre, '2': 'GND'},
            value_F=aux_ctrl['pre_cap_F'], voltage_rating_V=10)
        add(
            aux_ctrl['limiter_ref'], aux_ctrl['limiter_part'], 'aux_inrush_limiter',
            {'1': vaux_pre, '2': 'GND', '3': vaux_pre, '4': 'AUX_ILIM_FLT_N', '5': 'AUX_ILIM_SET', '6': vaux_out},
            {'1': 'IN', '2': 'GND', '3': 'EN', '4': 'FAULT', '5': 'ILIM', '6': 'OUT'},
            ['B224'],
            ilim_min_typ_max_A=aux_ctrl['datasheet_ilim_min_typ_max_A'],
        )
        add('RAUX1', None, 'resistor', {'1': 'AUX_ILIM_SET', '2': 'GND'},
            value_ohm=aux_ctrl['rilim_ohm'], tolerance_fraction=aux_ctrl['rilim_tolerance_fraction'],
            note='TPS2553 datasheet tabulated 210kOhm -> 110mA min / 130mA typ / 150mA max.')
        add('RAUX2', None, 'resistor', {'1': vaux_pre, '2': 'AUX_ILIM_FLT_N'},
            value_ohm=100000, tolerance_fraction=0.01)

    group('split current-limited auxiliary control supply', build_aux_control_branch)

    # 3. TCA9406DCUR bidirectional I2C isolation (VCCA=HOST_3V3 <= VCCB=HOST_5V_MCU; High-Z when host off)
    def build_i2c_isolation():
        iso = cfg['i2c_isolation']
        add(
            iso['ref'], iso['part'], 'i2c_isolator',
            {
                '1': 'CHG_SDA_ISOLATED', '2': 'GND', '3': iso['vcca_rail'],
                '4': 'HOST_SDA', '5': 'HOST_SCL', '6': iso['vcca_rail'],
                '7': iso['vccb_rail'], '8': 'CHG_SCL_ISOLATED',
            },
            {'1': 'SDA_B', '2': 'GND', '3': 'VCCA', '4': 'SDA_A', '5': 'SCL_A', '6': 'OE', '7': 'VCCB', '8': 'SCL_B'},
            [iso['source_id']],
            note=iso['note'],
        )
        add('RISO1', None, 'resistor', {'1': iso['vcca_rail'], '2': 'GND'},
            value_ohm=iso['oe_pulldown_ohm'], tolerance_fraction=0.01,
            note='Ensures HOST_3V3/OE discharges cleanly to 0V when host is powered off.')
        add('CISO1', None, 'capacitor', {'1': iso['vcca_rail'], '2': 'GND'}, value_F=1e-7, voltage_rating_V=10)
        add('CISO2', None, 'capacitor', {'1': iso['vccb_rail'], '2': 'GND'}, value_F=1e-7, voltage_rating_V=10)

    group('TCA9406 host-to-charger I2C isolation', build_i2c_isolation)

    # 4. Three protected 5V host power branches downstream of J3 (Pololu U3V70F5 MAIN_5V)
    def build_host_branches():
        hb = cfg['host_branches']
        src_rail = hb['source_rail']
        for idx, br in enumerate(hb['branches'], 1):
            ilim_net = f'HOST_B{idx}_ILIM'
            add(
                br['switch_ref'], br['part'], 'host_branch_switch',
                {'1': src_rail, '2': 'GND', '3': 'BOOST_ALLOW_HW', '4': br['flt_net'], '5': ilim_net, '6': br['out_rail']},
                {'1': 'IN', '2': 'GND', '3': 'EN', '4': 'FAULT', '5': 'ILIM', '6': 'OUT'},
                ['B224'],
                branch_id=br['id'],
                ilim_min_typ_max_A=br['ilim_min_typ_max_A'],
            )
            add(f'RHOST{idx}_ILIM', None, 'resistor', {'1': ilim_net, '2': 'GND'},
                value_ohm=br['rilim_ohm'], tolerance_fraction=0.01)
            add(f'RHOST{idx}_FLT', None, 'resistor', {'1': src_rail, '2': br['flt_net']},
                value_ohm=100000, tolerance_fraction=0.01)
            cap_val = 100e-6 if br['id'] == 'TAIL_SERVO' else 10e-6
            add(f'CHOST{idx}', None, 'capacitor', {'1': br['out_rail'], '2': 'GND'},
                value_F=cap_val, voltage_rating_V=10,
                note='Candidate branch decoupling; exact ESR/MPN/transient verification open.')
            if br['id'] == 'MCU_DISPLAY_MIC_TOUCH':
                add(
                    br['connector_ref'], None, 'host_load_interface',
                    {'1': br['out_rail'], '2': 'HOST_3V3', '3': 'HOST_SDA', '4': 'HOST_SCL', '5': 'GND'},
                    {'1': '5V_IN', '2': '3V3_OUT', '3': 'SDA', '4': 'SCL', '5': 'GND'},
                    ['S02'],
                    note='Logical host-board interface boundary (ESP32-S3 devkit + 3.3V reg + Display/Mic/Touch/3.3V telemetry); connector MPN TBD.',
                )
            else:
                add(
                    br['connector_ref'], None, 'host_load_interface',
                    {'1': br['out_rail'], '2': 'GND'},
                    {'1': '5V_IN', '2': 'GND'},
                    ['S05'] if br['id'] == 'AUDIO_AMP' else ['S07'],
                    note=f'Logical branch interface boundary ({br["loads"]}); connector MPN TBD.',
                )

    group('protected 5V host load branches', build_host_branches)

    assert len({c['ref'] for c in parts}) == len(parts)
    assigned = [r for g in groups for r in g['refs']]
    assert len(assigned) == len(set(assigned)) == len(parts) and set(assigned) == {c['ref'] for c in parts}

    for key in ('native_schematic', 'native_erc_report', 'erc_execution_evidence', 'config_sha256', 'source_network_hashes'):
        d.pop(key, None)

    # Update unresolved_blocks honestly on this PS1 branch
    for b in d.get('unresolved_blocks', []):
        if b['id'] == 'I2C_ISOLATION':
            b.update(state='CANDIDATE_BENCH_IMPLEMENTED_PHYSICAL_VERIFY_OPEN',
                     note='TCA9406DCUR wired in PS1 with VCCA=HOST_3V3 <= VCCB=HOST_5V_MCU and High-Z host-off isolation; bench waveform/backfeed tests remain B7.')
        elif b['id'] == 'HOST_BRANCHES':
            b.update(state='CANDIDATE_BENCH_IMPLEMENTED_PEAK_MEASURE_OPEN',
                     note='3x TPS2553 branches (MCU/Audio/Servo) wired downstream of J3 MAIN_5V; simultaneous 3-branch limit sum vs 3A pack rating and real SG90 stall measurement remain open.')

    d.update(
        revision='PS1',
        date=cfg['date'],
        release_status=cfg['status'],
        current_main_power_revision=cfg['current_main_power_revision'],
        main_power_integrated=False,
        split_aux_supply_implemented=True,
        i2c_isolation_candidate_implemented=True,
        host_branches_candidate_implemented=True,
        pack_recovery_evidence_complete=False,
        charge_recovery_implemented=False,
        physical_hardware_built=False,
        review_approved=False,
        manufacturing_release=False,
        components=parts,
        groups=groups,
        config_sha256=hashlib.sha256(cfg_path.read_bytes()).hexdigest(),
        source_network_hashes={cfg['input_compact_network']: hashlib.sha256(src_path.read_bytes()).hexdigest()},
        native_schematic='electronics/kicad_power_system_B2/mochi_power_system_B2.kicad_sch',
        known_limitations=cfg['known_gaps'],
    )
    (ROOT / 'electronics/power_system_B2.json').write_text(json.dumps(d, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(dict(
        revision='PS1',
        instances=len(parts),
        ICs=sum(c['ref'].startswith('U') for c in parts),
        groups=len(groups),
        DNP=['R39', 'RIP1', 'RRC4', 'RRC5'],
        current_main='IP1',
    )))


if __name__ == '__main__':
    main()
