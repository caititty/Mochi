#!/usr/bin/env python3
"""IP1 connectivity and declared ideal-control fault scenarios, not safety approval."""
import csv
import hashlib
import itertools
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from kicad_network_review import review
from power_integration_model_B2 import IntegratedCircuit,Harness,settle

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'reports/power_integration_B2'


def main():
    OUT.mkdir(exist_ok=True);cfgpath=ROOT/'config/power_integration_B2.json';path=ROOT/'electronics/power_integration_B2.json'
    cfg=json.loads(cfgpath.read_text());net=json.loads(path.read_text());parts={c['ref']:c for c in net['components']}
    cm=json.loads((ROOT/'config/charge_monitor_B2.json').read_text());cs=json.loads((ROOT/'config/charge_session_B2.json').read_text())
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    checks=[]
    def check(name,condition):checks.append(dict(check=name,passed=bool(condition)))
    check('parameter hash current',net['config_sha256']==sha(cfgpath))
    check('ERC evidence points at current integration',net['native_erc_report']=='reports/power_integration_B2/erc.json'
          and net['erc_execution_evidence']=='reports/power_integration_B2/native_verification.json')
    for file,digest in net['source_network_hashes'].items():check('source preserved '+file,sha(ROOT/file)==digest)
    baseline=json.loads((ROOT/'electronics/power_network_B24.json').read_text())
    check('baseline pin connections retained',all(parts[c['ref']]['pins']==c['pins'] for c in baseline['components']))
    check('logical subcircuit boundary symbols removed','JCM1' not in parts and 'JCS1' not in parts)
    check('physical charge release DNP',parts['RIP1']['population']=='DNP' and parts['R39']['population']=='DNP')
    for f in json.loads((ROOT/'research/charge_session_B2/pin_audit.json').read_text()):
        check('pin fixture source '+f['part'],sha(ROOT/f['document'])==f['document_sha256'])
        for c in parts.values():
            if c['ref'].startswith(('UIP','UCS','UCM')) and c['part']==f['part']:
                check('package pins '+c['ref'],c['pin_names']==f['pins'])
    project=ROOT/'electronics/kicad_power_integration_B2/mochi_power_integration_B2.kicad_sch'
    target=ROOT/'output/electronics/power_integration_B2'
    native=review(ROOT,net,project,target,OUT)
    for k in ['connectivity_match','instances_match','explicit_no_connects_match','exclusions_and_ignored_checks_empty']:check('native '+k,native[k])
    check('native ERC zero errors',native['erc_errors']==0)
    tree=ET.parse(target/'netlist.xml').getroot()
    native_dnp={c.get('ref') for c in tree.findall('./components/comp') if c.find('./property[@name="dnp"]') is not None}
    expected_dnp={c['ref'] for c in parts.values() if c.get('population')=='DNP'}
    check('all native DNP properties preserved',native_dnp==expected_dnp)
    for name in ['INPUT_ALLOW_HW','CHARGE_PATH_ALLOW_HW','CHARGE_CE_ALLOW_HW','CS_HEALTH_OK']:
        drivers=[(c['ref'],pin) for c in parts.values() for pin,n in c['pins'].items() if n==name
                 and native['libpins'][c['ref']+'_device'][pin][1]=='output']
        check('one actual gate driver '+name,len(drivers)==1 and drivers[0][0].startswith('UIP'))
    req_ffs=[c for c in parts.values() if c['role']=='integration_phase_latch']
    check('three latched requests clear only on local OFF or AON reset',len(req_ffs)==3 and all(c['pins']['6']=='IP_PHASE_CLEAR_N' for c in req_ffs))
    check('no request asynchronously erased by health/permit',all(c['pins']['6'] not in ['CS_CHARGE_ALLOWED','IP_ACTUAL_PERMIT','CS_HEALTH_OK'] for c in req_ffs))
    budget=cfg['tps2553_table_current_min_typ_max_A'][2]+cfg['usb_control_current_pressure_A']
    check('fixed current budget below minimum accepted Rp',parts['R5']['value_ohm']==cfg['tps2553_R_ohm'] and budget<cfg['minimum_usb_grant_A'])
    check('specific health wire has second trip path',parts['UCS10']['pins']['3']=='IP_CS_CLEAR_INTERMEDIATE')
    # Output-pullup overrides must never rewrite CT mode resistors. In particular,
    # TPS3808's fixed 300ms selection requires CT-to-VDD in its documented range.
    for c in parts.values():
        if c['ref'].startswith(('UCM','UCS','UIP')) and c['role'] in ['source_qualification_supervisor','quiet_qualifier','integration_qualifier']:
            r=[r for r in parts.values() if r['role']=='resistor' and r['pins']=={'1':'VBAT_PROT','2':c['pins']['4']}]
            check('all fixed-delay CT modes preserved '+c['ref'],len(r)==1 and r[0]['value_ohm']==100000)
    old_history=ROOT/'reports/power_integration_B2/history/network_180nF.json'
    if old_history.is_file():
        old=json.loads(old_history.read_text())['components']
        old_ct=next(c for c in old if c['ref']=='UCM5')['pins']['4']
        wrong=[r for r in old if r['role']=='resistor' and r['pins']=={'1':'VBAT_PROT','2':old_ct}]
        check('historical invalid CT value explicitly rejected',len(wrong)==1 and wrong[0]['value_ohm']!=100000)
    check('timeout table reference retained at 180nF',abs(cfg['timeout_reference_CT_F']-180e-9)<1e-16)
    for c in parts.values():
        if c['role']=='integration_timeout':
            cap=[r for r in parts.values() if r['role']=='capacitor' and r['pins']=={'1':c['pins']['4'],'2':'GND'}]
            check('actual timeout capacitor '+c['ref'],len(cap)==1 and cap[0]['value_F']==cfg['timeout_CT_F'])
        elif c['role']=='integration_qualifier':
            r=[r for r in parts.values() if r['role']=='resistor' and r['pins']=={'1':'VBAT_PROT','2':c['pins']['4']}]
            check('actual qualification CT resistor '+c['ref'],len(r)==1 and r[0]['value_ohm']==100000)
    # Electrical fanout screening under explicit leakage/VIH assumptions.
    pulls=[]
    for c in parts.values():
        if c['role']!='resistor' or c['pins'].get('1')!='VBAT_PROT' or not c['pins'].get('2','').startswith(('CM_','CS_','IP_')):continue
        signal=c['pins']['2'];loads=[];drains=[]
        for ic in parts.values():
            if not ic['ref'].startswith('U'):continue
            pinmap=native['libpins'][ic['ref']+'_device']
            for pin,n in ic['pins'].items():
                if n==signal:
                    typ=pinmap[pin][1]
                    if typ=='input':loads.append((ic['ref'],pin))
                    elif typ=='open_collector':drains.append((ic['ref'],pin))
        if not drains:continue
        leakage=len(loads)*cfg['logic_input_leakage_sensitivity_A']+len(drains)*cfg['open_drain_leakage_sensitivity_A']
        low_bat=cfg['battery_domain_V'][0];high=low_bat-leakage*c['value_ohm']*(1+c.get('tolerance_fraction',.01))
        ok=high>max(2.,.7*low_bat)
        # SENSE/MR threshold behavior and internal pullups are not universal LVC
        # inputs; these rows remain sensitivity studies, not extra device specs.
        check('conditional pullup fanout '+signal,ok)
        pulls.append(dict(net=signal,pullup_ohm=c['value_ohm'],inputs=len(loads),open_drains=len(drains),conditional_high_min_V=high,passed=ok))
    control=[c for c in net['components'] if c['ref'].startswith(('UCS','UIP'))]
    # Enumerate only the permission gate cut-set, independent of event timing.
    combo_cases=0
    for key,armed,health,hard,stage,on,r_input,r_path,r_ce in itertools.product([False,True],repeat=9):
        nodes={'VBAT_PROT':True,'GND':False,'CS_AON_READY':True,'LOCAL_ON_RESOLVED':on,
               'CS_SESSION_ARMED':armed,'IP_BUILD_CHARGE_AUTH':key,
               'CS_REQ_INPUT':r_input,'CS_REQ_PATH':r_path,'CS_REQ_CE':r_ce}
        force={'CS_HEALTH_OK':health,'IP_HARD_GUARD':hard,'IP_STAGE_GUARD':stage}
        n=settle(control,nodes,force)
        allowed=key and on and armed and health and hard and stage
        expected=[r_input and allowed,r_path and allowed,r_ce and allowed]
        check('permission cut-set '+str(combo_cases),all(n[x]==v for x,v in zip(['INPUT_ALLOW_HW','CHARGE_PATH_ALLOW_HW','CHARGE_CE_ALLOW_HW'],expected)))
        combo_cases+=1

    scenarios=[];trace_rows=[]
    timeout_scale=cfg['timeout_CT_F']/cfg['timeout_reference_CT_F']
    def harness(release=True,qual=300,timeout=None,**kw):
        timeout=cfg['timeout_table_min_typ_max_ms'][1]*timeout_scale if timeout is None else timeout
        return Harness(IntegratedCircuit(net,cfg,cm,cs,qual,timeout),release=release,**kw)
    def scenario(name,ok,detail=''):
        scenarios.append(dict(name=name,passed=bool(ok),detail=detail));check('scenario '+name,ok)
    h=harness(release=False);h.boot_and_charge()
    scenario('as-built DNP prevents every enable',all(not any(r[x] for x in ['INPUT_ALLOW_HW','CHARGE_PATH_ALLOW_HW','CHARGE_CE_ALLOW_HW']) for r in h.rows))
    h=harness();n=h.boot_and_charge()
    scenario('test-only release fixture reaches charge',n['CHARGE_CE_ALLOW_HW'])
    scenario('all nominal rows preserve enable order',all((not r['CHARGE_PATH_ALLOW_HW'] or r['INPUT_ALLOW_HW']) and
             (not r['CHARGE_CE_ALLOW_HW'] or r['CHARGE_PATH_ALLOW_HW'] and r['INPUT_ALLOW_HW']) for r in h.rows))
    for row in h.rows:trace_rows.append(dict(scenario='nominal_release_fixture',**row))
    # Minimum-grant policy deliberately permits transitions between valid Rp modes.
    h.advance(3700,raw_V=5.,local_on=True,rp_mode='3A');n=h.advance(3900,raw_V=5.,local_on=True,rp_mode='1.5A')
    scenario('3A to 1.5A stays permitted under explicit fixed-budget policy',n['CHARGE_CE_ALLOW_HW'])
    faults=[('default_Rp',{'rp_mode':'default'}),('raw_overvoltage',{'raw_V':6.3}),('raw_drop',{'raw_V':0.}),
            *[(p,{p:False}) for p in cfg['static_health_inputs'] if p!='CM_SOURCE_STATIC_OK'],
            ('protected_rail_loss',{'protected_V':0.}),('charger_rail_loss',{'charger_V':0.})]
    for name,change in faults:
        h=harness();h.boot_and_charge();n=h.step(3510,**{'raw_V':5.,'local_on':True,**change})
        stopped=not any(n[x] for x in ['INPUT_ALLOW_HW','CHARGE_PATH_ALLOW_HW','CHARGE_CE_ALLOW_HW'])
        remembered=n['CS_REQ_INPUT'] and not n['CS_SESSION_ARMED']
        n=h.advance(4500,raw_V=5.,local_on=True)
        scenario(name+' stops, preserves request and locks on recovery',stopped and remembered and not n['CHARGE_CE_ALLOW_HW'])
    h=harness();h.boot_and_charge()
    n=h.step(3510,raw_V=5.,local_on=True,PACK_TEMP_OK_N=False,forced={'CS_HEALTH_OK':True})
    tripped=not n['CS_SESSION_ARMED'] and not any(n[x] for x in ['INPUT_ALLOW_HW','CHARGE_PATH_ALLOW_HW','CHARGE_CE_ALLOW_HW'])
    n=h.advance(4500,raw_V=5.,local_on=True,forced={'CS_HEALTH_OK':True})
    scenario('specific CS_HEALTH_OK stuck-high case stopped by second path',tripped and not n['CHARGE_CE_ALLOW_HW'])
    # Retain a counterexample for common bad health aggregation. No global
    # single-fault safety claim is inferred from resolving one wire fault.
    h=harness();h.boot_and_charge();bad=h.step(3510,raw_V=5.,local_on=True,PACK_TEMP_OK_N=False,
                                             forced={'CS_HEALTH_OK':True,'IP_DRIVER_HEALTH':True})
    unresolved=[dict(fault='Both shared-input health aggregation outputs falsely high during pack temperature fault',
                     charge_ce_enabled_in_ideal_model=bad['CHARGE_CE_ALLOW_HW'],status='UNRESOLVED_COMMON_FAULT')]
    for stalled in ['protected','charger']:
        h=harness(protected_stalled=stalled=='protected',charger_stalled=stalled=='charger');h.boot_and_charge()
        n=h.advance(5000,raw_V=5.,local_on=True)
        scenario(stalled+' stall times out and remains latched',not n['CS_SESSION_ARMED'] and not any(n[x] for x in ['INPUT_ALLOW_HW','CHARGE_PATH_ALLOW_HW','CHARGE_CE_ALLOW_HW']))
    h=harness();h.boot_and_charge();h.step(3510,raw_V=0.,local_on=True);h.advance(5000,raw_V=0.,local_on=True)
    n=h.advance(6000,raw_V=5.,local_on=True)
    scenario('voltage loss and return with local switch held ON never rearm',not n['CHARGE_CE_ALLOW_HW'] and not n['CS_SESSION_ARMED'])
    # Explicit local recovery first clears stage requests, then quiet qualifies.
    h.advance(6100,raw_V=0.,local_on=False);h.advance(7200,raw_V=0.,local_on=False)
    h.advance(7300,raw_V=0.,local_on=True);n=h.advance(9800,raw_V=5.,local_on=True)
    scenario('intentional quiet OFF-to-ON recovery allows a fresh session',n['CHARGE_CE_ALLOW_HW'])
    h=harness();h.boot_and_charge();h.step(3510,raw_V=5.,local_on=True,battery_V=2.5)
    n=h.advance(5000,raw_V=5.,local_on=True)
    scenario('battery domain brownout and return cannot restart',not n['CS_SESSION_ARMED'] and not n['CHARGE_CE_ALLOW_HW'])
    # Timing corners and slowed test plant expose false-timeout risks without
    # inventing real converter/MLCC bounds. Only combinations declared below run.
    corner_rows=[]
    for qual,cap_scale,timeout_base,rise in itertools.product(cfg['phase_qualification_delay_ms'],cfg['timeout_effective_capacitance_sensitivity'],
                                                            [cfg['timeout_table_min_typ_max_ms'][0],cfg['timeout_table_min_typ_max_ms'][2]],[50,400]):
        timeout=timeout_base*cap_scale*timeout_scale
        h=harness(qual=qual,timeout=timeout,rise_ms=rise);n=h.boot_and_charge()
        charged=bool(n['CHARGE_CE_ALLOW_HW']);locked=not n['CS_SESSION_ARMED']
        corner_rows.append(dict(qual_ms=qual,timeout_ms=timeout,rise_fixture_ms=rise,reached_charge=charged,locked=locked))
        check('revised declared timing corner reaches charge '+str(len(corner_rows)),charged)
    stalled_corners=[]
    for qual,cap_scale,timeout_base,rise,stalled in itertools.product(cfg['phase_qualification_delay_ms'],cfg['timeout_effective_capacitance_sensitivity'],
            [cfg['timeout_table_min_typ_max_ms'][0],cfg['timeout_table_min_typ_max_ms'][2]],[50,400],['protected','charger']):
        timeout=timeout_base*cap_scale*timeout_scale
        h=harness(qual=qual,timeout=timeout,rise_ms=rise,protected_stalled=stalled=='protected',charger_stalled=stalled=='charger')
        h.boot_and_charge();n=h.advance(7000,raw_V=5.,local_on=True)
        stopped=not n['CS_SESSION_ARMED'] and not any(n[x] for x in ['INPUT_ALLOW_HW','CHARGE_PATH_ALLOW_HW','CHARGE_CE_ALLOW_HW'])
        stalled_corners.append(dict(qual_ms=qual,timeout_ms=timeout,rise_fixture_ms=rise,stalled=stalled,latched_and_stopped=stopped))
        check('stalled timing corner inhibits '+str(len(stalled_corners)),stopped)
    with (OUT/'timing_corners.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=corner_rows[0].keys());w.writeheader();w.writerows(corner_rows)
    with (OUT/'integration_trace.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=trace_rows[0].keys());w.writeheader();w.writerows(trace_rows)
    with (OUT/'stalled_timing_corners.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=stalled_corners[0].keys());w.writeheader();w.writerows(stalled_corners)
    failures=[c['check'] for c in checks if not c['passed']]
    native.pop('libpins')
    native.update(network_sha256=sha(path),named_nets_compared=native['named_nets'],components_compared=native['instances'],
                  status='CONNECTIVITY_PASS_DESIGN_OPEN' if native['connectivity_match'] and not native['erc_errors'] else 'FAIL',
                  native_project_files=[dict(file=str(p.relative_to(ROOT)),sha256=sha(p)) for p in sorted(project.parent.iterdir()) if p.suffix in ['.kicad_sch','.kicad_sym','.kicad_pro']],
                  declared_dnp_instances=sorted(expected_dnp),native_dnp_instances=sorted(native_dnp))
    (OUT/'native_verification.json').write_text(json.dumps(native,indent=2)+'\n')
    tests=dict(status='FAIL' if failures else 'PASS',checks=len(checks),fault_combinations=len(faults),
               scope='Ideal graph and declared voltage/sensor/plant assumptions only; not safety approval')
    (OUT/'tests.json').write_text(json.dumps(tests,indent=2)+'\n')
    result=dict(status='FAIL' if failures else 'CHECKS_PASS_DESIGN_OPEN',checks=checks,failures=failures,native=native,scenarios=scenarios,
                conditional_input_budget_A=budget,permission_combinations=combo_cases,source_fault_scenarios=len(faults),
                timing_corners=len(corner_rows),false_timeout_or_no_charge_cases=sum(not r['reached_charge'] for r in corner_rows),
                stalled_timing_corners=len(stalled_corners),
                pullup_screening=pulls,unresolved_common_faults=unresolved,simulation_step_ms=10,
                main_power_integrated=True,as_built_charge_release='DNP',physical_hardware_built=False,safety_approval=False,
                scope='Pin-network integration and ideal control graph; physical sense outputs and rail behavior are declared fixture assumptions',limits=cfg['limits'])
    (OUT/'checks.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=result['status'],checks=len(checks),failures=failures,scenarios=len(scenarios),timing_corners=len(corner_rows),native={k:native[k] for k in ['instances','named_nets','erc_errors','erc_warnings']})))
    if failures:raise SystemExit(1)


if __name__=='__main__':main()
