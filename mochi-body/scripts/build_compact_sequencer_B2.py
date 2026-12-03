#!/usr/bin/env python3
"""Build CSQ1: compact LTC2937 sequencer + external safety/recovery collar + CB1-migrated control domain."""
import copy
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    cfg_path = ROOT / 'config/compact_sequencer_B2.json'
    cfg = json.loads(cfg_path.read_text())
    base_net = json.loads((ROOT / cfg['input_base_network']).read_text())
    supply_net = json.loads((ROOT / cfg['input_supply_candidate']).read_text())
    base_groups = copy.deepcopy(json.loads((ROOT / 'config/power_integration_groups_B2.json').read_text()))

    d = copy.deepcopy(base_net)
    parts = d['components']
    groups = base_groups
    p = {c['ref']: c for c in parts}
    assert len(p) == len(parts)

    # Strong pulldowns on the three physical charge enable lines (same as IP1/CB1).
    for ref in ('R29', 'R30', 'R68'):
        p[ref]['value_ohm'] = cfg['strong_pulldown_ohm']

    # Migrate B2.4 base VBAT_PROT endpoints with identical preservation rules to CB1.
    preserve = set(cfg['preserve_battery_endpoints'])
    usb = set(cfg['usb_pullup_endpoints'])
    aon = cfg['new_control_rail']
    classes = {
        'run_undervoltage': 'Monitor supply/MR follows control domain; actual sense divider R11 remains on battery.',
        'local_run_arm_latch': 'D/PRE logic high and latch VCC must follow the same control supply.',
        'resistor': 'Control pullup, CT mode selection or ratiometric excitation; battery/CE exceptions handled first.',
        'capacitor': 'Logic supply decoupling; charger BAT capacitor C5 is retained separately.',
        'logic_and': 'Logic VCC.',
        'logic_inverter_dual': 'Logic VCC.',
        'logic_nand': 'Logic VCC.',
        'logic_buffer': 'Logic VCC.',
        'logic_or': 'Logic VCC.',
        'window_comparator_quad': 'Ratiometric window comparator supply; reference excitation migrates with it.',
        'continuity_requalification': 'Supply and SENSE monitor control rail, not battery capacity.',
        'harness_conductor': 'Feed remote sensor domain from control supply; cable/return failure analysis remains open.',
    }
    migration_plan = []
    seen = set()
    for c in parts:
        for pin, net in list(c['pins'].items()):
            if net != 'VBAT_PROT':
                continue
            key = c['ref'] + ':' + pin
            seen.add(key)
            if key in preserve:
                dest = net
                cat = 'KEEP_REAL_BATTERY'
                reason = 'Real protected battery power/sense path; must not be replaced by auxiliary voltage.'
            elif key in usb:
                dest = 'VUSB_3V3'
                cat = 'USB_CE_DEFAULT_DISABLE'
                reason = 'BQ CE pullup must remain available with USB input and missing/dead protected battery; U32 is already USB-powered.'
            else:
                assert c['role'] in classes, (key, c['role'])
                dest = aon
                cat = 'MOVE_CONTROL_SUPPLY'
                reason = classes[c['role']]
            migration_plan.append(dict(
                ref=c['ref'], pin=pin, pin_name=c.get('pin_names', {}).get(pin, pin),
                role=c['role'], old_net=net, new_net=dest, category=cat, reason=reason,
            ))
            c['pins'][pin] = dest
    assert preserve | usb <= seen and preserve.isdisjoint(usb)

    # Add TPS2116 isolated auxiliary MUX from RC1 (RRC4 remains DNP).
    mux_additions = [copy.deepcopy(c) for c in supply_net['components'] if c['role'] != 'logical_boundary']
    parts.extend(mux_additions)
    for c in mux_additions:
        p[c['ref']] = c
    groups.append(dict(name='CSQ1 isolated auxiliary MUX (RC1)', refs=[c['ref'] for c in mux_additions]))

    # Helpers for CSQ1 compact sequencer + external safety/recovery collar.
    rc_idx = 0
    cc_idx = 0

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

    def resistor(a, b, value, ref=None, **kw):
        nonlocal rc_idx
        if ref is None:
            rc_idx += 1
            ref = f'RCSQ{rc_idx}'
        return add(ref, None, 'resistor', {'1': a, '2': b}, value_ohm=value, tolerance_fraction=0.01, **kw)

    def capacitor(a, b, value, ref=None, **kw):
        nonlocal cc_idx
        if ref is None:
            cc_idx += 1
            ref = f'CCSQ{cc_idx}'
        return add(ref, None, 'capacitor', {'1': a, '2': b}, value_F=value, voltage_rating_V=10, **kw)

    def group(name, fn):
        start = len(parts)
        fn()
        groups.append(dict(name='CSQ1 ' + name, refs=[c['ref'] for c in parts[start:]]))

    dual_names = {'1': '1A', '2': '1B', '3': '2Y', '4': 'GND', '5': '2A', '6': '2B', '7': '1Y', '8': 'VCC'}

    def add_dual_gate(ref, kind, a1, b1, y1, a2='GND', b2='GND', y2=None):
        family, src = {'and': ('08', 'B229'), 'or': ('32', 'B230'), 'nand': ('00', 'B235')}[kind]
        add(
            ref, 'SN74LVC2G' + family + 'DCUR', 'logic_' + kind,
            {'1': a1, '2': b1, '3': y2, '4': 'GND', '5': a2, '6': b2, '7': y1, '8': aon},
            dual_names, [src],
        )
        capacitor(aon, 'GND', 1e-7)

    # 1. LTC2937 6-channel programmable sequencer & voltage supervisor (replaces 47 ICs of CM1+CS1+IP1).
    def build_sequencer():
        ul1_pin_names = {
            '1': 'MARGB', '2': 'VPWR', '3': 'VDD', '4': 'GND', '5': 'ON',
            '6': 'ASEL1', '7': 'ASEL2', '8': 'ASEL3',
            '9': 'EN1', '10': 'EN2', '11': 'EN3', '12': 'EN4', '13': 'EN5', '14': 'EN6',
            '15': 'ALERTB', '16': 'FAULTB', '17': 'RSTB', '18': 'SDA', '19': 'SCL',
            '20': 'SPCLK', '21': 'SHARE_CLK', '22': 'WP',
            '23': 'V6', '24': 'V5', '25': 'V4', '26': 'V3', '27': 'V2', '28': 'V1', '29': 'EP',
        }
        ul1_pins = {
            '1': 'SEQ_MARGB_HI', '2': aon, '3': aon, '4': 'GND', '5': 'SEQ_ON_CMD',
            '6': 'GND', '7': aon, '8': aon,
            '9': None, '10': None, '11': 'SEQ_EN_INPUT', '12': 'SEQ_EN_PATH', '13': 'SEQ_EN_CE', '14': None,
            '15': 'SEQ_ALERT_N', '16': 'SEQ_FAULT_N', '17': 'SEQ_RST_N',
            '18': 'SEQ_SDA_PROG', '19': 'SEQ_SCL_PROG',
            '20': None, '21': 'SEQ_SHARE_CLK', '22': 'SEQ_WP_LOCK',
            '23': aon, '24': 'SEQ_EN_CE', '25': 'SEQ_V4_CHG_DIV',
            '26': 'SEQ_V3_PROT_DIV', '27': 'VUSB_3V3', '28': 'SEQ_V1_RAW_DIV', '29': 'GND',
        }
        add('UL1', cfg['sequencer']['part'], 'compact_sequencer', ul1_pins, ul1_pin_names, ['BR02'],
            package=cfg['sequencer']['package'], i2c_address_7bit='0x4F',
            eeprom_registers=cfg['sequencer']['registers'])
        capacitor(aon, 'GND', 1e-7)
        # 5V rail dividers (40.2k / 10.0k, R_th = 8.01k < 100k per datasheet p.38).
        div = cfg['sequencer']['divider_5v_channels']
        for rail, sense in [
            ('VBUS_RAW', 'SEQ_V1_RAW_DIV'),
            ('VBUS_PROTECTED', 'SEQ_V3_PROT_DIV'),
            ('CHG_IN', 'SEQ_V4_CHG_DIV'),
        ]:
            resistor(rail, sense, div['top_ohm'])
            resistor(sense, 'GND', div['bottom_ohm'])
        # Open-drain enable pullups (47k), fault/clock/strap/prog pullups.
        for net, val in [
            ('SEQ_EN_INPUT', 47000),
            ('SEQ_EN_PATH', 47000),
            ('SEQ_EN_CE', 47000),
            ('SEQ_FAULT_N', 10000),
            ('SEQ_SHARE_CLK', 10000),
            ('SEQ_MARGB_HI', 10000),
            ('SEQ_WP_LOCK', 10000),
            ('SEQ_SCL_PROG', 10000),
            ('SEQ_SDA_PROG', 10000),
            ('SEQ_ALERT_N', 100000),
            ('SEQ_RST_N', 100000),
        ]:
            resistor(aon, net, val)

    group('LTC2937 6-channel sequencer and monitors', build_sequencer)

    # 2. Independent CC source qualification (VUSB_3V3 UV + CC_OUT1_N low -> >=1.5A Rp).
    def build_cc_monitor():
        cc = cfg['cc_monitor']
        add(
            'UCSQ1', 'TLV6700DDCR', 'precision_window',
            {'1': 'CC_SRC_OK', '2': 'GND', '3': 'CSQ_CC_SUP_UV', '4': 'CSQ_CC_LOW_SENSE', '5': aon, '6': 'CC_SRC_OK'},
            {'1': 'OUTA', '2': 'GND', '3': 'INA+', '4': 'INB-', '5': 'VDD', '6': 'OUTB'},
            ['BM01'],
        )
        capacitor(aon, 'GND', 1e-7)
        resistor('VUSB_3V3', 'CSQ_CC_SUP_UV', cc['supply_uv_top_ohm'])
        resistor('CSQ_CC_SUP_UV', 'GND', cc['supply_uv_bottom_ohm'])
        resistor('CC_OUT1_N', 'CSQ_CC_LOW_SENSE', cc['sense_top_ohm'])
        resistor('CSQ_CC_LOW_SENSE', 'GND', cc['sense_bottom_ohm'])
        resistor(aon, 'CC_SRC_OK', cc['pullup_ohm'])

    group('independent CC source qualifier', build_cc_monitor)

    # 3. Dual-path battery qualification (separates UV_RUN_OK_N from recovery via DNP link RRC5)
    #    + external hardware health aggregation + open-drain FAULTB drive.
    def build_health_and_recovery_gate():
        resistor(aon, 'RECOVERY_BUILD_AUTH', 0, ref='RRC5', population='DNP',
                 note='Physical low-battery recovery authorization link; DNP until LP954896 pack recovery evidence closes.')
        resistor('RECOVERY_BUILD_AUTH', 'GND', 100000)
        add_dual_gate('UCSQ2', 'or', 'UV_RUN_OK_N', 'RECOVERY_BUILD_AUTH', 'CHG_BATT_QUAL_OK')
        add_dual_gate('UCSQ3', 'and', 'CHG_BATT_QUAL_OK', 'PACK_TEMP_OK_N', 'CSQ_HLTH_A',
                      'CORE_TEMP_OK_N', 'SW_LOOP_OK_N', 'CSQ_HLTH_B')
        add_dual_gate('UCSQ4', 'and', 'INPUT_OVP_FLT_N', 'INPUT_ILIM_FLT_N', 'CSQ_HLTH_C',
                      'CSQ_HLTH_A', 'CSQ_HLTH_B', 'CSQ_HLTH_AB')
        add_dual_gate('UCSQ5', 'and', 'CSQ_HLTH_C', 'CC_SRC_OK', 'CSQ_HLTH_CD',
                      'CSQ_HLTH_AB', 'CSQ_HLTH_CD', 'EXT_HEALTH_OK')
        add(
            'UCSQ7', 'SN74LVC2G14DBVR', 'logic_inverter_dual',
            {'1': 'EXT_HEALTH_OK', '2': 'GND', '3': 'GND', '4': None, '5': aon, '6': 'EXT_HEALTH_BAD'},
            {'1': '1A', '2': 'GND', '3': '2A', '4': '2Y', '5': 'VCC', '6': '1Y'},
            ['B231'],
        )
        capacitor(aon, 'GND', 1e-7)
        add(
            'UCSQ6', 'SN74LVC1G06DBVR', 'faultb_open_drain_driver',
            {'1': None, '2': 'EXT_HEALTH_BAD', '3': 'GND', '4': 'SEQ_FAULT_N', '5': aon},
            {'1': 'NC', '2': 'A', '3': 'GND', '4': 'Y', '5': 'VCC'},
            ['B232'],
        )
        capacitor(aon, 'GND', 1e-7)

    group('dual-path battery qual and external health cutoff', build_health_and_recovery_gate)

    # 4. External POR-safe local-confirm arm latch + independent second cutoff on EN3/EN4/EN5.
    def build_local_confirm_and_output_gates():
        add(
            'UCSQ8', 'TPS3808G30DBVR', 'aon_supervisor',
            {'1': 'SEQ_AON_READY', '2': 'GND', '3': aon, '4': 'SEQ_POR_CT', '5': aon, '6': aon},
            {'1': 'RESET', '2': 'GND', '3': 'MR', '4': 'CT', '5': 'SENSE', '6': 'VDD'},
            ['B225'],
        )
        capacitor(aon, 'GND', 1e-7)
        resistor(aon, 'SEQ_POR_CT', 100000)
        resistor(aon, 'SEQ_AON_READY', 47000)

        resistor(aon, 'CSQ_BUILD_CHARGE_AUTH', 0, ref='RIP1', population='DNP',
                 note='Physical charge release link; DNP. Not controllable by firmware/network.')
        resistor('CSQ_BUILD_CHARGE_AUTH', 'GND', 10000)

        add_dual_gate('UCSQ12', 'and', 'SEQ_AON_READY', 'EXT_HEALTH_OK', 'SEQ_ARM_BASE_OK',
                      'SEQ_ARM_BASE_OK', 'SEQ_FAULT_N', 'SEQ_HEALTH_CLR_N')
        add_dual_gate('UCSQ10', 'nand', 'SEQ_HEALTH_CLR_N', 'LOCAL_OFF_RESOLVED', 'SEQ_OFF_SET_N')
        add_dual_gate('UCSQ9', 'nand', 'SEQ_OFF_SET_N', 'SEQ_OFF_SEEN_N', 'SEQ_OFF_SEEN',
                      'SEQ_HEALTH_CLR_N', 'SEQ_OFF_SEEN', 'SEQ_OFF_SEEN_N')
        add(
            'UCSQ11', 'SN74LVC1G74DCUR', 'session_dff',
            {'1': 'LOCAL_ON_RESOLVED', '2': aon, '3': None, '4': 'GND', '5': 'SEQ_ARMED',
             '6': 'SEQ_ARM_CLR_N', '7': aon, '8': aon},
            {'1': 'CLK', '2': 'D', '3': 'Q_N', '4': 'GND', '5': 'Q', '6': 'CLR_N', '7': 'PRE_N', '8': 'VCC'},
            ['B226'],
        )
        capacitor(aon, 'GND', 1e-7)
        add_dual_gate('UCSQ13', 'and', 'SEQ_HEALTH_CLR_N', 'SEQ_OFF_SEEN', 'SEQ_ARM_CLR_N',
                      'SEQ_ARM_BASE_OK', 'LOCAL_ON_RESOLVED', 'CSQ_PERMIT_PRE')
        add_dual_gate('UCSQ14', 'and', 'CSQ_PERMIT_PRE', 'CSQ_BUILD_CHARGE_AUTH', 'CSQ_HARD_PERMIT',
                      'SEQ_ARMED', 'CSQ_HARD_PERMIT', 'SEQ_ON_CMD')
        add_dual_gate('UCSQ15', 'and', 'SEQ_EN_INPUT', 'CSQ_HARD_PERMIT', 'INPUT_ALLOW_HW',
                      'SEQ_EN_PATH', 'CSQ_HARD_PERMIT', 'CHARGE_PATH_ALLOW_HW')
        add_dual_gate('UCSQ16', 'and', 'SEQ_EN_CE', 'CSQ_HARD_PERMIT', 'CHARGE_CE_ALLOW_HW')

    group('local-confirm arm latch and independent enable gates', build_local_confirm_and_output_gates)

    assert len({c['ref'] for c in parts}) == len(parts)
    assigned = [r for g in groups for r in g['refs']]
    assert len(assigned) == len(set(assigned)) == len(parts) and set(assigned) == {c['ref'] for c in parts}

    for key in ('native_schematic', 'native_erc_report', 'erc_execution_evidence', 'config_sha256', 'source_network_hashes'):
        d.pop(key, None)

    d.update(
        revision='CSQ1',
        date=cfg['date'],
        release_status=cfg['status'],
        current_main_power_revision=cfg['current_main_power_revision'],
        main_power_integrated=False,
        compact_sequencer_convergence_branch=True,
        control_domain_pin_migration_declared=True,
        dual_path_recovery_gate_declared=True,
        pack_recovery_evidence_complete=cfg['pack_recovery_evidence_complete'],
        charge_recovery_implemented=False,
        physical_hardware_built=False,
        review_approved=False,
        manufacturing_release=False,
        components=parts,
        groups=groups,
        migration_plan=migration_plan,
        sequencer_registers=cfg['sequencer']['registers'],
        config_sha256=hashlib.sha256(cfg_path.read_bytes()).hexdigest(),
        source_network_hashes={
            path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
            for path in (cfg['input_base_network'], cfg['input_supply_candidate'])
        },
        native_schematic='electronics/kicad_compact_sequencer_B2/mochi_compact_sequencer_B2.kicad_sch',
        known_limitations=cfg['known_gaps'] + base_net.get('known_limitations', [])[:4],
    )
    d['logical_gate_contract'].update(
        CHG_BATT_QUAL_OK='UV_RUN_OK_N OR RECOVERY_BUILD_AUTH(RRC5 DNP)',
        EXT_HEALTH_OK='CHG_BATT_QUAL_OK AND PACK_TEMP_OK_N AND CORE_TEMP_OK_N AND SW_LOOP_OK_N AND INPUT_OVP_FLT_N AND INPUT_ILIM_FLT_N AND CC_SRC_OK',
        SEQ_ON_CMD='SEQ_ARMED AND SEQ_AON_READY AND EXT_HEALTH_OK AND LOCAL_ON_RESOLVED AND CSQ_BUILD_CHARGE_AUTH(RIP1 DNP)',
        INPUT_ALLOW_HW='UL1.EN3 AND CSQ_HARD_PERMIT',
        CHARGE_PATH_ALLOW_HW='UL1.EN4 AND CSQ_HARD_PERMIT',
        CHARGE_CE_ALLOW_HW='UL1.EN5 AND CSQ_HARD_PERMIT',
    )
    (ROOT / 'electronics/compact_sequencer_B2.json').write_text(json.dumps(d, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(dict(
        revision='CSQ1',
        instances=len(parts),
        ICs=sum(c['ref'].startswith('U') for c in parts),
        base_vbat_endpoints=len(migration_plan),
        groups=len(groups),
        DNP=['R39', 'RIP1', 'RRC4', 'RRC5'],
        current_main='IP1',
    )))


if __name__ == '__main__':
    main()
