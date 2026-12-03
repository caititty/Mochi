#!/usr/bin/env python3
"""Candidate supervised loops; prior B2.3a files remain a historical baseline."""
from pathlib import Path
import copy
import json

ROOT=Path(__file__).resolve().parents[1]

def main():
    d=copy.deepcopy(json.loads((ROOT/'electronics/power_network_B23.json').read_text()))
    d.update(revision='B2.3b',release_status='SUPERVISED_LOOP_CANDIDATE_NOT_FOR_HARDWARE',
             native_schematic='electronics/kicad_B23b/mochi_power_B23b.kicad_sch',
             native_erc_report='reports/b23b/kicad_erc.json',erc_execution_evidence='reports/b23b/kicad_verification.json')
    p={c['ref']:c for c in d['components']};new=[]
    def add(ref,part,role,pins,names,sources,**kw):
        c=dict(ref=ref,part=part,role=role,pins=pins,pin_names=names,source_ids=sources,
               selection_status='CANDIDATE_NOT_RELEASED',**kw);new.append(c);return c
    rn=43;cn=28
    def resistor(a,b,value,location='main'):
        nonlocal rn;rn+=1
        c=add(f'R{rn}',None,'resistor',{'1':a,'2':b},{'1':'1','2':'2'},[],
              value_ohm=value,tolerance_fraction=.01,location=location,origin='PROJECT_CANDIDATE')
        return c['ref']
    def cap(a,b,value,location='main'):
        nonlocal cn;cn+=1
        return add(f'C{cn}',None,'capacitor',{'1':a,'2':b},{'1':'1','2':'2'},[],
                   value_F=value,voltage_rating_V=10,location=location,origin='PROJECT_CANDIDATE')['ref']
    def wire(ref,a,b,bundle):
        add(ref,None,'harness_conductor',{'1':a,'2':b},{'1':'board','2':'remote'},[],bundle=bundle,
            resistance_sweep_ohm=[.01,1,10],origin='ASSUMED_PRESSURE_RANGE_NOT_CABLE_SPEC')
    def buf(ref,a,y):
        return add(ref,'SN74LVC1G17DBVR','logic_buffer',{'1':None,'2':a,'3':'GND','4':y,'5':'VBAT_PROT'},
                   {'1':'NC','2':'A','3':'GND','4':'Y','5':'VCC'},['B227'])
    dualnames=dict(zip(map(str,range(1,9)),['1A','1B','2Y','GND','2A','2B','1Y','VCC']))
    def dual(ref,a,b,y,c,e,z,vdd='VBAT_PROT',gnd='GND',location='main'):
        return add(ref,'SN74LVC2G08DCUR','logic_and',dict(zip(map(str,range(1,9)),[a,b,z,gnd,c,e,y,vdd])),dualnames.copy(),['B229'],location=location)
    # Two-wire switch: permanent remote EOL, plus a switched parallel resistor.
    p['J4'].update(role='harness_connector_contract',pins={'1':'SW_LOOP_SENSE','2':'GND'},
                   pin_names={'1':'sense','2':'return'},note='Logical 2-wire connector; exact SKU and polarity keying TBD.')
    p['R37']['pins']={'1':'VBAT_PROT','2':'SW_LOOP_SENSE'}
    p['R38'].update(pins={'1':'SW_REMOTE_SENSE','2':'SW_REMOTE_RETURN'},location='switch_remote')
    ron=resistor('SW_REMOTE_SENSE','SW_CONTACT_TOP',10000,'switch_remote')
    add('SW1',None,'switch_contract',{'1':'SW_CONTACT_TOP','2':'SW_REMOTE_RETURN'},
        {'1':'contact','2':'return'},[],location='switch_remote',note='SPST contact model, actual switch SKU/geometry/contact rating unselected.')
    wire('W1','SW_LOOP_SENSE','SW_REMOTE_SENSE','switch');wire('W2','GND','SW_REMOTE_RETURN','switch')
    # Decode and finite RC filtering replace the old SPDT NAND latch.
    p['U13'].update(part='SN74LVC2G14DBVR',role='logic_inverter_dual',source_ids=['B231'],
                   pins={'1':'LOCAL_SWITCH_RC','2':'GND','3':'LOCAL_OFF_RESOLVED','4':'LOCAL_ON_RESOLVED','5':'VBAT_PROT','6':'LOCAL_OFF_RESOLVED'},
                   pin_names={'1':'1A','2':'GND','3':'2A','4':'2Y','5':'VCC','6':'1Y'})
    for c in d['components']:
        c['pins']={pin:{'LOCAL_OFF_DEBOUNCED':'LOCAL_OFF_RESOLVED','LOCAL_ON_DEBOUNCED':'LOCAL_ON_RESOLVED'}.get(net,net) for pin,net in c['pins'].items()}
    pullup=resistor('VBAT_PROT','SW_ON_RAW',10000)
    series=resistor('SW_ON_RAW','LOCAL_SWITCH_RC',10000)
    rc_cap=cap('LOCAL_SWITCH_RC','GND',1e-6)
    # Shared ratiometric limits, deliberately far from valid EOL code levels.
    dividers={}
    for name,top,bottom in [('LOOP_LOW_REF',40200,10000),('LOOP_HIGH_REF',4320,10000),('SW_MID_REF',14000,10000)]:
        dividers[name]=[resistor('VBAT_PROT',name,top),resistor(name,'GND',bottom)]
    compnames=dict(zip(map(str,range(1,15)),['OUT_A','IN_A_N','IN_A_P','VCC','IN_B_P','IN_B_N','OUT_B','OUT_C','IN_C_N','IN_C_P','VEE','IN_D_P','IN_D_N','OUT_D']))
    def comp(ref,channels):
        pins={'4':'VBAT_PROT','11':'GND'}
        for (minus,plus,out),(pn,pp,po) in zip(channels,[('2','3','1'),('6','5','7'),('9','10','8'),('13','12','14')]):
            pins.update({pn:minus,pp:plus,po:out})
        return add(ref,'TLV7044PWR','window_comparator_quad',pins,compnames.copy(),['B240'])
    comp('U20',[('LOOP_LOW_REF','SW_LOOP_SENSE','SW_WINDOW_RAW_OK_N'),
                ('SW_LOOP_SENSE','LOOP_HIGH_REF','SW_WINDOW_RAW_OK_N'),
                ('SW_LOOP_SENSE','SW_MID_REF','SW_ON_RAW'),
                ('LOOP_LOW_REF','PACK_LOOP_SENSE','PACK_WINDOW_RAW_OK_N')])
    comp('U21',[('PACK_LOOP_SENSE','LOOP_HIGH_REF','PACK_WINDOW_RAW_OK_N'),
                ('LOOP_LOW_REF','CORE_LOOP_SENSE','CORE_WINDOW_RAW_OK_N'),
                ('CORE_LOOP_SENSE','LOOP_HIGH_REF','CORE_WINDOW_RAW_OK_N'),
                ('LOOP_HIGH_REF','GND',None)])
    for raw,out,ref in [('SW_WINDOW_RAW_OK_N','SW_LOOP_OK_N','U23'),
                         ('PACK_WINDOW_RAW_OK_N','PACK_TEMP_OK_N','U24'),
                         ('CORE_WINDOW_RAW_OK_N','CORE_TEMP_OK_N','U25')]:
        resistor('VBAT_PROT',raw,10000);buf(ref,raw,out)
    dual('U22','SW_LOOP_OK_N','PACK_TEMP_OK_N','CONTACT_HEALTH_A',
         'CORE_TEMP_OK_N','MAIN_FLT_N','CONTACT_HEALTH_B')
    dual('U31','CONTACT_HEALTH_A','CONTACT_HEALTH_B','ALL_LOOP_RAW_OK_N',
         'ALL_LOOP_RAW_OK_N','USB_ABSENT_HW','CONTINUITY_MR_N')
    # Requalification time prevents a restored ON wire from creating a new arm.
    add('U30','TPS3808G30DBVR','continuity_requalification',
        {'1':'CONTINUITY_READY_N','2':'GND','3':'CONTINUITY_MR_N','4':'CONTINUITY_CT','5':'VBAT_PROT','6':'VBAT_PROT'},
        {'1':'RESET_N','2':'GND','3':'MR_N','4':'CT','5':'SENSE','6':'VDD'},['B225'])
    ct=resistor('VBAT_PROT','CONTINUITY_CT',100000)
    resistor('VBAT_PROT','CONTINUITY_READY_N',10000)
    p['U12']['pins'].update({'7':'RUN_HEALTH_PRE','5':'RUN_HEALTH_PRE','6':'CONTINUITY_READY_N'})
    remote_configs={}
    for prefix,sensor,gate,sup,tx,wirestart in [('PACK','U8','U26','U28','Q2',3),('CORE','U9','U27','U29','Q3',6)]:
        vdd=prefix+'_SENSOR_VDD';gnd=prefix+'_SENSOR_GND';raw=prefix+'_SENSOR_RAW_OK_N'
        c=p[sensor];c['location']=prefix.lower()+'_remote'
        c['pins'].update({'3':gnd,'4':raw,'5':vdd,'6':raw})
        for ref in (['R13','R14'] if prefix=='PACK' else ['R15','R16']):
            p[ref]['pins']['2']=gnd;p[ref]['location']=prefix.lower()+'_remote'
        pull=p['R26' if prefix=='PACK' else 'R27'];pull['pins']={'1':vdd,'2':raw};pull['location']=prefix.lower()+'_remote'
        # Keep the gate powered only from its own remote sensor rails.
        dual(gate,raw,prefix+'_SENSOR_UV_OK_N',prefix+'_TX_DRIVE',
             gnd,gnd,None,vdd,gnd,prefix.lower()+'_remote')
        add(sup,'TPS3808G30DBVR','remote_sensor_supervisor',
            {'1':prefix+'_SENSOR_UV_OK_N','2':gnd,'3':vdd,'4':None,'5':vdd,'6':vdd},
            {'1':'RESET_N','2':'GND','3':'MR_N','4':'CT','5':'SENSE','6':'VDD'},['B225'],location=prefix.lower()+'_remote')
        resistor(vdd,prefix+'_SENSOR_UV_OK_N',10000,prefix.lower()+'_remote')
        base=prefix+'_TX_BASE';collector=prefix+'_TX_COLLECTOR'
        rb=resistor(prefix+'_TX_DRIVE',base,4700,prefix.lower()+'_remote')
        rbe=resistor(base,gnd,4700,prefix.lower()+'_remote')
        add(tx,'MMBT3904LT1G','energized_loop_npn',{'1':base,'2':gnd,'3':collector},
            {'1':'B','2':'E','3':'C'},['B237'],location=prefix.lower()+'_remote')
        sense=prefix+'_LOOP_SENSE';remote=prefix+'_LOOP_REMOTE'
        rup=resistor('VBAT_PROT',sense,10000)
        rterm=resistor(remote,collector,10000,prefix.lower()+'_remote')
        wire('W'+str(wirestart),sense,remote,prefix.lower())
        wire('W'+str(wirestart+1),'VBAT_PROT',vdd,prefix.lower())
        wire('W'+str(wirestart+2),'GND',gnd,prefix.lower())
        cap(vdd,gnd,1e-7,prefix.lower()+'_remote');cap(vdd,gnd,1e-7,prefix.lower()+'_remote')
        remote_configs[prefix]=dict(sensor=sensor,gate=gate,supervisor=sup,transistor=tx,r_pull=rup,r_term=rterm,r_base=rb,r_be=rbe,
                                    signal_wire='W'+str(wirestart),supply_wire='W'+str(wirestart+1),return_wire='W'+str(wirestart+2))
    # Original sensor bypass capacitors must move with the sensors.
    for ref,prefix in [('C24','PACK'),('C25','CORE')]:
        p[ref]['pins']={'1':prefix+'_SENSOR_VDD','2':prefix+'_SENSOR_GND'};p[ref]['location']=prefix.lower()+'_remote'
    for ref in ['U20','U21','U22','U23','U24','U25','U30','U31']:
        cap('VBAT_PROT','GND',1e-7)
    d['components']+=new
    d['continuity_design']=dict(switch=dict(r_pull='R37',r_eol='R38',r_on=ron,signal_wire='W1',return_wire='W2',contact='SW1'),
        rc=dict(pullup=pullup,series=series,capacitor=rc_cap,capacitance_sensitivity_fraction=[.5,1,1.2],threshold_fraction_sensitivity=[.2,.5,.8]),
        dividers=dividers,thermal=remote_configs,qualification=dict(supervisor='U30',ct_resistor=ct,delay_ms=[180,300,420],source_id='B225',source_page=7))
    d['unresolved_blocks']=[x for x in d['unresolved_blocks'] if x['id']!='RUN_ANALOG_AND_WIRING']+[
        dict(id='CONTINUITY_VALIDATION',state='CANDIDATE_STATIC_MODEL_ONLY',
             ports=['SW_LOOP_OK_N','PACK_TEMP_OK_N','CORE_TEMP_OK_N','CONTINUITY_READY_N'],
             note='Reduced DC fault and abstract timed tests only. Semiconductor stuck-normal, alternate returns, PCB/supply faults, EMI and all worst delays remain unqualified.')]
    d['known_limitations']=[
        'Supervised switch/EOL and normally-energized thermal loops replace the previous static pull-up contracts.',
        'Exact cable/switch/connector/passive MPNs, board outlines and sensor locations remain unknown; no dimension expansion authorized.',
        'Comparator offset/hysteresis specifications are condition-specific. VOL is specified at 5V; actual 3.0-4.2V interface remains unqualified.',
        'A stuck-on loop transistor or a sensor output stuck healthy can still mimic normal resistance; dynamic proof test not implemented.',
        'Reduced model assumes remote transmitter becomes nonconducting when its supply/return is lost and no alternate/backpower return exists.',
        'RC/requalification analysis uses explicit sensitivity inputs, not validated real switch/brownout/timing data.',
        'Charge/source logic, VBUS protection, I2C isolation, actual load branches, antenna/space/thermal validation remain open.',
        'BUILD_RUN_AUTH release link remains DNP. No safety or manufacturing release.' ]
    d['design_change_rationale']='Permanent remote EOL codes distinguish switch ON/OFF from cable opens/shorts. Thermal transmitters require powered/healthy outputs. A 180-420ms supervisor requalification prevents filtered restored-ON edges from rearming.'
    d['gate_level_validation_scope']='Reduced resistor fault model and conditional timed gate behavior only; no SPICE or physical qualification.'
    path=ROOT/'electronics/power_network_B23b.json';path.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(instances=len(d['components']),nets=len({n for c in d['components'] for n in c['pins'].values() if n}))))

if __name__=='__main__':main()
