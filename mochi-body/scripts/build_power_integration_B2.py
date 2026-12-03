#!/usr/bin/env python3
"""Merge existing candidates; add latched phase requests and real permission paths."""
import copy
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    cfgpath=ROOT/'config/power_integration_B2.json';cfg=json.loads(cfgpath.read_text())
    inputs=['electronics/power_network_B24.json','electronics/charge_monitor_B2.json','electronics/charge_session_B2.json']
    original=[json.loads((ROOT/p).read_text()) for p in inputs]
    d=copy.deepcopy(original[0]);parts=d['components'];groups=copy.deepcopy(json.loads((ROOT/'config/power_integration_groups_B2.json').read_text()))
    for prefix,src in [('CM1',original[1]),('CS1',original[2])]:
        additions=[copy.deepcopy(c) for c in src['components'] if c['role']!='logical_boundary']
        parts+=additions;ids={c['ref'] for c in additions}
        for g in src['groups']:
            refs=[r for r in g['refs'] if r in ids]
            if refs:groups.append(dict(name=prefix+' '+g['name'],refs=refs))
    p={c['ref']:c for c in parts};assert len(p)==len(parts)
    # Stronger default resistors and monitor pullups accommodate the merged fanout.
    for c in parts:
        if c['role']=='resistor' and c['pins'].get('1')=='VBAT_PROT' and c['pins'].get('2') in {
                'CM_SOURCE_STATIC_OK','CM_PROTECTED_READY','CM_CHARGER_READY','CM_SOURCE_QUALIFIED'}:
            c['value_ohm']=cfg['monitor_pullup_ohm'];c['origin']='IP1 merged-fanout candidate override'
    for ref in ['R29','R30','R68']:p[ref]['value_ohm']=cfg['strong_pulldown_ohm']
    # Do not let dropping the actual enable erase an active request before the
    # session latch has recorded a fault. Requests are independent flip-flop states.
    p['UCS10']['pins']['3']='IP_CS_CLEAR_INTERMEDIATE'
    ui=0;ri=0;ci=0;pool={}
    def add(ref,part,role,pins,names=None,ids=None,**extra):
        c=dict(ref=ref,part=part,role=role,pins=pins,pin_names=names or {k:k for k in pins},source_ids=ids or [],selection_status='CANDIDATE_NOT_RELEASED',**extra)
        parts.append(c);p[ref]=c;return c
    def resistor(a,b,value,**kw):
        nonlocal ri
        ri+=1;return add(f'RIP{ri}',None,'resistor',{'1':a,'2':b},value_ohm=value,tolerance_fraction=.01,**kw)
    def capacitor(a,b,value,**kw):
        nonlocal ci
        ci+=1;return add(f'CIP{ci}',None,'capacitor',{'1':a,'2':b},value_F=value,voltage_rating_V=10,**kw)
    def ic(part,role,pins,names,ids):
        nonlocal ui
        ui+=1;c=add(f'UIP{ui}',part,role,pins,names,ids);capacitor('VBAT_PROT','GND',1e-7);return c
    dual_names={'1':'1A','2':'1B','3':'2Y','4':'GND','5':'2A','6':'2B','7':'1Y','8':'VCC'}
    def gate(kind,a,b,y):
        if kind not in pool:
            family,source={'and':('08','B229'),'or':('32','B230'),'nand':('00','B235')}[kind]
            c=ic('SN74LVC2G'+family+'DCUR','logic_'+kind,
                 {'1':'GND','2':'GND','3':None,'4':'GND','5':'GND','6':'GND','7':None,'8':'VBAT_PROT'},dual_names,[source])
            pool[kind]=(c,0)
        c,index=pool[kind];a_pin,b_pin,y_pin=[('1','2','7'),('5','6','3')][index]
        c['pins'].update({a_pin:a,b_pin:b,y_pin:y})
        if index:del pool[kind]
        else:pool[kind]=(c,1)
    def invert(a,y):
        if 'inv' not in pool:
            c=ic('SN74LVC2G14DBVR','logic_inverter_dual',{'1':'GND','2':'GND','3':'GND','4':None,'5':'VBAT_PROT','6':None},
                 {'1':'1A','2':'GND','3':'2A','4':'2Y','5':'VCC','6':'1Y'},['B231']);pool['inv']=(c,0)
        c,index=pool['inv'];a_pin,y_pin=[('1','6'),('3','4')][index];c['pins'].update({a_pin:a,y_pin:y})
        if index:del pool['inv']
        else:pool['inv']=(c,1)
    def chain_and(signals,out):
        current=signals[0]
        for index,n in enumerate(signals[1:]):
            result=out if index==len(signals)-2 else out+'_P'+str(index)
            gate('and',current,n,result);current=result
    def timer(name,mr,out,timeout=False):
        ct=name+'_CT'
        c=ic('TPS3808G30DBVR','integration_timeout' if timeout else 'integration_qualifier',
             {'1':out,'2':'GND','3':mr,'4':ct,'5':'VBAT_PROT','6':'VBAT_PROT'},
             {'1':'RESET','2':'GND','3':'MR','4':'CT','5':'SENSE','6':'VDD'},['B225'])
        scale=cfg['timeout_CT_F']/cfg['timeout_reference_CT_F']
        c['timer_id']=name;c['timer_scenarios_ms']=[t*scale for t in cfg['timeout_table_min_typ_max_ms']] if timeout else cfg['phase_qualification_delay_ms']
        if timeout:capacitor(ct,'GND',cfg['timeout_CT_F'],effective_capacitance_is_unverified=True)
        else:resistor('VBAT_PROT',ct,100000)
        resistor('VBAT_PROT',out,10000)
    def group(name,func):
        pool.clear();start=len(parts);func();groups.append(dict(name='IP1 '+name,refs=[c['ref'] for c in parts[start:]]));pool.clear()
    def authorization():
        resistor('VBAT_PROT','IP_BUILD_CHARGE_AUTH',0,population=cfg['charge_authorization_link_population'],note='Physical charge release link; DNP. Not controllable by firmware/network.')
        resistor('IP_BUILD_CHARGE_AUTH','GND',10000)
        gate('and','CS_AON_READY','LOCAL_ON_RESOLVED','IP_PHASE_CLEAR_N')
        chain_and(['CM_SOURCE_QUALIFIED','CS_SESSION_ARMED','IP_BUILD_CHARGE_AUTH','IP_PHASE_CLEAR_N'],'IP_START_CLOCK')
        for clock,out in [('IP_START_CLOCK','CS_REQ_INPUT'),('IP_PATH_CLOCK','CS_REQ_PATH'),('IP_CE_CLOCK','CS_REQ_CE')]:
            ic('SN74LVC1G74DCUR','integration_phase_latch',
               {'1':clock,'2':'VBAT_PROT','3':None,'4':'GND','5':out,'6':'IP_PHASE_CLEAR_N','7':'VBAT_PROT','8':'VBAT_PROT'},
               {'1':'CLK','2':'D','3':'Q_N','4':'GND','5':'Q','6':'CLR_N','7':'PRE_N','8':'VCC'},['B226'])
    group('latched requests',authorization)
    def timers():
        gate('and','CS_REQ_INPUT','CM_PROTECTED_READY','IP_PROTECTED_QUALIFY')
        gate('and','CS_REQ_PATH','CM_CHARGER_READY','IP_CHARGER_QUALIFY')
        timer('protected','IP_PROTECTED_QUALIFY','IP_PROTECTED_QUALIFIED')
        timer('charger','IP_CHARGER_QUALIFY','IP_CHARGER_QUALIFIED')
        timer('input_timeout','CS_REQ_INPUT','IP_INPUT_TIMEOUT',True)
        timer('path_timeout','CS_REQ_PATH','IP_PATH_TIMEOUT',True)
    group('qualification and timeout',timers)
    def static_health():chain_and(cfg['static_health_inputs'],'IP_HARD_GUARD')
    group('static physical health',static_health)
    def phase_health():
        invert('CS_REQ_PATH','IP_NOT_REQ_PATH');invert('CS_REQ_CE','IP_NOT_REQ_CE')
        invert('IP_INPUT_TIMEOUT','IP_INPUT_NOT_TIMED_OUT');invert('IP_PATH_TIMEOUT','IP_PATH_NOT_TIMED_OUT')
        gate('or','IP_NOT_REQ_PATH','CM_PROTECTED_READY','IP_PROTECTED_HOLD_OK')
        gate('or','IP_NOT_REQ_CE','CM_CHARGER_READY','IP_CHARGER_HOLD_OK')
        gate('or','IP_INPUT_NOT_TIMED_OUT','CS_REQ_PATH','IP_INPUT_DEADLINE_OK')
        gate('or','IP_PATH_NOT_TIMED_OUT','CS_REQ_CE','IP_PATH_DEADLINE_OK')
        gate('or','IP_NOT_REQ_PATH','CS_REQ_INPUT','IP_INPUT_ORDER_OK')
        gate('or','IP_NOT_REQ_CE','CS_REQ_PATH','IP_PATH_ORDER_OK')
        chain_and(['IP_PROTECTED_HOLD_OK','IP_CHARGER_HOLD_OK','IP_INPUT_DEADLINE_OK','IP_PATH_DEADLINE_OK','IP_INPUT_ORDER_OK','IP_PATH_ORDER_OK'],'IP_STAGE_GUARD')
    group('stage-dependent health',phase_health)
    def feedback():
        # Separate nets/outputs handle the specifically identified aggregation
        # wire stuck-high case; common devices and sensor faults remain open.
        gate('and','IP_HARD_GUARD','IP_STAGE_GUARD','CS_HEALTH_OK')
        gate('and','IP_HARD_GUARD','IP_STAGE_GUARD','IP_DRIVER_HEALTH')
        invert('IP_DRIVER_HEALTH','IP_DRIVER_HEALTH_BAD')
        gate('nand','CS_REQ_ANY','IP_DRIVER_HEALTH_BAD','IP_DIRECT_TRIP_N')
        gate('and','IP_CS_CLEAR_INTERMEDIATE','IP_DIRECT_TRIP_N','CS_CLEAR_N')
        chain_and(['CS_CHARGE_ALLOWED','IP_DRIVER_HEALTH','IP_BUILD_CHARGE_AUTH','IP_PHASE_CLEAR_N'],'IP_ACTUAL_PERMIT')
        gate('and','CS_REQ_INPUT','IP_ACTUAL_PERMIT','INPUT_ALLOW_HW')
        gate('and','CS_REQ_PATH','IP_ACTUAL_PERMIT','CHARGE_PATH_ALLOW_HW')
        gate('and','CS_REQ_CE','IP_ACTUAL_PERMIT','CHARGE_CE_ALLOW_HW')
        chain_and(['IP_PROTECTED_QUALIFIED','IP_ACTUAL_PERMIT','CS_REQ_INPUT'],'IP_PATH_CLOCK')
        chain_and(['IP_CHARGER_QUALIFIED','IP_ACTUAL_PERMIT','CS_REQ_PATH'],'IP_CE_CLOCK')
    group('latch capture and real enables',feedback)
    assert len({c['ref'] for c in parts})==len(parts)
    assigned=[r for g in groups for r in g['refs']];assert len(assigned)==len(set(assigned))==len(parts) and set(assigned)=={c['ref'] for c in parts}
    d.update(revision='IP1',date=cfg['date'],release_status=cfg['status'],components=parts,groups=groups,
             main_power_integrated=True,pin_network_charge_control_implemented=True,physical_hardware_built=False,
             stage_sequencer_implemented=True,health_input_implemented=True,review_approved=False,manufacturing_release=False,
             source_class_latch_implemented=False,source_class_policy=cfg['source_class_policy'],physical_usb_unplug_proven=False,
             config_sha256=hashlib.sha256(cfgpath.read_bytes()).hexdigest(),
             source_network_hashes={path:hashlib.sha256((ROOT/path).read_bytes()).hexdigest() for path in inputs},
             native_schematic='electronics/kicad_power_integration_B2/mochi_power_integration_B2.kicad_sch',
             native_erc_report='reports/power_integration_B2/erc.json',
             erc_execution_evidence='reports/power_integration_B2/native_verification.json',
             gate_level_validation_scope='IP1 ideal component graph with declared source/plant fixtures and 10ms sampling; no analog, asynchronous timing or physical qualification.')
    for b in d['unresolved_blocks']:
        if b['id']=='CHARGE_LOGIC':b.update(state='INTEGRATED_CANDIDATE_DYNAMIC_AND_FAILURE_REVIEW_OPEN',note='Actual gate/flip-flop/timer drivers now declared. No physical build, asynchronous timing, all-fault diagnosis or safety approval. Charge release link DNP.')
    d['known_limitations']=cfg['limits']+d['known_limitations'][:6]
    d['logical_gate_contract'].update(INPUT_ALLOW_HW='CS_REQ_INPUT AND IP_ACTUAL_PERMIT',CHARGE_PATH_ALLOW_HW='CS_REQ_PATH AND IP_ACTUAL_PERMIT',CHARGE_CE_ALLOW_HW='CS_REQ_CE AND IP_ACTUAL_PERMIT')
    (ROOT/'electronics/power_integration_B2.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(instances=len(parts),groups=len(groups),new_ICs=ui,charge_release_link='DNP')))


if __name__=='__main__':main()
