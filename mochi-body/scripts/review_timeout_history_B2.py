#!/usr/bin/env python3
"""Re-evaluate the initial 180nF choice after repairing CM source CT mode.

This creates model-only history, never a native/hardware approval and never
overwrites the invalid original development records.
"""
import copy
import csv
import hashlib
import itertools
import json
from pathlib import Path
from power_integration_model_B2 import IntegratedCircuit,Harness

ROOT=Path(__file__).resolve().parents[1]


def main():
    out=ROOT/'reports/power_integration_B2/history';out.mkdir(exist_ok=True)
    net=copy.deepcopy(json.loads((ROOT/'electronics/power_integration_B2.json').read_text()))
    cfg=copy.deepcopy(json.loads((ROOT/'config/power_integration_B2.json').read_text()))
    cm=json.loads((ROOT/'config/charge_monitor_B2.json').read_text());cs=json.loads((ROOT/'config/charge_session_B2.json').read_text())
    parts={c['ref']:c for c in net['components']};source_ct=parts['UCM5']['pins']['4']
    assert any(c['role']=='resistor' and c['pins']=={'1':'VBAT_PROT','2':source_ct} and c['value_ohm']==100000 for c in parts.values())
    cfg['timeout_CT_F']=cfg['timeout_reference_CT_F']
    for timer in net['components']:
        if timer['role']=='integration_timeout':
            timer['timer_scenarios_ms']=cfg['timeout_table_min_typ_max_ms']
            cap=next(c for c in net['components'] if c['role']=='capacitor' and c['pins']=={'1':timer['pins']['4'],'2':'GND'})
            cap['value_F']=cfg['timeout_CT_F']
    config_file=out/'corrected_180nF_parameters.json';config_file.write_text(json.dumps(cfg,ensure_ascii=False,indent=2)+'\n')
    net['config_sha256']=hashlib.sha256(config_file.read_bytes()).hexdigest()
    net['release_status']='HISTORY_LOGIC_MODEL_ONLY_NOT_NATIVE_APPROVAL'
    for key in ['native_schematic','native_erc_report','erc_execution_evidence']:
        net.pop(key,None)
    (out/'corrected_180nF_network.json').write_text(json.dumps(net,ensure_ascii=False,indent=2)+'\n')
    rows=[]
    for qual,cap_scale,base,rise in itertools.product(cfg['phase_qualification_delay_ms'],cfg['timeout_effective_capacitance_sensitivity'],
            [cfg['timeout_table_min_typ_max_ms'][0],cfg['timeout_table_min_typ_max_ms'][2]],[50,400]):
        model=IntegratedCircuit(net,cfg,cm,cs,qual_ms=qual,timeout_ms=base*cap_scale)
        h=Harness(model,release=True,rise_ms=rise);n=h.boot_and_charge()
        rows.append(dict(qual_ms=qual,timeout_ms=base*cap_scale,rise_fixture_ms=rise,reached_charge=bool(n['CHARGE_CE_ALLOW_HW']),locked=not n['CS_SESSION_ARMED']))
    with (out/'corrected_180nF_timing.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
    r=dict(status='CONDITIONAL_HISTORY_SCAN_ONLY',source_CT_ohm=100000,timeout_CT_F=cfg['timeout_CT_F'],cases=len(rows),
           early_timeout_or_no_charge_cases=sum(not r['reached_charge'] for r in rows),
           scope='Recomputed ideal control graph after CT repair. Test-only release fixture. No native or hardware result.')
    (out/'corrected_180nF_summary.json').write_text(json.dumps(r,indent=2)+'\n')
    print(json.dumps(r))


if __name__=='__main__':main()
