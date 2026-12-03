#!/usr/bin/env python3
"""Source pin audit and Boolean gate tests; deliberately not an analog simulator."""
from pathlib import Path
from itertools import product
import csv
import hashlib
import json

ROOT=Path(__file__).resolve().parents[1]
class Logic:
    def __init__(self,cfg):
        self.parts=cfg['components'];self.n={'GND':False,'VBAT_PROT':True};self.q=False;self.clk=False
        self.ff=next(c for c in self.parts if c['ref']=='U10')
    def settle(self):
        for _ in range(64):
            updates={}
            for c in self.parts:
                p=c['pins'];role=c['role'];get=lambda pin:bool(self.n.get(p[pin],False))
                if role in ['logic_and','logic_nand']:
                    for a,b,y in [('1','2','7'),('5','6','3')]:
                        if p[y] is not None:
                            val=get(a) and get(b);updates[p[y]]=not val if role=='logic_nand' else val
                elif role=='logic_buffer':updates[p['4']]=get('2')
            updates[self.ff['pins']['5']]=self.q
            if all(self.n.get(k)==v for k,v in updates.items()):return
            self.n.update(updates)
        raise ValueError('Digital network did not settle; no valid stable Boolean conclusion')
    def tick(self,inputs):
        self.n.update(inputs);self.settle();p=self.ff['pins']
        clk=bool(self.n.get(p['1'],False));clear=bool(self.n.get(p['6'],False))
        if not clear:self.q=False
        elif clk and not self.clk:self.q=bool(self.n[p['2']])
        self.clk=clk;self.settle()
        return {k:int(bool(self.n.get(k))) for k in ['RUN_READY','RUN_OFF_SEEN','RUN_CLEAR_N_HW','LOCAL_ON_DEBOUNCED','RUN_ARMED','RUN_ALLOW_HW','BOOST_ALLOW_HW']}

