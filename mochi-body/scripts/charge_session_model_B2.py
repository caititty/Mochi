"""Ideal event model of the CS1 component graph, not an analog simulator.

Combinational logic is evaluated from actual declared package pin connections.
Supervisors use explicit delay scenarios; analog monitors use nominal hysteresis.
No metastability, propagation or semiconductor fault proof is implied.
"""


def settle(network,nodes):
    result=dict(nodes)
    for _ in range(40):
        changed=False
        for c in network['components']:
            role=c['role'];p=c['pins'];updates={}
            if role in ['logic_and','logic_or','logic_nand']:
                for a,b,y in [('1','2','7'),('5','6','3')]:
                    if p[y] is None:continue
                    x1,x2=bool(result.get(p[a],False)),bool(result.get(p[b],False))
                    v=(x1 and x2) if role=='logic_and' else (x1 or x2) if role=='logic_or' else not(x1 and x2)
                    updates[p[y]]=v
            elif role=='logic_inverter_dual':
                updates={p['6']:not bool(result.get(p['1'],False)),p['4']:not bool(result.get(p['3'],False))}
            for net,value in updates.items():
                if result.get(net) is not value:result[net]=value;changed=True
        if not changed:return result
    raise AssertionError('Combinational graph did not converge')


class SessionCircuit:
    def __init__(self,network,config,delays=(300,300,20)):
        self.network,self.cfg=network,config
        self.delay1,self.delay2,self.aon_delay=delays
        self.q=None;self.prev_clock=False;self.aon_since=None;self.quiet_since=None;self.last_time=None
        self.low_ready={'VBUS_RAW':False,'CHG_IN':False}
        self.low_ratios={}
        for c in network['components']:
            if c['role']=='precision_window':
                sense=c['pins']['4']
                top=next(r for r in network['components'] if r['role']=='resistor' and r['pins']['2']==sense)
                bottom=next(r for r in network['components'] if r['role']=='resistor' and r['pins']=={'1':sense,'2':'GND'})
                self.low_ratios[top['pins']['1']]=1+top['value_ohm']/bottom['value_ohm']
        self.dff=next(c for c in network['components'] if c['role']=='session_dff')

    def step(self,t,**inputs):
        assert self.last_time is None or t>=self.last_time,'Event time must be monotonic'
        self.last_time=t
        signals={**self.cfg['input_defaults'],**inputs}
        battery=signals.get('battery_V',3.7)
        clock=bool(signals['LOCAL_ON_RESOLVED'])
        if battery<1.8:
            self.q=None;self.aon_since=None;self.quiet_since=None;self.prev_clock=clock
            return dict(time_ms=t,logic_power_valid=False,CS_SESSION_ARMED=None,CS_CHARGE_ALLOWED=None)
        sense=battery>=self.cfg['supervisor_threshold_V']
        if not sense:self.aon_since=None
        elif self.aon_since is None:self.aon_since=t
        aon=sense and t-self.aon_since>=self.aon_delay
        for input_net in self.low_ready:
            voltage=float(signals.get(input_net,5.0))
            upper=self.cfg['comparator_rising_reference_V'][1]*self.low_ratios[input_net]
            lower=self.cfg['comparator_falling_reference_V'][1]*self.low_ratios[input_net]
            if self.low_ready[input_net] and voltage>upper:self.low_ready[input_net]=False
            elif not self.low_ready[input_net] and voltage<lower:self.low_ready[input_net]=True
        nodes={k:bool(v) for k,v in signals.items() if k in self.cfg['input_defaults']}
        nodes.update(VBAT_PROT=True,GND=False,CS_AON_READY=aon,
                     CS_LOW_VOLTAGES=all(self.low_ready.values()),CS_SESSION_ARMED=bool(self.q),
                     CS_QUIET_STAGE1=False,CS_QUIET_QUALIFIED=False)
        nodes=settle(self.network,nodes)
        quiet=nodes['CS_QUIET_STATIC'] and sense
        if not quiet:self.quiet_since=None
        elif self.quiet_since is None:self.quiet_since=t
        # Infer the second supervisor's MR edge at the first release deadline.
        # This avoids introducing a sampling-period delay into the ideal model.
        stage1=quiet and t-self.quiet_since>=self.delay1
        stage2=quiet and t-self.quiet_since>=self.delay1+self.delay2
        nodes.update(CS_QUIET_STAGE1=stage1,CS_QUIET_QUALIFIED=stage2)
        nodes=settle(self.network,nodes)
        p=self.dff['pins']
        if not nodes[p['6']]:self.q=False
        elif clock and not self.prev_clock:self.q=bool(nodes[p['2']])
        self.prev_clock=clock
        nodes[p['5']]=bool(self.q)
        nodes=settle(self.network,nodes)
        nodes.update(time_ms=t,logic_power_valid=True)
        return nodes
