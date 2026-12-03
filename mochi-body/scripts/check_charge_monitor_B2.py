#!/usr/bin/env python3
"""Native ERC/connectivity, package audit and conditional DC monitor analysis."""
import csv
import hashlib
import itertools
import json
import os
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'reports/charge_monitor_B2'


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def divider(v,top,bottom,bias=0):
    # Limits are for deliberate open/short DC injections, not physical fault impedances.
    gt,gb=1/max(top,1e-6),1/max(bottom,1e-6)
    return (v*gt-bias)/(gt+gb)


def crossing(top,bottom,threshold,bias):
    gain=bottom/(top+bottom)
    return (threshold+bias*top*bottom/(top+bottom))/gain


def main():
    OUT.mkdir(exist_ok=True)
    cfgpath=ROOT/'config/charge_monitor_B2.json';netpath=ROOT/'electronics/charge_monitor_B2.json'
    cfg=json.loads(cfgpath.read_text());net=json.loads(netpath.read_text())
    parts={c['ref']:c for c in net['components']}
    checks=[]
    def check(name,condition):checks.append(dict(check=name,passed=bool(condition)))
    check('network built from current parameters',net['config_sha256']==sha(cfgpath))
    for f in json.loads((ROOT/'research/charge_monitor_B2/pin_audit.json').read_text()):
        check('source '+f['part'],sha(ROOT/f['document'])==f['document_sha256'])
        for c in parts.values():
            if c['part']==f['part']:check('package pins '+c['ref'],c['pin_names']==f['pins'])
    # Current circuitry still cannot assert the main power project's three enables.
    enable_nets={'INPUT_ALLOW_HW','CHARGE_PATH_ALLOW_HW','CHARGE_CE_ALLOW_HW'}
    check('observations never drive permits',not enable_nets.intersection(n for c in parts.values() for n in c['pins'].values())
          and not net['permission_outputs'])
    main_parts={c['ref']:c for c in json.loads((ROOT/'electronics/power_network_B24.json').read_text())['components']}
    check('parent R18 matches analysis',main_parts['R18']['pins']=={'1':'VUSB_3V3','2':'CC_OUT1_N'}
          and main_parts['R18']['value_ohm']==cfg['cc']['existing_R18_ohm']
          and main_parts['R18']['tolerance_fraction']==cfg['cc']['existing_R18_tolerance_fraction'])
    check('no duplicate R18',all(c['pins']!={'1':'VUSB_3V3','2':'CC_OUT1_N'} for c in parts.values()))
    cc_parent_nodes={(c['ref'],pin) for c in main_parts.values() for pin,name in c['pins'].items() if name=='CC_OUT1_N'}
    check('OUT1 has no unmodelled parent loads',cc_parent_nodes=={('U6','7'),('R18','2')})
    cli=ROOT/'tools/kicad/KiCad.app/Contents/MacOS/kicad-cli'
    project=ROOT/'electronics/kicad_charge_monitor_B2/mochi_charge_monitor_B2.kicad_sch'
    target=ROOT/'output/electronics/charge_monitor_B2';target.mkdir(parents=True,exist_ok=True)
    env=os.environ.copy();env.update(KICAD_CONFIG_HOME=str(ROOT/'.cache/kicad'),XDG_CACHE_HOME=str(ROOT/'.cache'))
    executions=[]
    commands=[['sch','export','svg','--output',str(target)+'/',str(project)],
              ['sch','export','netlist','--format','kicadxml','--output',str(target/'netlist.xml'),str(project)],
              ['sch','erc','--format','json','--severity-all','--exit-code-violations','--output',str(OUT/'erc.json'),str(project)]]
    for args in commands:
        r=subprocess.run([str(cli),*args],cwd=ROOT,env=env,text=True,capture_output=True,timeout=180)
        executions.append(dict(args=args,exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr))
        if r.returncode not in ([0,5] if args[1]=='erc' else [0]):raise RuntimeError(r.stderr+r.stdout)
    (OUT/'native_execution.json').write_text(json.dumps(executions,indent=2)+'\n')
    tree=ET.parse(target/'netlist.xml').getroot()
    expected={}
    for c in parts.values():
        for pin,name in c['pins'].items():expected.setdefault(name,set()).add((c['ref'],pin))
    actual={}
    for n in tree.findall('./nets/net'):
        nodes={(p.get('ref'),p.get('pin')) for p in n.findall('node') if p.get('ref') in parts}
        if nodes:actual[n.get('name')]=nodes
    check('all native named pin nets match',expected==actual)
    actual_parts={c.get('ref') for c in tree.findall('./components/comp')}
    check('all 32 candidate/contract instances present',actual_parts==set(parts))
    native_types={p.get('part'):{pin.get('num'):(pin.get('name'),pin.get('type')) for pin in p.findall('./pins/pin')}
                  for p in tree.findall('./libparts/libpart')}
    for c in parts.values():
        if c['ref'].startswith('U'):
            p=native_types[c['ref']+'_device']
            check('native pin names '+c['ref'],{k:v[0] for k,v in p.items()}==c['pin_names'])
            output_pins=['1','6'] if c['role']=='precision_window' else ['1']
            check('open drain outputs '+c['ref'],all(p[k][1]=='open_collector' for k in output_pins))
    erc=json.loads((OUT/'erc.json').read_text());violations=[v for s in erc['sheets'] for v in s.get('violations',[])]
    errors=[v for v in violations if v['severity']=='error'];warnings=[v for v in violations if v['severity']=='warning']
    check('no native ERC errors',not errors)
    rules_clean=not erc.get('ignored_checks') and not any(v.get('excluded') for v in violations) and not json.loads(project.with_suffix('.kicad_pro').read_text())['erc']['erc_exclusions']
    check('no ERC exclusions/ignored checks',rules_clean)

    def between(a,b):
        found=[c for c in parts.values() if c['role']=='resistor' and c['pins']=={'1':a,'2':b}]
        assert len(found)==1,(a,b)
        return found[0]
    divs=[]
    for m in cfg['monitors']:
        for channel,setting in [('3','uv'),('4','ov')]:
            sense=parts[m['ref']]['pins'][channel]
            top,bottom=between(m['input'],sense),between(sense,'GND')
            check('configured divider '+sense,top['value_ohm']==m[setting+'_top_ohm'] and bottom['value_ohm']==m[setting+'_bottom_ohm'])
            divs.append(dict(name=sense,top=top,bottom=bottom,channel=setting,input=m['input']))
    for sense,inp,prefix in [('CM_CC_SUPPLY_UV','VUSB_3V3','supply_uv'),('CM_CC_LOW_SENSE','CC_OUT1_N','sense')]:
        top,bottom=between(inp,sense),between(sense,'GND')
        check('configured divider '+sense,top['value_ohm']==cfg['cc'][prefix+'_top_ohm'] and bottom['value_ohm']==cfg['cc'][prefix+'_bottom_ohm'])
        divs.append(dict(name=sense,top=top,bottom=bottom,channel='cc' if inp=='CC_OUT1_N' else 'uv',input=inp))
    ranges=[]
    for d in divs:
        if d['channel']=='cc':continue
        bounds={}
        for edge,thresholds in [('rising',cfg['reference_rising_V']),('falling',cfg['reference_falling_V'])]:
            values=[crossing(d['top']['value_ohm']*(1+a*d['top']['tolerance_fraction']),
                             d['bottom']['value_ohm']*(1+b*d['bottom']['tolerance_fraction']),t,i)
                    for a,b,t,i in itertools.product([-1,1],[-1,1],thresholds,cfg['sense_bias_sweep_A'])]
            bounds[edge+'_input_V']=[min(values),max(values)]
        ranges.append(dict(name=d['name'],**bounds))
    (OUT/'threshold_bounds.json').write_text(json.dumps(dict(scope='Conditional DC limits, not measured or transient results',channels=ranges),indent=2)+'\n')
    # Include the main board's existing pullup in the loaded OUT1 nodal solve.
    cc_div=next(d for d in divs if d['channel']=='cc')
    def cc_high(v,rp,rt,rb,leak=0,bias=0):
        gp,gt,gb=1/max(rp,1e-6),1/max(rt,1e-6),1/max(rb,1e-6)
        return np.linalg.solve([[gp+gt,-gt],[-gt,gt+gb]],[v*gp-leak,-bias])
    cc=cfg['cc'];rt=cc_div['top']['value_ohm'];rb=cc_div['bottom']['value_ohm'];tol=cfg['resistor_tolerance_fraction']
    low_values=[divider(v,rt*(1+a*tol),rb*(1+b*tol),i) for v,a,b,i in itertools.product([0,cc['output_low_max_V']],[-1,1],[-1,1],cfg['sense_bias_sweep_A'])]
    highs=[cc_high(v,cc['existing_R18_ohm']*(1+p*cc['existing_R18_tolerance_fraction']),
                   rt*(1+a*tol),rb*(1+b*tol),l,i)
           for v,p,a,b,l,i in itertools.product(cc['valid_supply_scenarios_V'],[-1,1],[-1,1],[-1,1],cc['off_leakage_stress_A'],cfg['sense_bias_sweep_A'])]
    check('valid OUT1 low has falling-threshold margin',max(low_values)<min(cfg['reference_falling_V']))
    check('default/unattached OUT1 high rejected under stated leakage sweep',min(h[1] for h in highs)>max(cfg['reference_rising_V']))
    sink_max=max(cc['valid_supply_scenarios_V'])/(cc['existing_R18_ohm']*(1-cc['existing_R18_tolerance_fraction']))
    check('OUT1 sink load below published test current',sink_max<cc['output_low_test_current_A'])
    # Four comparator outputs share the source net; two share each rail net.
    low_limit=.25;high_min=cfg['battery_domain_V'][0]-cfg['output_pullup_ohm']*(4*300e-9+cfg['external_output_load_assumption_A'])
    check('conditional MR levels fit 0.3/0.7 VDD thresholds',low_limit<.3*min(cfg['battery_domain_V']) and high_min>.7*min(cfg['battery_domain_V']))
    q=cfg['qualification'];battery_release_max=q['threshold_V']*(1+q['threshold_tolerance_fraction'])*(1+q['hysteresis_max_fraction'])
    check('3.0V minimum exceeds supervisor threshold/hysteresis bound',battery_release_max<min(cfg['battery_domain_V']))
    for r in ranges:
        if r['name']=='CM_CC_SUPPLY_UV':check('valid 3.3V supply can qualify at all stated corners',r['rising_input_V'][1]<min(cc['valid_supply_scenarios_V']))

    # Deliberately search for single-resistor counterexamples; finding one is
    # a design gap, never silently counted as a successful protection test.
    def observe(values,low_mode=True,fault=None):
        resistors={c['ref']:float(c['value_ohm']) for c in parts.values() if c['role']=='resistor'}
        resistors['R18']=cc['existing_R18_ohm']
        if fault:resistors[fault[0]]=1e18 if fault[1]=='OPEN' else 1e-6
        outputs={m['output']:True for m in cfg['monitors']}
        outputs['CM_SOURCE_STATIC_OK']=True
        for d in divs:
            top,bottom=resistors[d['top']['ref']],resistors[d['bottom']['ref']]
            if d['channel']=='cc':
                sense=divider(0.4,top,bottom) if low_mode else float(cc_high(values['VUSB_3V3'],resistors['R18'],top,bottom)[1])
                ok=sense<.3945;out='CM_SOURCE_STATIC_OK'
            else:
                sense=divider(values[d['input']],top,bottom)
                ok=sense>=.4 if d['channel']=='uv' else sense<.3945
                out='CM_SOURCE_STATIC_OK' if d['name']=='CM_CC_SUPPLY_UV' else next(m['output'] for m in cfg['monitors'] if d['name']==parts[m['ref']]['pins']['3' if d['channel']=='uv' else '4'])
            outputs[out] &= bool(ok)
        return outputs
    nominal={'VBUS_RAW':5.,'VBUS_PROTECTED':4.9,'CHG_IN':4.8,'VUSB_3V3':3.3}
    scenarios=[('healthy',{},True),('raw_under',{'VBUS_RAW':3.5},True),('raw_over',{'VBUS_RAW':6.3},True),
               ('default_current',{},False),('cc_supply_under',{'VUSB_3V3':2.5},True),
               ('protected_under',{'VBUS_PROTECTED':3.5},True),('charger_under',{'CHG_IN':3.5},True)]
    faults=sorted({r['ref'] for d in divs for r in [d['top'],d['bottom']]}|{'R18'})
    fault_rows=[]
    for label,change,mode in scenarios:
        values={**nominal,**change};baseline=observe(values,mode)
        if label=='healthy':check('nominal observation outputs high',all(baseline.values()))
        else:check('nominal invalid scenario rejected '+label,not all(baseline.values()))
        for ref,kind in itertools.product(faults,['OPEN','SHORT']):
            observed=observe(values,mode,(ref,kind))
            false_valid=[k for k,v in observed.items() if v and not baseline[k]]
            fault_rows.append(dict(scenario=label,ref=ref,fault=kind,false_valid_observations=';'.join(false_valid),
                                   outputs=json.dumps(observed)))
    with (OUT/'resistor_faults.csv').open('w') as f:
        writer=csv.DictWriter(f,fieldnames=fault_rows[0].keys());writer.writeheader();writer.writerows(fault_rows)
    counterexamples=[r for r in fault_rows if r['false_valid_observations']]
    check('counterexample search remains explicit',bool(counterexamples))
    # Ideal delay abstraction: requalification is intentionally not a session latch.
    traces=[]
    for delay in q['delay_min_typ_max_ms']:
        since=None
        for t,good in [(0,True),(179,True),(180,True),(299,True),(300,True),(419,True),(420,True),(500,False),(600,True),(779,True),(780,True),(899,True),(900,True),(1020,True)]:
            if not good:since=None
            elif since is None:since=t
            ready=good and t-since>=delay
            traces.append(dict(delay_ms=delay,time_ms=t,static_good=good,qualified=ready))
            if t==500:check(f'ideal reset on invalid source {delay}',not ready)
            if t==1020:check(f'observation recovers after qualification, NOT fault latch {delay}',ready)
    with (OUT/'qualification_trace.csv').open('w') as f:
        w=csv.DictWriter(f,fieldnames=traces[0].keys());w.writeheader();w.writerows(traces)
    failures=[c['check'] for c in checks if not c['passed']]
    result=dict(status='FAIL' if failures else 'CHECKS_PASS_DESIGN_OPEN',checks=checks,failures=failures,
                native=dict(version=erc.get('kicad_version'),instances=len(parts),named_nets=len(expected),erc_errors=len(errors),erc_warnings=len(warnings),
                            exclusions_empty=rules_clean,connectivity_match=expected==actual),
                source_low_sense_range_V=[min(low_values),max(low_values)],
                source_high_sense_range_V=[min(h[1] for h in highs),max(h[1] for h in highs)],
                loaded_cc_out1_high_range_V=[min(h[0] for h in highs),max(h[0] for h in highs)],
                cc_sink_upper_bound_A=sink_max,mr_high_conditional_min_V=high_min,
                battery_release_upper_bound_V=battery_release_max,
                resistor_fault_cases=len(fault_rows),false_valid_counterexample_cases=len(counterexamples),
                counterexamples=counterexamples,scope='Conditional DC/ideal delay analysis, native connectivity and package pins only; no SPICE or safety qualification',
                safety_approval=False,permission_outputs_driven=False,main_power_schematic_modified=False,limits=cfg['limits'])
    (OUT/'checks.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=result['status'],checks=len(checks),failures=failures,native=result['native'],
                          resistor_cases=len(fault_rows),false_valid_cases=len(counterexamples))))
    if failures:raise SystemExit(1)


if __name__=='__main__':main()