def main():
    path=ROOT/'electronics/power_network_B23.json';cfg=json.loads(path.read_text());checks=[]
    def check(name,ok):checks.append({'check':name,'pass':bool(ok)})
    audit=json.loads((ROOT/'research/b23/pin_audit.json').read_text());spec={s['part']:s for s in audit['specifications']}
    audited=[]
    for c in cfg['components']:
        if c.get('part') in spec:
            s=spec[c['part']];check(c['ref']+' manufacturer pin table',c['pin_names']==s['pins']);audited.append(c['ref'])
    for s in spec.values():check(s['part']+' source integrity',hashlib.sha256((ROOT/s['file']).read_bytes()).hexdigest()==s['sha256'])
    old=json.loads((ROOT/'electronics/power_network_B22.json').read_text())
    old_bad=[c['ref'] for c in old['components'] if c.get('part') in spec and c['pin_names']!=spec[c['part']]['pins']]
    check('old pin errors are detected, not copied forward',old_bad==['U7','U8','U9','U10'])
    p={c['ref']:c for c in cfg['components']}
    for ref,pin,net in [('U7','3','VBAT_PROT'),('U7','5','UV_RUN_SENSE'),
                        ('U8','2','PACK_COLD_SET'),('U8','3','GND'),
                        ('U9','2','CORE_COLD_SET'),('U9','3','GND'),
                        ('U10','5','RUN_ARMED'),('U10','3',None)]:
        check(f'{ref}.{pin} corrected connection',p[ref]['pins'][pin]==net)
    check('BQ ILIM candidate supports >=500mA at screening low corner',320/(p['R3']['value_ohm']*1.01)>=.5)
    check('old 1kohm ILIM candidate is invalid',320/(1000*1.01)<.5)
    check('physical RUN release defaults absent',p['R39']['population']=='DNP' and p['R40']['value_ohm']==100000)
    # Digital inputs stand for already resolved comparator/contact signals.
    health=['UV_RUN_OK_N','PACK_TEMP_OK_N','CORE_TEMP_OK_N','MAIN_FLT_N','USB_ABSENT_RAW']
    def inputs(on=False,release=True):
        return {**dict.fromkeys(health,True),'SW_ON_N':not on,'SW_OFF_N':on,'BUILD_RUN_AUTH':release}
    def boot(on=False,release=True):
        sim=Logic(cfg);i=inputs(on,release);i['UV_RUN_OK_N']=False;sim.tick(i)
        i['UV_RUN_OK_N']=True;sim.tick(i);return sim,i
    trace=[]
    def event(sim,i,name):
        out=sim.tick(i);trace.append(dict(event=name,**out));return out
    sim,i=boot(on=True);check('boot ON cannot arm',event(sim,i,'boot_on')['RUN_ALLOW_HW']==0)
    i.update(SW_ON_N=True,SW_OFF_N=False);event(sim,i,'local_off')
    i.update(SW_ON_N=False,SW_OFF_N=True);check('local OFF then ON arms',event(sim,i,'local_on')['RUN_ALLOW_HW']==1)
    i['USB_ABSENT_RAW']=False;check('raw USB veto cuts run and boost',event(sim,i,'usb_insert')['BOOST_ALLOW_HW']==0)
    i['USB_ABSENT_RAW']=True;check('USB removal cannot restart ON switch',event(sim,i,'usb_remove')['RUN_ALLOW_HW']==0)
    for mask in product([False,True],repeat=5):
        sim,i=boot();i.update(SW_ON_N=False,SW_OFF_N=True);check('fixture armed '+str(mask),sim.tick(i)['RUN_ALLOW_HW']==1)
        i.update(dict(zip(health,mask)));check('fault veto '+str(mask),bool(sim.tick(i)['RUN_ALLOW_HW'])==all(mask))
        i.update(dict.fromkeys(health,True));check('no automatic fault recovery '+str(mask),bool(sim.tick(i)['RUN_ALLOW_HW'])==all(mask))
        i.update(SW_ON_N=True,SW_OFF_N=False);sim.tick(i)
        i.update(SW_ON_N=False,SW_OFF_N=True);check('local recovery '+str(mask),sim.tick(i)['RUN_ALLOW_HW']==1)
    sim,i=boot(release=False);i.update(SW_ON_N=False,SW_OFF_N=True)
    check('declared unpopulated release blocks run',sim.tick(i)['RUN_ALLOW_HW']==0)
    sim,i=boot();event(sim,i,'wire_fault_fixture_off')
    i.update(SW_ON_N=False,SW_OFF_N=True);event(sim,i,'wire_fault_fixture_on')
    for bounce in range(10):
        i['SW_ON_N']=bool(bounce%2);check('single contact bounce '+str(bounce),sim.tick(i)['RUN_ALLOW_HW']==1)
    # Reproduce, rather than hide, a real wiring gap in the candidate.
    i.update(SW_ON_N=True,SW_OFF_N=True)
    common_wire_open=event(sim,i,'common_wire_open_UNRESOLVED')['RUN_ALLOW_HW']==1
    check('known switch-common open hazard reproduced',common_wire_open)
    out=ROOT/'reports/b23';out.mkdir(exist_ok=True)
    with (out/'logic_trace.csv').open('w',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(trace[0]));w.writeheader();w.writerows(trace)
    r={'status':'CHECKS_PASS_DESIGN_OPEN' if all(c['pass'] for c in checks) else 'FAIL',
       'scope':'Manufacturer pin identity and conditional settled Boolean logic only; no analog or safety validation',
       'source_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'audited_instances':audited,
       'B22_invalid_pin_instances':old_bad,'fault_boolean_combinations':32,'checks':checks,
       'known_unresolved_faults':{'switch_common_open_retains_run':bool(common_wire_open),'health_continuity_not_modeled':True},
       'safety_acceptance':False,'analog_simulation_executed':False,
       'arithmetic':{'BQ_ILIM_screening_A':[320/(604*1.01),355/604,390/(604*.99)],
                     'closed_switch_pullup_current_at_4p2V_A':4.2/10000,
                     'USB_NPN_collector_pullup_at_4p2V_A':4.2/47000,
                     'USB_NPN_base_current_at_4p35V_assumed_VBE0p95_A':(4.35-.95)/101000-.95/990000},
       'failures':[c['check'] for c in checks if not c['pass']]}
    (out/'logic_checks.json').write_text(json.dumps(r,indent=2)+'\n')
    print(json.dumps({k:r[k] for k in ['status','B22_invalid_pin_instances','fault_boolean_combinations','failures']}))
    if r['failures']:raise SystemExit(1)

if __name__=='__main__':main()
