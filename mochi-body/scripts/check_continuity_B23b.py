#!/usr/bin/env python3
"""Conditional resistor-loop corner analysis and event-driven gate model.

This is explicitly a reduced DC/behavioral calculation, not SPICE or a
semiconductor/safety qualification. Missing transistor and power-path physics
remain assumptions rather than being silently replaced with a PASS.
"""
from pathlib import Path
from itertools import product
import csv
import hashlib
import json
import math

ROOT=Path(__file__).resolve().parents[1]

class TimedLogic:
    def __init__(self,cfg,delay_ms,tau_rise_ms,tau_fall_ms,low_fraction,rise_fraction,fall_fraction):
        self.parts=cfg['components'];self.ff=next(c for c in self.parts if c['ref']=='U10')
        self.n={'GND':False,'VBAT_PROT':True,'CONTINUITY_READY_N':False}
        self.q=False;self.clk=False;self.since=None;self.last=None
        self.rc=0.;self.rc_logic=False;self.raw=False;self.delay=delay_ms
        self.tr=tau_rise_ms;self.tf=tau_fall_ms
        self.low=low_fraction;self.rise=rise_fraction;self.fall=fall_fraction
    def settle(self):
        for _ in range(96):
            change={}
            for c in self.parts:
                p=c['pins'];role=c['role'];get=lambda pin:bool(self.n.get(p[pin],False))
                if role in ['logic_and','logic_nand']:
                    for a,b,y in [('1','2','7'),('5','6','3')]:
                        if p[y] is not None:
                            v=get(a) and get(b);change[p[y]]=not v if role=='logic_nand' else v
                elif role=='logic_buffer':change[p['4']]=get('2')
                elif role=='logic_inverter_dual':
                    change[p['6']]=not get('1');change[p['4']]=not get('3')
            change[self.ff['pins']['5']]=self.q
            if all(self.n.get(k)==v for k,v in change.items()):return
            self.n.update(change)
        raise ValueError('No settled gate solution')
    def tick(self,now,inputs):
        if self.last is not None and now<self.last:
            self.since=None;self.n['CONTINUITY_READY_N']=False;self.q=False
        dt=max(0,now-self.last) if self.last is not None else 0
        target=1.0 if self.raw else self.low;tau=self.tr if self.raw else self.tf
        self.rc=target+(self.rc-target)*math.exp(-dt/tau)
        if self.rc>=self.rise:self.rc_logic=True
        if self.rc<=self.fall:self.rc_logic=False
        self.last=now;self.raw=bool(inputs['SW_ON_RAW'])
        self.n.update(inputs);self.n['LOCAL_SWITCH_RC']=self.rc_logic;self.settle()
        mr=bool(self.n.get('CONTINUITY_MR_N'))
        if not mr:self.since=None;self.n['CONTINUITY_READY_N']=False
        else:
            if self.since is None:self.since=now
            self.n['CONTINUITY_READY_N']=now-self.since>=self.delay
        self.settle();p=self.ff['pins'];clk=bool(self.n.get(p['1']));clear=bool(self.n.get(p['6']))
        if not clear:self.q=False
        elif clk and not self.clk:self.q=bool(self.n[p['2']])
        self.clk=clk;self.settle()
        return dict(time_ms=now,rc_fraction=self.rc,**{k:int(bool(self.n.get(k))) for k in
            ['SW_LOOP_OK_N','PACK_TEMP_OK_N','CORE_TEMP_OK_N','CONTINUITY_READY_N','LOCAL_ON_RESOLVED','RUN_OFF_SEEN','RUN_ARMED','RUN_ALLOW_HW','BOOST_ALLOW_HW']})

