#!/usr/bin/env python3
"""Classify every VBAT endpoint and create an isolated candidate wiring bench."""
import copy
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    path=ROOT/'config/control_domain_B2.json';cfg=json.loads(path.read_text())
    src=json.loads((ROOT/cfg['input_network']).read_text());supply=json.loads((ROOT/cfg['input_supply_candidate']).read_text())
    d=copy.deepcopy(src);parts=d['components'];plan=[]
    preserve=set(cfg['preserve_battery_endpoints']);usb=set(cfg['usb_pullup_endpoints']);aon=cfg['new_control_rail']
    # Explicitly reviewed role classes. New/unclassified role or endpoint count
    # changes fail the build rather than receiving a blind global rename.
    classes={
      'run_undervoltage':'Monitor supply/MR follows control domain; actual sense divider R11 remains on battery.',
      'local_run_arm_latch':'D/PRE logic high and latch VCC must follow the same control supply.',
      'resistor':'Control pullup, CT mode selection or ratiometric excitation; reviewed battery/CE exceptions handled first.',
      'capacitor':'Logic supply decoupling; reviewed charger BAT capacitor C5 is retained separately.',
      'logic_and':'Logic VCC.', 'logic_inverter_dual':'Logic VCC.','logic_nand':'Logic VCC.',
      'logic_buffer':'Logic VCC.','logic_or':'Logic VCC.',
      'window_comparator_quad':'Ratiometric window comparator supply; reference excitation migrates with it.',
      'continuity_requalification':'Supply and SENSE monitor control rail, not battery capacity.',
      'harness_conductor':'Feed remote sensor domain from control supply; cable/return failure analysis remains open.',
      'precision_window':'Supply or AON qualification input; UCS1/UCS2 INA+ is an alive-control qualifier, not a cell measurement.',
      'source_qualification_supervisor':'Supply and SENSE qualify control rail.',
      'quiet_qualifier':'Supply and SENSE qualify control rail.',
      'aon_supervisor':'Supply/MR/SENSE qualify control rail.',
      'session_dff':'Latch PRE/VCC follow control rail.',
      'integration_phase_latch':'D/PRE/VCC follow control rail.',
      'integration_qualifier':'Supply and SENSE qualify control rail.',
      'integration_timeout':'Supply and SENSE qualify control rail.'}
    seen=set()
    for c in parts:
        for pin,n in list(c['pins'].items()):
            if n!='VBAT_PROT':continue
            key=c['ref']+':'+pin;seen.add(key)
            if key in preserve:
                destination=n;category='KEEP_REAL_BATTERY';reason='Real protected battery power/sense path; must not be replaced by auxiliary voltage.'
            elif key in usb:
                destination='VUSB_3V3';category='USB_CE_DEFAULT_DISABLE';reason='BQ CE pullup must remain available with USB input and missing/dead protected battery; U32 is already USB-powered.'
            else:
                assert c['role'] in classes,(key,c['role'])
                destination=aon;category='MOVE_CONTROL_SUPPLY';reason=classes[c['role']]
            plan.append(dict(ref=c['ref'],pin=pin,pin_name=c.get('pin_names',{}).get(pin,pin),role=c['role'],
                 old_net=n,new_net=destination,category=category,reason=reason))
            c['pins'][pin]=destination
    assert len(plan)==cfg['expected_battery_domain_endpoints']
    assert preserve|usb<=seen and preserve.isdisjoint(usb)
    additions=[copy.deepcopy(c) for c in supply['components'] if c['role']!='logical_boundary']
    parts.extend(additions);assert len({c['ref'] for c in parts})==len(parts)
    d['groups'].append(dict(name='CB1 isolated auxiliary source',refs=[c['ref'] for c in additions]))
    # Do not inherit stale IP1 path semantics or claims of recovery implementation.
    for key in ('native_schematic','native_erc_report','erc_execution_evidence','config_sha256','source_network_hashes'):
        d.pop(key,None)
    d.update(revision='CB1',release_status=cfg['status'],current_main_power_revision='IP1',
        main_power_integrated=False,control_domain_pin_migration_declared=True,
        charge_recovery_implemented=False,physical_hardware_built=False,review_approved=False,
        manufacturing_release=False,config_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
        source_network_hashes={p:hashlib.sha256((ROOT/p).read_bytes()).hexdigest() for p in [cfg['input_network'],cfg['input_supply_candidate']]},
        native_schematic='electronics/kicad_control_domain_B2/mochi_control_domain_B2.kicad_sch',
        gate_level_validation_scope='Not revalidated for the migrated control domain; historical IP1 behavior tests are not CB1 evidence.',
        migration_plan=plan,known_limitations=cfg['known_gaps']+src['known_limitations'])
    (ROOT/'electronics/control_domain_B2.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(revision='CB1',endpoints=len(plan),preserve=len(preserve),USB_CE=len(usb),
        moved_to_control=len(plan)-len(preserve)-len(usb),instances=len(parts),current_main='IP1',release='DNP')))


if __name__=='__main__':main()
