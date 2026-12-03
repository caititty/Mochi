#!/usr/bin/env python3
"""Real candidate package connections for a default-inhibited local-ack latch."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    path=ROOT/'config/charge_session_B2.json';cfg=json.loads(path.read_text())
    parts=[];groups=[];ri=0
    def add(ref,part,role,pins,names=None,ids=None,**extra):
        parts.append(dict(ref=ref,part=part,role=role,pins=pins,
                          pin_names=names or {k:k for k in pins},source_ids=ids or [],
                          selection_status='CANDIDATE_NOT_RELEASED',**extra))
    def resistor(a,b,value,tol=None):
        nonlocal ri
        ri+=1
        add(f'RCS{ri}',None,'resistor',{'1':a,'2':b},value_ohm=value,
            tolerance_fraction=cfg['resistor_tolerance_fraction'] if tol is None else tol)
    def cap(ref):add('CCS'+ref[3:],None,'capacitor',{'1':'VBAT_PROT','2':'GND'},value_F=1e-7,voltage_rating_V=10)
    def group(name,start):groups.append(dict(name=name,refs=[p['ref'] for p in parts[start:]]))
    dual_names={'1':'1A','2':'1B','3':'2Y','4':'GND','5':'2A','6':'2B','7':'1Y','8':'VCC'}
    def dual(ref,family,role,a,b,y,c,d,z,source):
        add(ref,'SN74LVC2G'+family+'DCUR',role,
            {'1':a,'2':b,'3':z,'4':'GND','5':c,'6':d,'7':y,'8':'VBAT_PROT'},dual_names,[source]);cap(ref)
    # Two comparators share a positive-low-voltage observation. Their OUTA
    # channels are held above reference at valid VBAT and inhibit on UVLO.
    start=len(parts)
    for ref,input_net,sense in [('UCS1','VBUS_RAW','CS_RAW_LOW_SENSE'),('UCS2','CHG_IN','CS_CHG_LOW_SENSE')]:
        add(ref,'TLV6700DDCR','precision_window',
            {'1':'CS_LOW_VOLTAGES','2':'GND','3':'VBAT_PROT','4':sense,'5':'VBAT_PROT','6':'CS_LOW_VOLTAGES'},
            {'1':'OUTA','2':'GND','3':'INA+','4':'INB-','5':'VDD','6':'OUTB'},['BM01'])
        resistor(input_net,sense,cfg['low_voltage_top_ohm'])
        resistor(sense,'GND',cfg['low_voltage_bottom_ohm']);cap(ref)
    resistor('VBAT_PROT','CS_LOW_VOLTAGES',cfg['pullup_ohm'])
    group('low_voltage',start)
    start=len(parts)
    dual('UCS3','32','logic_or','CS_REQ_INPUT','CS_REQ_PATH','CS_REQ_A','CS_REQ_A','CS_REQ_CE','CS_REQ_ANY','B230')
    add('UCS4','SN74LVC2G14DBVR','logic_inverter_dual',
        {'1':'CS_REQ_ANY','2':'GND','3':'CS_HEALTH_OK','4':'CS_HEALTH_BAD','5':'VBAT_PROT','6':'CS_REQ_OFF'},
        {'1':'1A','2':'GND','3':'2A','4':'2Y','5':'VCC','6':'1Y'},['B231']);cap('UCS4')
    for name in cfg['external_request_inputs']+['CS_HEALTH_OK']:
        resistor(name,'GND',cfg['input_pulldown_ohm'])
    group('requests',start)
    start=len(parts)
    dual('UCS5','08','logic_and','CS_LOW_VOLTAGES','CS_REQ_OFF','CS_QUIET_PRE',
         'CS_QUIET_PRE','SW_LOOP_OK_N','CS_QUIET_STATIC','B229')
    names={'1':'RESET','2':'GND','3':'MR','4':'CT','5':'SENSE','6':'VDD'}
    for ref,mr,ct,out in [('UCS6','CS_QUIET_STATIC','CS_QUIET_CT1','CS_QUIET_STAGE1'),
                          ('UCS7','CS_QUIET_STAGE1','CS_QUIET_CT2','CS_QUIET_QUALIFIED')]:
        add(ref,'TPS3808G30DBVR','quiet_qualifier',
            {'1':out,'2':'GND','3':mr,'4':ct,'5':'VBAT_PROT','6':'VBAT_PROT'},names,['B225'])
        resistor('VBAT_PROT',ct,cfg['qualification_CT_resistor_ohm'],.01)
        resistor('VBAT_PROT',out,cfg['pullup_ohm']);cap(ref)
    group('quiet_qualification',start)
    start=len(parts)
    add('UCS8','TPS3808G30DBVR','aon_supervisor',
        {'1':'CS_AON_READY','2':'GND','3':'VBAT_PROT','4':None,'5':'VBAT_PROT','6':'VBAT_PROT'},names,['B225'])
    resistor('VBAT_PROT','CS_AON_READY',cfg['aon_output_pullup_ohm']);cap('UCS8')
    dual('UCS9','00','logic_nand','CS_REQ_ANY','CS_HEALTH_BAD','CS_TRIP_N','GND','GND',None,'B235')
    dual('UCS10','08','logic_and','CS_QUIET_QUALIFIED','RUN_OFF_SEEN','CS_RESET_D',
         'CS_AON_READY','CS_TRIP_N','CS_CLEAR_N','B229')
    add('UCS11','SN74LVC1G74DCUR','session_dff',
        {'1':'LOCAL_ON_RESOLVED','2':'CS_RESET_D','3':None,'4':'GND','5':'CS_SESSION_ARMED','6':'CS_CLEAR_N','7':'VBAT_PROT','8':'VBAT_PROT'},
        {'1':'CLK','2':'D','3':'Q_N','4':'GND','5':'Q','6':'CLR_N','7':'PRE_N','8':'VCC'},['B226']);cap('UCS11')
    for name in ['LOCAL_ON_RESOLVED','RUN_OFF_SEEN','SW_LOOP_OK_N']:
        resistor(name,'GND',cfg['input_pulldown_ohm'])
    group('session_latch',start)
    start=len(parts)
    dual('UCS12','08','logic_and','CS_AON_READY','CS_HEALTH_OK','CS_HEALTH_READY',
         'CS_HEALTH_READY','CS_SESSION_ARMED','CS_CHARGE_ALLOWED','B229')
    resistor('CS_CHARGE_ALLOWED','GND',cfg['authorization_output_pulldown_ohm'])
    group('authorization',start)
    ports=['VBAT_PROT','GND','VBUS_RAW','CHG_IN','LOCAL_ON_RESOLVED','RUN_OFF_SEEN','SW_LOOP_OK_N',
           'CS_REQ_INPUT','CS_REQ_PATH','CS_REQ_CE','CS_HEALTH_OK','CS_SESSION_ARMED','CS_CHARGE_ALLOWED','CS_QUIET_QUALIFIED']
    start=len(parts)
    add('JCS1',None,'logical_boundary',dict(zip(map(str,range(1,len(ports)+1)),ports)),
        note='Logical integration boundary only; no physical connector or extra carrier selected.')
    group('boundary',start)
    result=dict(revision='CS1',status=cfg['status'],config_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                recovery_policy=cfg['recovery_policy'],legacy_B24_contract_changed=True,
                physical_usb_unplug_proven=False,components=parts,groups=groups,
                permission_nets_driven=[],health_input_implemented=False,source_class_latch_implemented=False,
                stage_sequencer_implemented=False,main_power_integrated=False,limits=cfg['limits'])
    (ROOT/'electronics/charge_session_B2.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(instances=len(parts),ICs=12,status=cfg['status'],physical_unplug_proven=False)))


if __name__=='__main__':main()
