"""Ideal control-graph model for IP1, with declared sensor/plant boundaries.

No semiconductor, propagation, ADC noise, analog power conversion or physical
fault diagnosis is simulated. Test-only release authorization never edits DNP.
"""


def settle(parts,nodes,forced=None):
    n=dict(nodes);forced=forced or {};n.update(forced)
    for _ in range(80):
        changed=False
        for c in parts:
            p=c['pins'];role=c['role'];updates={}
            if role in ['logic_and','logic_or','logic_nand']:
                for a,b,y in [('1','2','7'),('5','6','3')]:
                    if p[y] is None:continue
                    x,z=bool(n.get(p[a],False)),bool(n.get(p[b],False))
                    updates[p[y]]=(x and z) if role=='logic_and' else (x or z) if role=='logic_or' else not(x and z)
            elif role=='logic_inverter_dual':
                for a,y in [('1','6'),('3','4')]:
                    if p[y] is not None:updates[p[y]]=not bool(n.get(p[a],False))
            for name,v in updates.items():
                if name in forced:continue
                if n.get(name) is not v:n[name]=v;changed=True
        n.update(forced)
        if not changed:return n
    raise AssertionError('Control combinational graph did not settle')


class IntegratedCircuit:
    def __init__(self,network,cfg,cm,cs,qual_ms=300,timeout_ms=1030):
        self.net,self.cfg,self.cm,self.cs=network,cfg,cm,cs
        self.control=[c for c in network['components'] if c['ref'].startswith(('UCS','UIP'))]
        self.ffs=[c for c in self.control if c['role'] in ['session_dff','integration_phase_latch']]
        self.timers=[c for c in network['components'] if c['ref'].startswith(('UCS','UIP','UCM')) and c['role'] in
                     ['aon_supervisor','quiet_qualifier','source_qualification_supervisor','integration_qualifier','integration_timeout']]
        self.q={c['ref']:False for c in self.ffs};self.clock={c['ref']:False for c in self.ffs}
        self.since={c['ref']:None for c in self.timers};self.timerout={c['ref']:False for c in self.timers}
        self.qual_ms,self.timeout_ms=qual_ms,timeout_ms;self.last_time=None

    def tick(self,t,signals=None,forced=None):
        s=signals or {};forced=forced or {}
        assert self.last_time is None or t>=self.last_time
        self.last_time=t;vb=s.get('battery_V',3.7)
        if vb<1.8:
            self.q={k:False for k in self.q};self.since={k:None for k in self.since}
            return dict(logic_power_valid=False,INPUT_ALLOW_HW=None,CHARGE_PATH_ALLOW_HW=None,CHARGE_CE_ALLOW_HW=None)
        raw=s.get('raw_V',0.);prot=s.get('protected_V',0.);chg=s.get('charger_V',0.)
        # Nominal thresholds only. Full sensitivity bounds are separate artifacts.
        eligible=s.get('rp_mode','none') in ['1.5A','3A']
        source=4.48<=raw<=5.6 and eligible and s.get('usb_control_supply_ok',True)
        defaults={k:True for k in self.cfg['static_health_inputs'] if k!='CM_SOURCE_STATIC_OK'}
        n={**defaults,**{k:v for k,v in s.items() if k in defaults},'VBAT_PROT':True,'GND':False,
           'CM_SOURCE_STATIC_OK':source,'CM_PROTECTED_READY':4.304<=prot<=5.6,'CM_CHARGER_READY':4.304<=chg<=5.6,
           'CS_LOW_VOLTAGES':raw<.789 and chg<.789,
           'LOCAL_ON_RESOLVED':s.get('local_on',False),'RUN_OFF_SEEN':s.get('off_seen',False),
           'IP_BUILD_CHARGE_AUTH':s.get('test_release_link',False)}
        for c in self.ffs:n[c['pins']['5']]=self.q[c['ref']]
        for c in self.timers:n[c['pins']['1']]=self.timerout[c['ref']]
        for _ in range(30):
            old=(tuple(self.q.values()),tuple(self.timerout.values()))
            n=settle(self.control,n,forced)
            for c in self.timers:
                p=c['pins'];active=vb>=2.79 and bool(n.get(p['3'],False));key=c['ref']
                if not active:self.since[key]=None
                elif self.since[key] is None:self.since[key]=t
                delay=20 if c['role']=='aon_supervisor' else self.timeout_ms if c['role']=='integration_timeout' else self.qual_ms
                value=active and t-self.since[key]>=delay
                self.timerout[key]=value;n[p['1']]=value
            n=settle(self.control,n,forced)
            for c in self.ffs:
                p=c['pins'];key=c['ref'];clock=bool(n.get(p['1'],False))
                if not n.get(p['6'],False):self.q[key]=False
                elif clock and not self.clock[key]:self.q[key]=bool(n.get(p['2'],False))
                self.clock[key]=clock;n[p['5']]=self.q[key]
            n=settle(self.control,n,forced)
            if old==(tuple(self.q.values()),tuple(self.timerout.values())):break
        else:raise AssertionError('Sequential zero-delay graph did not settle')
        n.update(logic_power_valid=True,time_ms=t)
        return n


class Harness:
    """Declared ideal rails rise after a fixed test delay; not converter SPICE."""
    def __init__(self,model,release=False,rise_ms=50,protected_stalled=False,charger_stalled=False):
        self.model=model;self.release=release;self.rise_ms=rise_ms;self.protected_stalled=protected_stalled;self.charger_stalled=charger_stalled
        self.last={};self.input_since=None;self.path_since=None;self.off_seen=False;self.t=-10;self.rows=[]

    def step(self,t,**options):
        raw=options.pop('raw_V',0.);on=options.pop('local_on',False);mode=options.pop('rp_mode','1.5A')
        forced=options.pop('forced',None)
        if raw>.8:self.off_seen=False
        elif not on:self.off_seen=True
        for signal,attr in [('INPUT_ALLOW_HW','input_since'),('CHARGE_PATH_ALLOW_HW','path_since')]:
            if not self.last.get(signal,False):setattr(self,attr,None)
            elif getattr(self,attr) is None:setattr(self,attr,t)
        prot=0. if self.protected_stalled or self.input_since is None or t-self.input_since<self.rise_ms else 4.9
        chg=0. if self.charger_stalled or self.path_since is None or t-self.path_since<self.rise_ms else 4.8
        prot=options.pop('protected_V',prot);chg=options.pop('charger_V',chg)
        s=dict(raw_V=raw,local_on=on,rp_mode=mode,protected_V=prot,charger_V=chg,off_seen=self.off_seen,test_release_link=self.release,**options)
        n=self.model.tick(t,s,forced);self.last=n;self.t=t
        fields=['INPUT_ALLOW_HW','CHARGE_PATH_ALLOW_HW','CHARGE_CE_ALLOW_HW','CS_REQ_INPUT','CS_REQ_PATH','CS_REQ_CE',
                'CS_SESSION_ARMED','CS_HEALTH_OK','IP_DRIVER_HEALTH','IP_INPUT_TIMEOUT','IP_PATH_TIMEOUT']
        self.rows.append(dict(time_ms=t,raw_V=raw,protected_V=prot,charger_V=chg,local_on=on,rp_mode=mode,**{k:n.get(k) for k in fields}))
        return n

    def advance(self,end,**options):
        for t in range(self.t+10,end+1,10):self.step(t,**options)
        return self.last

    def boot_and_charge(self):
        self.advance(1000,raw_V=0.,local_on=False)
        self.advance(1100,raw_V=0.,local_on=True)
        return self.advance(3500,raw_V=5.,local_on=True)
