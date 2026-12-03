#!/usr/bin/env python3
"""Package/native checks and independently specified CS1 recovery properties."""
import csv
import hashlib
import itertools
import json
from pathlib import Path
from charge_session_model_B2 import SessionCircuit,settle
from kicad_network_review import review

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'reports/charge_session_B2'


def main():
    OUT.mkdir(exist_ok=True)
    cfgpath=ROOT/'config/charge_session_B2.json';netpath=ROOT/'electronics/charge_session_B2.json'
    cfg=json.loads(cfgpath.read_text());net=json.loads(netpath.read_text());parts={c['ref']:c for c in net['components']}
    checks=[]
    def check(name,condition):checks.append(dict(check=name,passed=bool(condition)))
    sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    check('parameters match network',net['config_sha256']==sha(cfgpath))
    fixtures=json.loads((ROOT/'research/charge_session_B2/pin_audit.json').read_text())
    for f in fixtures:
        check('manufacturer archive '+f['part'],sha(ROOT/f['document'])==f['document_sha256'])
        for c in parts.values():
            if c['part']==f['part']:
                check('package pin audit '+c['ref'],c['pin_names']==f['pins'])
                check('logic function matches selected part '+c['ref'],c['role']==f['role'] or
                      f['role']=='supervisor' and c['role'] in ['aon_supervisor','quiet_qualifier'])
    project=ROOT/'electronics/kicad_charge_session_B2/mochi_charge_session_B2.kicad_sch'
    native=review(ROOT,net,project,ROOT/'output/electronics/charge_session_B2',OUT)
    for k in ['connectivity_match','instances_match','explicit_no_connects_match','exclusions_and_ignored_checks_empty']:check('native '+k,native[k])
    check('native ERC has no errors',native['erc_errors']==0)
    for c in parts.values():
        if c['ref'].startswith('U'):
            np=native['libpins'][c['ref']+'_device']
            check('native pin names '+c['ref'],{p:v[0] for p,v in np.items()}==c['pin_names'])
            check('battery domain power pins '+c['ref'],all(c['pins'][pin]=='VBAT_PROT' for pin,name in c['pin_names'].items() if name in ['VCC','VDD']) and all(c['pins'][pin]=='GND' for pin,name in c['pin_names'].items() if name=='GND'))
    parent=json.loads((ROOT/'electronics/power_network_B24.json').read_text())
    for name,ref,pin in [('LOCAL_ON_RESOLVED','U13','4'),('RUN_OFF_SEEN','U15','7'),('SW_LOOP_OK_N','U23','4')]:
        sources=[(c['ref'],p) for c in parent['components'] for p,n in c['pins'].items() if n==name]
        check('physical parent source '+name,(ref,pin) in sources)
    dff=parts['UCS11']
    check('only physical local clock can acknowledge',dff['pins']['1']=='LOCAL_ON_RESOLVED')
    check('PRE inactive, CLR asynchronous cutoff, non-inverted Q used',dff['pins']['7']=='VBAT_PROT' and
          dff['pins']['6']=='CS_CLEAR_N' and dff['pins']['5']=='CS_SESSION_ARMED' and dff['pins']['3'] is None)
    check('no B2.4 power enable nets driven',not {'INPUT_ALLOW_HW','CHARGE_PATH_ALLOW_HW','CHARGE_CE_ALLOW_HW'}.intersection(
          n for c in parts.values() for n in c['pins'].values() if n))
    check('explicit candidate policy departure retained',net['legacy_B24_contract_changed'] and not net['physical_usb_unplug_proven'])
    for name in cfg['input_defaults']:
        check('default pulldown '+name,any(c['role']=='resistor' and c['pins']=={'1':name,'2':'GND'} for c in parts.values()))
    input_defaults=[]
    for name in cfg['input_defaults']:
        loads=sum(native['libpins'][c['ref']+'_device'][pin][1]=='input'
                  for c in parts.values() if c['ref'].startswith('U') for pin,n in c['pins'].items() if n==name)
        r=next(c for c in parts.values() if c['role']=='resistor' and c['pins']=={'1':name,'2':'GND'})
        voltage=loads*cfg['logic_input_leakage_sensitivity_A']*r['value_ohm']*(1+r['tolerance_fraction'])
        check('conditional open-input default low '+name,voltage<cfg['logic_low_screening_limit_V'])
        input_defaults.append(dict(net=name,input_loads=loads,pulldown_ohm=r['value_ohm'],conditional_highest_V=voltage))
    aon_pull=next(c for c in parts.values() if c['role']=='resistor' and c['pins']=={'1':'VBAT_PROT','2':'CS_AON_READY'})
    aon_loads=sum(native['libpins'][c['ref']+'_device'][pin][1]=='input' for c in parts.values() if c['ref'].startswith('U') for pin,n in c['pins'].items() if n=='CS_AON_READY')
    aon_high_min=cfg['battery_domain_V'][0]-(aon_loads*cfg['logic_input_leakage_sensitivity_A']+300e-9)*aon_pull['value_ohm']*(1+aon_pull['tolerance_fraction'])
    check('conditional AON high has fanout margin',aon_high_min>max(2.,.7*cfg['battery_domain_V'][0]))
    old_high=cfg['battery_domain_V'][0]-(aon_loads*cfg['logic_input_leakage_sensitivity_A']+300e-9)*100000
    check('100k AON alternative is explicitly rejected at these load assumptions',old_high<max(2.,.7*cfg['battery_domain_V'][0]))
    # CT wiring must match the timer scenarios; future field changes cannot
    # leave a timing report silently bound to the old resistor mode.
    for ref in ['UCS6','UCS7']:
        c=parts[ref];ct=c['pins']['4']
        check('fixed delay wiring '+ref,c['pins']['5']=='VBAT_PROT' and any(
              r['role']=='resistor' and r['pins']=={'1':'VBAT_PROT','2':ct} and r['value_ohm']==100000 for r in parts.values()))
    check('two actual supervisors form the declared cascade',
          parts['UCS6']['pins']['3']=='CS_QUIET_STATIC' and parts['UCS6']['pins']['1']=='CS_QUIET_STAGE1' and
          parts['UCS7']['pins']['3']=='CS_QUIET_STAGE1' and parts['UCS7']['pins']['1']=='CS_QUIET_QUALIFIED')
    check('AON independent VDD/SENSE and open CT',parts['UCS8']['pins']=={'1':'CS_AON_READY','2':'GND','3':'VBAT_PROT','4':None,'5':'VBAT_PROT','6':'VBAT_PROT'})
    quiet_bounds=[2*min(cfg['qualification_delay_min_typ_max_ms']),2*max(cfg['qualification_delay_min_typ_max_ms'])]
    check('conditional minimum quiet interval exceeds requested 200ms',quiet_bounds[0]>=cfg['minimum_quiet_requirement_ms'])
    # Read actual divider resistors, not only the parameter file, for bounds.
    threshold_bounds={}
    for ref in ['UCS1','UCS2']:
        c=parts[ref];sense=c['pins']['4']
        rt=next(r for r in parts.values() if r['role']=='resistor' and r['pins']['2']==sense)
        rb=next(r for r in parts.values() if r['role']=='resistor' and r['pins']=={'1':sense,'2':'GND'})
        bounds={}
        for key,thresholds in [('falling',cfg['comparator_falling_reference_V']),('rising',cfg['comparator_rising_reference_V'])]:
            v=[]
            for a,b,t,i in itertools.product([-1,1],[-1,1],thresholds,cfg['sense_bias_sensitivity_A']):
                top=rt['value_ohm']*(1+a*rt['tolerance_fraction']);bottom=rb['value_ohm']*(1+b*rb['tolerance_fraction'])
                v.append(t*(1+top/bottom)+i*top)
            bounds[key+'_V']=[min(v),max(v)]
        threshold_bounds[ref]=bounds
        check('low-voltage divider matches parameters '+ref,rt['value_ohm']==cfg['low_voltage_top_ohm'] and rb['value_ohm']==cfg['low_voltage_bottom_ohm'])
    # Exhaustive combinational conditions; these are not reachable-state or
    # analog-fault coverage claims. Oracle equations are independent of graph traversal.
    names=['CS_REQ_INPUT','CS_REQ_PATH','CS_REQ_CE','CS_HEALTH_OK','SW_LOOP_OK_N','RUN_OFF_SEEN',
           'CS_AON_READY','CS_QUIET_QUALIFIED','CS_SESSION_ARMED','CS_LOW_VOLTAGES']
    combo_fail=[]
    for values in itertools.product([False,True],repeat=len(names)):
        x=dict(zip(names,values));n=settle(net,{**x,'VBAT_PROT':True,'GND':False})
        req=any(x[k] for k in names[:3]);health=x['CS_HEALTH_OK'];aon=x['CS_AON_READY']
        oracle={'CS_CLEAR_N':aon and not(req and not health),
                'CS_RESET_D':x['CS_QUIET_QUALIFIED'] and x['RUN_OFF_SEEN'],
                'CS_CHARGE_ALLOWED':x['CS_SESSION_ARMED'] and health and aon,
                'CS_QUIET_STATIC':x['CS_LOW_VOLTAGES'] and not req and x['SW_LOOP_OK_N']}
        if any(n[k]!=v for k,v in oracle.items()):combo_fail.append(x)
    check('1024 combinational conditions match independent equations',not combo_fail)
    traces=[];scenario_checks=[]
    def expect(name,condition):scenario_checks.append(dict(check=name,passed=bool(condition)))
    quiet={'VBUS_RAW':0.0,'CHG_IN':0.0,'SW_LOOP_OK_N':True,'RUN_OFF_SEEN':True}
    for d1,d2,da in itertools.product(cfg['qualification_delay_min_typ_max_ms'],cfg['qualification_delay_min_typ_max_ms'],cfg['aon_reset_delay_min_typ_max_ms']):
        delay=d1+d2;tag=f'{d1}/{d2}/{da}'
        sim=SessionCircuit(net,cfg,(d1,d2,da))
        def tick(t,**kw):
            n=sim.step(t,**kw)
            traces.append(dict(corner=tag,time_ms=t,armed=n['CS_SESSION_ARMED'],allowed=n['CS_CHARGE_ALLOWED'],
                               qualified=n.get('CS_QUIET_QUALIFIED'),clock=kw.get('LOCAL_ON_RESOLVED',False),
                               health=kw.get('CS_HEALTH_OK',False),request=kw.get('CS_REQ_INPUT',False)))
            return n
        tick(0,**quiet)
        n=tick(delay-1,**quiet,LOCAL_ON_RESOLVED=True)
        expect(tag+' premature local edge cannot arm',not n['CS_SESSION_ARMED'])
        n=tick(delay+1,**quiet,LOCAL_ON_RESOLVED=True)
        expect(tag+' held ON cannot arm when quiet later qualifies',not n['CS_SESSION_ARMED'])
        tick(delay+2,**quiet,LOCAL_ON_RESOLVED=False)
        n=tick(delay+3,**quiet,LOCAL_ON_RESOLVED=True)
        expect(tag+' fresh local OFF-to-ON after qualification arms',n['CS_SESSION_ARMED'] and not n['CS_CHARGE_ALLOWED'])
        active=dict(VBUS_RAW=5.,CHG_IN=4.8,LOCAL_ON_RESOLVED=True,SW_LOOP_OK_N=True,RUN_OFF_SEEN=False,CS_REQ_INPUT=True)
        n=tick(delay+10,**active,CS_HEALTH_OK=True)
        expect(tag+' healthy active session may authorize',n['CS_CHARGE_ALLOWED'])
        n=tick(delay+20,**active,CS_HEALTH_OK=False)
        expect(tag+' health fault asynchronously inhibits memory and output',not n['CS_SESSION_ARMED'] and not n['CS_CHARGE_ALLOWED'])
        n=tick(delay+30,**active,CS_HEALTH_OK=True)
        expect(tag+' health recovery cannot rearm',not n['CS_SESSION_ARMED'])
        idle={**active,'CS_REQ_INPUT':False}
        n=tick(delay+40,**idle,CS_HEALTH_OK=True)
        expect(tag+' withdrawing requests cannot reset fault memory',not n['CS_SESSION_ARMED'])
        n=tick(delay+50,**active,CS_HEALTH_OK=True)
        expect(tag+' requesting again cannot reset fault memory',not n['CS_CHARGE_ALLOWED'])
        base=delay+100
        tick(base,**quiet,LOCAL_ON_RESOLVED=True)
        n=tick(base+delay+1,**quiet,LOCAL_ON_RESOLVED=True)
        expect(tag+' voltage loss and long quiet interval alone cannot rearm',not n['CS_SESSION_ARMED'])
        n=tick(base+delay+2,**active,CS_HEALTH_OK=True)
        expect(tag+' restored USB after voltage-only loss remains blocked',not n['CS_CHARGE_ALLOWED'])
        base+=delay+10
        tick(base,**quiet)
        tick(base+delay,**quiet)
        n=tick(base+delay+1,**quiet,LOCAL_ON_RESOLVED=True)
        expect(tag+' intentional local recovery can rearm later',n['CS_SESSION_ARMED'])
        n=tick(base+delay+2,**quiet,LOCAL_ON_RESOLVED=True,battery_V=2.5)
        expect(tag+' 2.5V brownout clears memory in stated ideal model',not n['CS_SESSION_ARMED'])
        n=tick(base+delay+3,**quiet,LOCAL_ON_RESOLVED=True)
        n=tick(base+2*delay+da+5,**quiet,LOCAL_ON_RESOLVED=True)
        expect(tag+' power recovery with switch held ON cannot rearm',not n['CS_SESSION_ARMED'])
    # Missing/invalid switch observations must not qualify local acknowledgment.
    for fault in ['RUN_OFF_SEEN','SW_LOOP_OK_N']:
        sim=SessionCircuit(net,cfg);x={**quiet,fault:False}
        sim.step(0,**x);sim.step(1000,**x)
        n=sim.step(1001,**x,LOCAL_ON_RESOLVED=True)
        expect('missing '+fault+' prevents reset',not n['CS_SESSION_ARMED'])
    # Request/health changes are the only nonphysical controls on this boundary.
    # Exhaust them with the local clock held: none may rearm a faulted latch.
    sim=SessionCircuit(net,cfg);sim.step(0,VBUS_RAW=5.,CHG_IN=5.)
    for index,values in enumerate(itertools.product([False,True],repeat=4),1000):
        x=dict(zip(['CS_REQ_INPUT','CS_REQ_PATH','CS_REQ_CE','CS_HEALTH_OK'],values))
        n=sim.step(index,VBUS_RAW=5.,CHG_IN=5.,LOCAL_ON_RESOLVED=True,**x)
        expect('nonphysical request combination '+str(values)+' cannot rearm',not n['CS_SESSION_ARMED'])
    check('all event recovery scenarios pass',all(r['passed'] for r in scenario_checks))
    checks+=scenario_checks
    # Explicit non-coverage example: this latch cannot infer that an unfinished
    # upstream health line is lying. Record the counterexample rather than
    # crediting input-interface assumptions as a diagnosed physical fault.
    stuck=SessionCircuit(net,cfg)
    stuck.step(0,**quiet);stuck.step(1000,**quiet)
    stuck.step(1001,**quiet,LOCAL_ON_RESOLVED=True)
    bad=stuck.step(1002,VBUS_RAW=5.,CHG_IN=4.8,LOCAL_ON_RESOLVED=True,CS_REQ_INPUT=True,CS_HEALTH_OK=True)
    fault_counterexamples=[dict(fault='Unimplemented upstream health interface stuck healthy during a true source/thermal fault',
                                real_fault_present=True,reported_health_ok=True,authorization=bad['CS_CHARGE_ALLOWED'],
                                status='UNRESOLVED_COUNTEREXAMPLE' if bad['CS_CHARGE_ALLOWED'] else 'INHIBITED_IN_MODEL')]
    with (OUT/'session_trace.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=traces[0].keys());w.writeheader();w.writerows(traces)
    # A reduced, conditional output-default calculation, not a startup proof.
    off_voltage=cfg['output_Ioff_sensitivity_A']*cfg['authorization_output_pulldown_ohm']*(1+cfg['resistor_tolerance_fraction'])
    dc_rows=[]
    cases={'local_off_quiet':{'RUN_OFF_SEEN','SW_LOOP_OK_N'},
           'local_on_quiet':{'LOCAL_ON_RESOLVED','RUN_OFF_SEEN','SW_LOOP_OK_N'},
           'charging_requests_example':{'CS_REQ_INPUT','CS_REQ_PATH','CS_REQ_CE','CS_HEALTH_OK','SW_LOOP_OK_N','CS_CHARGE_ALLOWED'}}
    for scenario,high_nets in cases.items():
        for battery in cfg['battery_domain_V']:
            current=sum(battery/r['value_ohm'] for r in parts.values() if r['role']=='resistor' and r['pins']['2']=='GND' and r['pins']['1'] in high_nets)
            dc_rows.append(dict(scenario=scenario,battery_V=battery,pulldown_current_mA=current*1000,pulldown_power_mW=current*battery*1000,
                                scope='Declared high-input scenario only; excludes IC Iq, pullups, parent circuitry, radio/audio and real switching losses'))
    with (OUT/'dc_pulldown_load.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=dc_rows[0].keys());w.writeheader();w.writerows(dc_rows)
    failures=[r['check'] for r in checks if not r['passed']]
    native.pop('libpins')
    result=dict(status='FAIL' if failures else 'CHECKS_PASS_DESIGN_OPEN',checks=checks,failures=failures,native=native,
                combinational_conditions=2**len(names),delay_corners=27,event_assertions=len(scenario_checks),
                ideal_quiet_delay_range_ms=quiet_bounds,threshold_bounds=threshold_bounds,
                conditional_output_off_voltage_V=off_voltage,
                open_input_screening=input_defaults,conditional_aon_high_min_V=aon_high_min,
                dc_pulldown_scenarios=dc_rows,
                upstream_health_counterexamples=fault_counterexamples,
                physical_usb_unplug_proven=False,legacy_B24_contract_changed=True,main_power_integrated=False,
                main_permissions_driven=False,health_input_implemented=False,safety_approval=False,
                model_scope='Ideal component-graph logic and explicit timer scenarios; no propagation/metastability/analog fault or hardware proof',
                limits=cfg['limits'])
    (OUT/'checks.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=result['status'],checks=len(checks),failures=failures,native=native,
                          combinational_conditions=result['combinational_conditions'],delay_corners=27,event_assertions=len(scenario_checks))))
    if failures:raise SystemExit(1)


if __name__=='__main__':main()
