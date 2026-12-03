#!/usr/bin/env python3
"""Actual candidate pin network for off-state charge observations, not permits."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]


def main():
    cfg=ROOT/'config/charge_monitor_B2.json'
    d=json.loads(cfg.read_text())
    components=[]
    def add(ref,part,role,pins,names=None,ids=None,**extra):
        c=dict(ref=ref,part=part,role=role,pins=pins,
               pin_names=names or {p:p for p in pins},source_ids=ids or [],
               selection_status='CANDIDATE_NOT_RELEASED',**extra)
        components.append(c)
        return ref
    rindex=0
    def resistor(a,b,value,tolerance=None):
        nonlocal rindex
        rindex+=1
        return add(f'RCM{rindex}',None,'resistor',{'1':a,'2':b},value_ohm=value,
                   tolerance_fraction=d['resistor_tolerance_fraction'] if tolerance is None else tolerance,
                   origin='PROJECT_CANDIDATE_VALUE_NOT_PURCHASED')
    def divider(net,sense,top,bottom):
        return [resistor(net,sense,top),resistor(sense,'GND',bottom)]
    pin_names={'1':'OUTA','2':'GND','3':'INA+','4':'INB-','5':'VDD','6':'OUTB'}
    groups=[]
    for m in d['monitors']:
        first=len(components)
        a,b='CM_'+m['id'].upper()+'_UV','CM_'+m['id'].upper()+'_OV'
        add(m['ref'],'TLV6700DDCR','precision_window',
            {'1':m['output'],'2':'GND','3':a,'4':b,'5':'VBAT_PROT','6':m['output']},pin_names,['BM01'])
        divider(m['input'],a,m['uv_top_ohm'],m['uv_bottom_ohm'])
        divider(m['input'],b,m['ov_top_ohm'],m['ov_bottom_ohm'])
        resistor('VBAT_PROT',m['output'],d['output_pullup_ohm'])
        add('CCM'+m['ref'][-1],None,'capacitor',{'1':'VBAT_PROT','2':'GND'},value_F=1e-7,voltage_rating_V=10)
        groups.append(dict(name=m['id'],refs=[c['ref'] for c in components[first:]]))
    first=len(components)
    cc=d['cc']
    add('UCM2','TLV6700DDCR','precision_window',{'1':'CM_SOURCE_STATIC_OK','2':'GND','3':'CM_CC_SUPPLY_UV',
        '4':'CM_CC_LOW_SENSE','5':'VBAT_PROT','6':'CM_SOURCE_STATIC_OK'},pin_names,['BM01'])
    divider(cc['supply'],'CM_CC_SUPPLY_UV',cc['supply_uv_top_ohm'],cc['supply_uv_bottom_ohm'])
    divider(cc['cc_out1_net'],'CM_CC_LOW_SENSE',cc['sense_top_ohm'],cc['sense_bottom_ohm'])
    add('CCM2',None,'capacitor',{'1':'VBAT_PROT','2':'GND'},value_F=1e-7,voltage_rating_V=10)
    groups.append(dict(name='cc',refs=[c['ref'] for c in components[first:]]))
    first=len(components)
    add('UCM5',d['qualification']['part'],'source_qualification_supervisor',
        {'1':'CM_SOURCE_QUALIFIED','2':'GND','3':'CM_SOURCE_STATIC_OK','4':'CM_SOURCE_CT','5':'VBAT_PROT','6':'VBAT_PROT'},
        {'1':'RESET','2':'GND','3':'MR','4':'CT','5':'SENSE','6':'VDD'},['B225'])
    resistor('VBAT_PROT','CM_SOURCE_CT',d['qualification']['CT_to_VBAT_ohm'],.01)
    resistor('VBAT_PROT','CM_SOURCE_QUALIFIED',d['output_pullup_ohm'])
    add('CCM5',None,'capacitor',{'1':'VBAT_PROT','2':'GND'},value_F=1e-7,voltage_rating_V=10)
    groups.append(dict(name='qualifier',refs=[c['ref'] for c in components[first:]]))
    ports=['VBAT_PROT','GND','VBUS_RAW','VBUS_PROTECTED','CHG_IN','VUSB_3V3','CC_OUT1_N',
           'CM_SOURCE_STATIC_OK','CM_SOURCE_QUALIFIED','CM_PROTECTED_READY','CM_CHARGER_READY']
    add('JCM1',None,'logical_boundary',dict(zip(map(str,range(1,len(ports)+1)),ports)),
        note='Schematic boundary only, not a selected connector or additional carrier PCB. No conductor or connector dimensions claimed.')
    groups.append(dict(name='boundary',refs=['JCM1']))
    result=dict(revision='CM1',status=d['status'],config_sha256=hashlib.sha256(cfg.read_bytes()).hexdigest(),
                components=components,groups=groups,
                external_inputs=ports[:7],observation_outputs=ports[7:],
                permission_outputs=[],source_circuit='electronics/power_network_B24.json',
                existing_R18_is_not_duplicated=True,limits=d['limits'])
    (ROOT/'electronics/charge_monitor_B2.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    # Static manufacturer pin fixtures are maintained separately in research/;
    # never regenerate the audit fixture from this builder's pin dictionary.
    print(json.dumps(dict(instances=len(components),ICs=5,permission_outputs=0,status=d['status'])))


if __name__=='__main__':main()
