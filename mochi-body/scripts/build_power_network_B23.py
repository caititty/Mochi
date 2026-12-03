#!/usr/bin/env python3
"""B2.3 candidate delta. Keep the superseded B2.2 evidence intact."""
from pathlib import Path
import copy
import json

ROOT=Path(__file__).resolve().parents[1]

def main():
    d=copy.deepcopy(json.loads((ROOT/'electronics/power_network_B22.json').read_text()))
    d.update(revision='B2.3',release_status='CANDIDATE_RUN_INTERLOCK_NOT_FOR_HARDWARE',
             erc_executed=False,native_schematic='electronics/kicad_B23/mochi_power_B23.kicad_sch',
             native_erc_report='reports/b23/kicad_erc.json')
    d.pop('native_erc_result',None)
    d.pop('erc_executed',None) # execution status belongs in the hashed native report
    d['erc_execution_evidence']='reports/b23/kicad_verification.json'
    parts={c['ref']:c for c in d['components']}
    parts['U1']['note']='D+/D- not connected to external USB; DPDM behavior unverified. OTG held low. Charger/host I2C isolation is REQUIRED but NOT implemented; no host bus connected in this subproject.'
    # Correct against manufacturer tables, NOT against the old generated symbol.
    parts['U7']['pins'].update({'3':'VBAT_PROT','5':'UV_RUN_SENSE'})
    parts['U7']['pin_names'].update({'3':'MR_N','5':'SENSE'})
    parts['U7']['note']='B2.2 MR/SENSE mapping was wrong. DBV MR=3, SENSE=5; CT left open (nominal 20ms), startup sequencing remains conditional.'
    parts['U10']['pins'].update({'3':None,'5':'RUN_ARMED'})
    parts['U10']['pin_names'].update({'3':'Q_N','5':'Q'})
    parts['U10']['note']='DCU non-inverting Q=5; inverted Q_N=3. B2.2 used the inverted output incorrectly. Local edge arm is conditional on reset timing.'
    parts['R3'].update(value_ohm=604,origin='BQ25895 ILIM <500mA unsupported (Table6-1); candidate 604ohm gives >500mA across K/resistor screening corners.')
    for ref in ['U8','U9']:
        c=parts[ref];old=c['pins']['3'];c['pins'].update({'2':old,'3':'GND'})
        c['pin_names'].update({'2':'SETB','3':'GND'})
        c['note']+=' B2.2 SETB/GND mapping corrected: SETB=2, GND=3.'
    # Shunt protection does not have separate raw/protected DC nets.
    aliases={'CC1_RAW':'CC1_PORT','CC1_PROTECTED':'CC1_PORT',
             'CC2_RAW':'CC2_PORT','CC2_PROTECTED':'CC2_PORT'}
    for c in d['components']:
        c['pins']={p:aliases.get(n,n) for p,n in c['pins'].items()}
    new=[]
    def add(ref,part,role,pins,names,sources,**kw):
        c=dict(ref=ref,part=part,role=role,pins=pins,pin_names=names,
               source_ids=sources,selection_status='CANDIDATE_NOT_RELEASED',**kw)
        new.append(c);return c
    dual_names=dict(zip(map(str,range(1,9)),['1A','1B','2Y','GND','2A','2B','1Y','VCC']))
    def dual(ref,kind,a,b,y,c,e,z):
        return add(ref,f'SN74LVC2G{kind}DCUR','logic_'+('and' if kind=='08' else 'nand'),
                   dict(zip(map(str,range(1,9)),[a,b,z,'GND',c,e,y,'VBAT_PROT'])),
                   dual_names.copy(),['B229' if kind=='08' else 'B235'])
    dual('U11','08','UV_RUN_OK_N','PACK_TEMP_OK_N','RUN_HEALTH_A',
         'CORE_TEMP_OK_N','MAIN_FLT_N','RUN_HEALTH_B')
    dual('U12','08','RUN_HEALTH_A','RUN_HEALTH_B','RUN_HEALTH',
         'RUN_HEALTH','USB_ABSENT_HW','RUN_READY')
    # SPDT break-before-make local switch, textbook cross-coupled NAND debounce.
    dual('U13','00','SW_ON_N','LOCAL_OFF_DEBOUNCED','LOCAL_ON_DEBOUNCED',
         'SW_OFF_N','LOCAL_ON_DEBOUNCED','LOCAL_OFF_DEBOUNCED')
    dual('U14','00','RUN_READY','LOCAL_OFF_DEBOUNCED','OFF_SET_N',
         'GND','GND',None) # unused second gate: inputs defined, output NC
    dual('U15','00','OFF_SET_N','RUN_OFF_SEEN_N','RUN_OFF_SEEN',
         'RUN_READY','RUN_OFF_SEEN','RUN_OFF_SEEN_N')
    dual('U16','08','RUN_READY','RUN_OFF_SEEN','RUN_CLEAR_N_HW',
         'RUN_ARMED','RUN_READY','RUN_PRE_ALLOW')
    dual('U17','08','RUN_PRE_ALLOW','LOCAL_ON_DEBOUNCED','RUN_CANDIDATE',
         'RUN_CANDIDATE','BUILD_RUN_AUTH','RUN_ALLOW_HW')
    def buffer(ref,a,y):
        add(ref,'SN74LVC1G17DBVR','logic_buffer',
            {'1':None,'2':a,'3':'GND','4':y,'5':'VBAT_PROT'},
            {'1':'NC','2':'A','3':'GND','4':'Y','5':'VCC'},['B227'])
    buffer('U18','USB_ABSENT_RAW','USB_ABSENT_HW')
    buffer('U19','RUN_ALLOW_HW','BOOST_ALLOW_HW')
    add('Q1','MMBT3904LT1G','usb_presence_npn',
        {'1':'USB_DETECT_BASE','2':'GND','3':'USB_ABSENT_RAW'},
        {'1':'B','2':'E','3':'C'},['B237'],
        note='VBUS resistor-fed base; independent of CC controller supply. Threshold, rise/fall, saturation and overvoltage transients not qualified.')
    add('D1','TPD2E2U06DCKR','cc_esd_shunt',
        {'1':'CC1_PORT','2':'CC2_PORT','3':'GND'},
        {'1':'IO1','2':'IO2','3':'GND'},['B238'],
        note='Candidate shunt only. Clamp/PCB/port tests and CC-to-VBUS sustained-fault coordination NOT approved.')
    add('J4',None,'local_switch_contract',
        {'ON':'SW_ON_N','OFF':'SW_OFF_N','COMMON':'GND'},
        {'ON':'ON contact','OFF':'OFF contact','COMMON':'common'},[],
        note='Logical SPDT break-before-make switch terminals; no real SKU, footprint or pin order released. Common-wire open can retain last state.')
    def resistor(ref,a,b,value,**kw):
        return add(ref,None,'resistor',{'1':a,'2':b},{'1':'1','2':'2'},[],
                   value_ohm=value,tolerance_fraction=.01,origin='PROJECT_CANDIDATE',**kw)
    resistor('R37','VBAT_PROT','SW_ON_N',10000)
    resistor('R38','VBAT_PROT','SW_OFF_N',10000)
    release=resistor('R39','VBAT_PROT','BUILD_RUN_AUTH',0,population='DNP',
             note='Physical release link absent in declared build; host/remote commands cannot populate it. Zero is ideal connectivity only; real link resistance/rating unselected.')
    release.update(tolerance_fraction=None,max_resistance_ohm=None)
    resistor('R40','BUILD_RUN_AUTH','GND',100000)
    resistor('R41','VBUS_RAW','USB_DETECT_BASE',100000)
    resistor('R42','USB_DETECT_BASE','GND',1000000)
    resistor('R43','VBAT_PROT','USB_ABSENT_RAW',47000)
    # Remove the old default CLK pulldown: it would load the active NAND output.
    # Keep R35/R31/R32 as default reset/main/boost bias under logic power loss.
    d['components']=[c for c in d['components'] if c['ref']!='R36']
    for index in range(11,20):
        add(f'C{index+3}',None,'capacitor',{'1':'VBAT_PROT','2':'GND'},
            {'1':'1','2':'2'},[],value_F=1e-7,voltage_rating_V=10,
            note=f'Candidate local bypass for U{index}; actual effective capacitance/placement/MPN TBD.')
    for index,net in [(23,'VBAT_PROT'),(24,'VBAT_PROT'),(25,'VBAT_PROT'),(26,'VBAT_PROT'),
                      (27,'VBUS_PROTECTED'),(28,'SYS_BQ')]:
        add(f'C{index}',None,'capacitor',{'1':net,'2':'GND'},{'1':'1','2':'2'},[],
            value_F=1e-7 if index<27 else 1e-6,voltage_rating_V=10 if index<27 else 25,
            note='Added local bypass candidate; exact part, effective C, ESR and placement not released.')
    d['components']+=new
    d['unresolved_blocks']=[
        dict(id='CHARGE_LOGIC',state='NOT_IMPLEMENTED',ports=['INPUT_ALLOW_HW','CHARGE_ALLOW_HW','CHG_CE_N'],
             note='CC/source qualification, charge-session latch and CE driver not implemented; input and charge enables remain pulled low.'),
        dict(id='RUN_ANALOG_AND_WIRING',state='NOT_QUALIFIED',ports=['USB_ABSENT_RAW','SW_ON_N','SW_OFF_N','UV_RUN_OK_N','PACK_TEMP_OK_N','CORE_TEMP_OK_N'],
             note='Switch common-wire open, stuck-high health, startup/contact/brownout timing, sensor continuity and analog thresholds remain blockers.'),
        dict(id='CC_COORDINATION',state='SHUNT_CANDIDATE_ONLY',ports=['CC1_PORT','CC2_PORT'],
             note='No port-level ESD, sustained short or PCB inductance validation.'),
        dict(id='VBUS_TVS',state='PART_AND_COORDINATION_NOT_SELECTED',ports=['VBUS_RAW','GND']),
        dict(id='I2C_ISOLATION',state='EVALUATED_NOT_SELECTED',ports=['CHG_SCL_ISOLATED','CHG_SDA_ISOLATED'],
             note='TCA9406 evaluated; VCCA<=VCCB and internal pullups must be reconciled. Normal V1 host-off charging provides no live host I2C/BLE.'),
        dict(id='SHIELD_TERMINATION',state='EMI_ESD_CONNECTION_NOT_SELECTED',ports=['CHASSIS_TBD']),
        dict(id='HOST_BRANCHES',state='NOT_IMPLEMENTED',ports=['MAIN_5V'],note='No selected host connector/power branches in this schematic.')]
    d['known_limitations']=[
        'B2.2 U7 MR/SENSE and U8/U9 SETB/GND pin errors corrected; old ERC did not verify manufacturer pin identity.',
        'Run logic is a gate-level candidate, not a complete hardware safety chain; BUILD_RUN_AUTH link is DNP.',
        'SPDT debounce assumes break-before-make contacts; common-wire open and contact overlap are not diagnosed.',
        'USB NPN is only a presence detector; no CC grant or valid-voltage approval is inferred.',
        'No analog/SPICE/timing/ESD/hardware test; source power flags and host policy are conditional.',
        'Charge logic, signal isolation, VBUS TVS, shield, host branches and actual footprint/passive choices remain open.',
        'V1 charge-off-host policy makes BLE unavailable during charging; requirements not fully closed.' ]
    d['design_change_rationale']='Correct source pin errors; add SPDT NAND debounce, reset-dominant OFF-seen latch, local edge arm, raw USB veto and separate boost buffer. DNP physical release link preserves default off. CC shunt is candidate only.'
    d['gate_level_validation_scope']='Boolean stable states only after valid power-on reset, resolved contacts and externally qualified analog health. No delay or single-fault safety proof.'
    out=ROOT/'electronics/power_network_B23.json';out.write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'components':len(d['components']),'nets':len({n for c in d['components'] for n in c['pins'].values() if n}), 'release':d['release_status']}))

if __name__=='__main__':main()