def main():
    file=ROOT/'electronics/power_network_B23b.json';cfg=json.loads(file.read_text());p={c['ref']:c for c in cfg['components']}
    settings=json.loads((ROOT/'config/continuity_B23b.json').read_text());design=cfg['continuity_design']
    checks=[]
    def check(name,ok):checks.append({'check':name,'pass':bool(ok)})
    audit=json.loads((ROOT/'research/b23b/pin_audit.json').read_text());spec={s['part']:s for s in audit['specifications']}
    audited=[]
    for c in cfg['components']:
        if c.get('part') in spec:
            check(c['ref']+' source pin identity',c['pin_names']==spec[c['part']]['pins']);audited.append(c['ref'])
    for s in spec.values():check(s['part']+' archive SHA',hashlib.sha256((ROOT/s['file']).read_bytes()).hexdigest()==s['sha256'])
    check('new comparator is not TLV1704 pinout',p['U20']['pins']['4']=='VBAT_PROT' and p['U20']['pins']['11']=='GND')
    check('switch EOL is at far end of both modeled conductors',p['R38']['pins']=={'1':'SW_REMOTE_SENSE','2':'SW_REMOTE_RETURN'})
    check('qualification MR is separate from its delayed reset output',p['U30']['pins']['3']=='CONTINUITY_MR_N' and p['U12']['pins']['6']=='CONTINUITY_READY_N')
    check('physical release remains DNP',p['R39']['population']=='DNP')
    tol=settings['resistor_tolerance_fraction'];budget=settings['comparator_threshold_error_budget_V']
    value=lambda ref:p[ref]['value_ohm']
    rc=design['rc'];cval=p[rc['capacitor']]['value_F'];rup=value(rc['pullup']);rs=value(rc['series'])
    cmax=cval*max(rc['capacitance_sensitivity_fraction'])
    tau_rise_ms=(rup+rs)*(1+tol)*cmax*1000;tau_fall_ms=rs*(1+tol)*cmax*1000
    low_frac=settings['rc_output_low_fraction_sensitivity'];rise_frac=settings['rc_rising_fraction_sensitivity'];fall_frac=settings['rc_falling_fraction_sensitivity']
    check('RC level sensitivity can reach both thresholds',0<=low_frac<fall_frac<rise_frac<1)
    check('CT resistor is within documented fixed-delay mode',40000<=value(design['qualification']['ct_resistor'])<=200000)
    def interval(refs,v):
        top,bottom=map(value,refs)
        a=[v*(bottom*b)/(top*t+bottom*b) for t,b in product([1-tol,1+tol],repeat=2)]
        return min(a),max(a)
    rows=[]
    states=['normal_off','normal_on','switch_signal_open','switch_return_open','switch_short_ground','switch_short_supply']
    states += [prefix+'_'+fault for prefix in ['pack','core'] for fault in ['signal_open','supply_open','return_open','short_ground','short_supply','temperature_trip']]
    aggregate={}
    for state in states:
        signal=[];window_margins=[];decode_margins=[];case_count=0
        # Vary only parameters that affect this state; do not inflate counts
        # with duplicated corners of a disconnected or unused element.
        normal=state.startswith('normal');wire=settings['wire_resistance_scenarios_ohm']
        ru_values=[1] if state.endswith('short_supply') else [1-tol,1+tol]
        re_values=[1-tol,1+tol] if normal else [1]
        ro_values=[1-tol,1+tol] if state=='normal_on' else [1]
        ws_values=wire if normal or state.endswith(('short_ground','short_supply')) else [0]
        wr_values=wire if normal else [0]
        for v,ru,re,ro,ws,wr,leak,vce in product(settings['vbat_scenarios_V'],ru_values,re_values,
                ro_values,ws_values,wr_values,settings['receiver_leakage_scenarios_A'],[0]):
            low=interval(design['dividers']['LOOP_LOW_REF'],v);high=interval(design['dividers']['LOOP_HIGH_REF'],v)
            if state.startswith('normal') or state.startswith('switch'):
                rp=value('R37')*ru;eol=value('R38')*re;on=value(design['switch']['r_on'])*ro+settings['switch_contact_closed_resistance_ohm']
                down=1/(1/eol+1/on) if state=='normal_on' else eol;down+=ws+wr
                if state.endswith(('signal_open','return_open')):s=v-leak*rp;kind='high_fault'
                elif state.endswith('short_ground'):down=ws;s=v*down/(rp+down)-leak*(rp*down/(rp+down));kind='low_fault'
                elif state.endswith('short_supply'):s=v-leak*ws;kind='high_fault'
                else:s=v*down/(rp+down)-leak*(rp*down/(rp+down));kind='healthy'
                if state in ['normal_off','normal_on']:
                    mid=interval(design['dividers']['SW_MID_REF'],v)
                    decode_margins.append(mid[0]-budget-s if state=='normal_on' else s-mid[1]-budget)
            else:
                prefix=state.split('_')[0].upper();c=design['thermal'][prefix];rp=value(c['r_pull'])*ru;down=value(c['r_term'])*re+ws+wr
                if state.endswith(('signal_open','supply_open','return_open','temperature_trip')):s=v-leak*rp;kind='high_fault'
                elif state.endswith('short_ground'):down=ws;s=v*down/(rp+down)-leak*(rp*down/(rp+down));kind='low_fault'
                else:s=v-leak*ws;kind='high_fault'
            if kind=='healthy':margin=min(s-low[1]-budget,high[0]-budget-s)
            elif kind=='high_fault':margin=s-high[1]-budget
            else:margin=low[0]-budget-s
            signal.append(s/v);window_margins.append(margin);case_count+=1
        aggregate[state]=dict(ratio_min=min(signal),ratio_max=max(signal),minimum_window_margin_V=min(window_margins),
                              minimum_decode_margin_V=min(decode_margins) if decode_margins else None,cases=case_count)
        check(state+' reduced-model margin',min(window_margins)>0 and (not decode_margins or min(decode_margins)>0))
        rows.append(dict(state=state,**aggregate[state]))
    # Thermal healthy on-state has a nonzero transmitter saturation drop.
    for prefix,c in design['thermal'].items():
        signals=[];margins=[]
        for v,r1,r2,ws,wr,leak,vce in product(settings['vbat_scenarios_V'],[1-tol,1+tol],[1-tol,1+tol],
                settings['wire_resistance_scenarios_ohm'],settings['wire_resistance_scenarios_ohm'],
                settings['receiver_leakage_scenarios_A'],settings['transmitter_vce_scenarios_V']):
            rp=value(c['r_pull'])*r1;down=value(c['r_term'])*r2+ws+wr
            s=(v*down+vce*rp)/(rp+down)-leak*(rp*down/(rp+down))
            low=interval(design['dividers']['LOOP_LOW_REF'],v);high=interval(design['dividers']['LOOP_HIGH_REF'],v)
            signals.append(s/v);margins.append(min(s-low[1]-budget,high[0]-budget-s))
        state=prefix.lower()+'_normal';aggregate[state]=dict(ratio_min=min(signals),ratio_max=max(signals),minimum_window_margin_V=min(margins),minimum_decode_margin_V=None,cases=len(signals));rows.append(dict(state=state,**aggregate[state]));check(state+' reduced-model margin',min(margins)>0)
    # Event model uses stable comparator outputs derived from these code classes.
    def inputs(on=False,release=True):return dict(UV_RUN_OK_N=True,MAIN_FLT_N=True,USB_ABSENT_RAW=True,BUILD_RUN_AUTH=release,
        SW_WINDOW_RAW_OK_N=True,SW_ON_RAW=on,PACK_WINDOW_RAW_OK_N=True,CORE_WINDOW_RAW_OK_N=True)
    trace=[]
    def event(sim,t,i,label):
        r=sim.tick(t,i);trace.append(dict(fixture_id=sim.fixture_id,requalification_ms=sim.delay,event=label,**r));return r
    fixture_counter=[0]
    def boot(on=False,delay=None,release=True):
        delay=design['qualification']['delay_ms'][1] if delay is None else delay
        sim=TimedLogic(cfg,delay_ms=delay,tau_rise_ms=tau_rise_ms,tau_fall_ms=tau_fall_ms,
                       low_fraction=low_frac,rise_fraction=rise_frac,fall_fraction=fall_frac)
        fixture_counter[0]+=1;sim.fixture_id='fixture_'+str(fixture_counter[0])
        i=inputs(on,release);sim.tick(0,i)
        for t in range(5,501,5):sim.tick(t,i)
        return sim,i,500
    sim,i,t=boot(on=True);check('boot ON cannot autoarm after RC/qualification',event(sim,t,i,'boot_on')['RUN_ALLOW_HW']==0)
    i['SW_ON_RAW']=False;sim.tick(505,i);sim.tick(605,i);i['SW_ON_RAW']=True;sim.tick(610,i)
    check('local OFF then ON can arm in reviewed fixture',event(sim,710,i,'local_cycle')['RUN_ALLOW_HW']==1)
    detections=[]
    for state in states[2:]:
        for delay in design['qualification']['delay_ms']:
            sim,i,t=boot(delay=delay);i['SW_ON_RAW']=True;sim.tick(t+5,i);sim.tick(t+105,i)
            fault=i.copy()
            if state.startswith('switch'):fault.update(SW_WINDOW_RAW_OK_N=False,SW_ON_RAW=False)
            elif state.startswith('pack'):fault['PACK_WINDOW_RAW_OK_N']=False
            else:fault['CORE_WINDOW_RAW_OK_N']=False
            out=event(sim,700,fault,state+'_detected')
            check(state+f' cuts run, delay={delay}',out['RUN_ALLOW_HW']==0 and out['BOOST_ALLOW_HW']==0)
            sim.tick(900,fault);sim.tick(1000,i)
            for now in range(1005,1601,5):sim.tick(now,i)
            recovered=event(sim,1605,i,state+'_restored_on')
            check(state+f' no restored-ON autoarm, delay={delay}',recovered['RUN_ALLOW_HW']==0)
            i['SW_ON_RAW']=False;sim.tick(1610,i);sim.tick(1710,i);i['SW_ON_RAW']=True;sim.tick(1715,i)
            local=event(sim,1815,i,state+'_local_off_on')
            check(state+f' requires OFF/ON recovery, delay={delay}',local['RUN_ALLOW_HW']==1)
            detections.append(dict(state=state,requalification_ms=delay,run_after_fault=out['RUN_ALLOW_HW'],run_after_restored_on=recovered['RUN_ALLOW_HW'],run_after_local_off_on=local['RUN_ALLOW_HW']))
    # Negative fixture: a 12ms requalification recreates a false arm while RC rises.
    sim,i,t=boot(on=True,delay=12);negative=event(sim,505,i,'NEGATIVE_12ms_forbidden_autoarm')['RUN_ALLOW_HW']==1
    check('too-short qualification negative fixture is detected',negative)
    sim,i,t=boot(on=True,release=False);check('DNP release holds off',sim.tick(505,i)['RUN_ALLOW_HW']==0)
    health_keys=['SW_WINDOW_RAW_OK_N','PACK_WINDOW_RAW_OK_N','CORE_WINDOW_RAW_OK_N','MAIN_FLT_N','UV_RUN_OK_N','USB_ABSENT_RAW']
    for bits in product([False,True],repeat=6):
        sim,i,t=boot();i['SW_ON_RAW']=True;sim.tick(505,i);sim.tick(605,i)
        fault={**i,**dict(zip(health_keys,bits))}
        out=sim.tick(700,fault)
        check('Boolean health veto '+str(bits),bool(out['RUN_ALLOW_HW'])==all(bits) and bool(out['BOOST_ALLOW_HW'])==all(bits))
        sim.tick(900,i)
        for now in range(905,1501,5):sim.tick(now,i)
        check('Boolean restored-ON remains disarmed '+str(bits),bool(sim.tick(1505,i)['RUN_ALLOW_HW'])==all(bits))
    # An active-loop transistor short and a stuck-healthy transmitter remain
    # indistinguishable from a legitimate 10k termination in this static model.
    v=3.7;rp=10000;rt=10000;healthy_short=v*rt/(rp+rt)
    low=interval(design['dividers']['LOOP_LOW_REF'],v);high=interval(design['dividers']['LOOP_HIGH_REF'],v)
    alias=low[1]+budget<healthy_short<high[0]-budget
    check('known stuck-normal alias is retained, not declared detected',alias)
    rise_ms=tau_rise_ms*(-math.log(1-rise_frac))
    check('conditional RC rise fits before minimum qualification',rise_ms<min(design['qualification']['delay_ms']))
    out=ROOT/'reports/b23b';out.mkdir(exist_ok=True)
    for filename,data in [('loop_ranges.csv',rows),('event_trace.csv',trace),('fault_recovery.csv',detections)]:
        with (out/filename).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(data[0]));w.writeheader();w.writerows(data)
    result=dict(status='CONDITIONAL_CHECKS_PASS_DESIGN_OPEN' if all(x['pass'] for x in checks) else 'FAIL',
        scope='Reduced DC resistor corner and abstract RC/timed gate calculations only; no semiconductor or hardware validation',
        network_sha256=hashlib.sha256(file.read_bytes()).hexdigest(),assumptions_sha256=hashlib.sha256((ROOT/'config/continuity_B23b.json').read_bytes()).hexdigest(),
        checks=checks,audited_instances=audited,range_cases=sum(row['cases'] for row in rows),fault_types=len(states)-2,recovery_runs=len(detections),boolean_health_combinations=64,ranges=aggregate,
        conditional_RC_rise_upper_ms=rise_ms,too_short_qualification_negative_reproduced=negative,
        unresolved_fault_aliases=['thermal transistor C-E short','sensor output/PCB trace open or stuck healthy',
            'sensor IC-only supply loss while its gate/supervisor remain powered','resistive shunt matching EOL code',
            'EOL or switch-resistor fault mimicking a legitimate switch position','welded switch contact'],
        static_healthy_alias_reproduced=alias,physical_safety_acceptance=False,spice_executed=False,
        failures=[x['check'] for x in checks if not x['pass']])
    (out/'continuity_checks.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ['status','range_cases','fault_types','recovery_runs','failures']}))
    if result['failures']:raise SystemExit(1)
if __name__=='__main__':main()
