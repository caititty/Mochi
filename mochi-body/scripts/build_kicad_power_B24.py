#!/usr/bin/env python3
"""Native supervised-loop draft, separate from the B2.3a baseline."""
from pathlib import Path
import json
import uuid
import build_kicad_power_B23 as old

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'electronics/kicad_B24';PROJECT='mochi_power_B24'
base=old.base;base.PROJECT=PROJECT;base.uid=lambda key:str(uuid.uuid5(uuid.NAMESPACE_URL,'mochi-body/B24/'+key))
previous_type=old.typ;previous_shape=base.shape
previous_value=base.value
base.value=lambda c:'CABLE R UNSPECIFIED' if c['role']=='harness_conductor' else previous_value(c)
def typ(c,pin):
    role=c['role'];name=c.get('pin_names',{}).get(pin,'')
    if role=='charge_ce_open_drain':return 'open_collector' if pin=='4' else ('power_in' if pin in ['3','5'] else 'no_connect' if pin=='1' else 'input')
    if role=='window_comparator_quad':return 'power_in' if name in ['VCC','VEE'] else ('open_collector' if name.startswith('OUT_') else 'input')
    if role in ['continuity_requalification','remote_sensor_supervisor']:
        return {'1':'open_collector','2':'power_in','3':'input','4':'input','5':'input','6':'power_in'}[pin]
    return previous_type(c,pin)
def shape(c):
    if c['role'] in ['harness_conductor','switch_contract']:
        return 2.54,1.27,[('1',-5.08,0,0,-1),('2',5.08,0,180,1)]
    return previous_shape(c)
base.typ=typ;base.shape=shape
def symbol(c):
    s=base.library_symbol(c,True).replace('Mochi_B22:','Mochi_B24:')
    return s.replace('(pin_names (offset 0.508))','(pin_names (offset 0.508) hide)') if c['role'] in ['harness_conductor','switch_contract'] else s
def instance(c,x,y,path,tag):
    s=base.instance(c,x,y,path,tag).replace('Mochi_B22:','Mochi_B24:')
    return s.replace('(dnp no)','(dnp yes)') if c.get('population')=='DNP' else s
def header(ident,title):return base.header(ident,title).replace('B2.2 DRAFT','B2.4 DRAFT').replace('2026-11-28','2026-11-29')
def main():
    OUT.mkdir(exist_ok=True);d=json.loads((ROOT/'electronics/power_network_B24.json').read_text());p={c['ref']:c for c in d['components']};continuity=d['continuity_design']
    assigned=set();groups=[]
    def group(filename,title,ics,ps):
        refs=[r for r in ics+ps if r in p];assert not (set(refs)&assigned);assigned.update(refs)
        groups.append((filename,title,[r for r in ics if r in p],[r for r in ps if r in p]))
    group('01_charger','Charger - implementation OPEN',['U1'],['R1','R2','R3','L1','C1','C2','C3','C4','C5','C6','C7','R20','R21','R22','R33','R34'])
    group('02_input','USB input - qualification OPEN',['U2','U3','U5','U6'],['R4','R5','R7','R8','R17','R18','R19','R23','R24','R29','R30','C8','C9','C10','C12','C27'])
    group('03_safety','Main cutoff and local edge arm',['U4','U7','U10'],['R6','R9','R10','R11','R12','R25','R28','R31','R32','C11','C13','R35'])
    group('04_ports','Power ports and CC candidate',['J1','J2','J3','D1'],[])
    rc=continuity['rc']
    group('05_switch_rx','Switch receiver and filter',['U13','J4'],['R37',rc['pullup'],rc['series'],rc['capacitor'],'C16','W1','W2'])
    group('06_switch_eol','REMOTE switch - permanent EOL',[],['SW1','R38',continuity['switch']['r_on']])
    group('07_health','OFF-seen and run health',['U11','U12','U14','U15'],['C14','C15','C17','C18','C23','C26','C28'])
    group('08_run','Run enable and raw USB veto',['U16','U17','U18','U19','Q1'],['R39','R40','R41','R42','R43','C19','C20','C21','C22'])
    for prefix in ['PACK','CORE']:
        refs=[r for r,c in p.items() if c.get('location')==prefix.lower()+'_remote']
        ics=[r for r in refs if r.startswith(('U','Q'))]
        wires=[r for r,c in p.items() if c.get('bundle')==prefix.lower()]
        group('09_pack' if prefix=='PACK' else '10_core','REMOTE '+prefix+' energized health',ics,[r for r in refs if r not in ics]+wires)
    group('13_ce','Charge CE candidate - controller OPEN',['U32'],['R68','C42'])
    remaining=[r for r in p if r not in assigned]
    window_ps=[r for r in remaining if not r.startswith(('U','Q'))]
    # Keep spare main-board passives in small pages instead of overlapping title blocks.
    group('11_windows','Ratiometric window comparators',['U20','U21'],window_ps[:17])
    group('12_qual','Fault recovery requalification',['U22','U23','U24','U25','U30','U31'],window_ps[17:])
    assert assigned==set(p)
    flags=[dict(ref='#FLG0'+str(i),part='ASSUMED CONNECTED SUPPLY',role='power_flag',source_ids=[],pins={'1':net},pin_names={'1':'SUPPLY'},virtual=True)
        for i,net in enumerate(['VBUS_RAW','VBAT_PROT','GND','PACK_SENSOR_VDD','PACK_SENSOR_GND','CORE_SENSOR_VDD','CORE_SENSOR_GND'],1)]
    rootid=base.uid('root');root=[header(rootid,'Mochi Body supervised-loop candidate'),'(lib_symbols)',base.text('B2.4: CHARGE SEQUENCE CONTRACT / R39 DNP / NOT FOR HARDWARE',210,20,1.5)]
    for index,(filename,title,ics,ps) in enumerate(groups,2):
        sid=base.uid(filename+'/sheet');ident=base.uid(filename+'/file')
        fs=flags[:3] if filename=='04_ports' else (flags[3:5] if filename=='09_pack' else flags[5:] if filename=='10_core' else [])
        child=[header(ident,title),'(lib_symbols',*[symbol(p[r]) for r in ics+ps],*[symbol(c) for c in fs],')',base.text('DRAFT: conditional models only; symbol/cable contracts are not purchased board or wire specifications',210,15,1.0)]
        for i,r in enumerate(ics):child.append(instance(p[r],80+(i%2)*125,55+(i//2)*77,'/'+rootid+'/'+sid,filename))
        for i,r in enumerate(ps):
            if filename=='01_charger':x,y=245+(i%2)*105,40+(i//2)*28
            elif not ics:x,y=90+(i%3)*110,70+(i//3)*45
            else:x,y=330,25+i*12.7
            child.append(instance(p[r],x,y,'/'+rootid+'/'+sid,filename))
        for i,c in enumerate(fs):child.append(instance(c,60+i*85,245,'/'+rootid+'/'+sid,filename))
        child += [base.text('OPEN: dynamic proof tests, actual low-voltage levels/timing, alternate returns, charging and power/thermal review.',210,273,1.0),')']
        (OUT/(filename+'.kicad_sch')).write_text('\n'.join(child)+'\n')
        x=35+190*((index-2)%2);y=42+30*((index-2)//2)
        root.append(f'(sheet (at {x} {y}) (size 160 17) (stroke (width .1524) (type default)) (fill (color 0 0 0 0)) (uuid {base.q(sid)}) (property "Sheetname" {base.q(title)} (at {x} {y-1.27} 0) {base.effects(1.0)}) (property "Sheetfile" {base.q(filename+".kicad_sch")} (at {x} {y+18.27} 0) {base.effects(1.0)}) (instances (project {base.q(PROJECT)} (path {base.q("/"+rootid)} (page {base.q(index)})))))')
    root+=['(sheet_instances (path "/" (page "1")))',')'];(OUT/(PROJECT+'.kicad_sch')).write_text('\n'.join(root)+'\n')
    settings={'erc':{'erc_exclusions':[],'rule_severities':{k:'warning' for k in ['single_global_label','four_way_junction','simulation_model_issue','footprint_filter']}}}
    (OUT/(PROJECT+'.kicad_pro')).write_text(json.dumps(settings,indent=2)+'\n')
    lib=[]
    for c in [*p.values(),*flags]:
        s=base.library_symbol(c,False)
        if c['role'] in ['harness_conductor','switch_contract']:s=s.replace('(pin_names (offset 0.508))','(pin_names (offset 0.508) hide)')
        lib.append(s)
    (OUT/'Mochi_B24.kicad_sym').write_text('\n'.join(['(kicad_symbol_lib (version 20241209) (generator "mochi_body")',*lib,')'])+'\n')
    (OUT/'sym-lib-table').write_text('(sym_lib_table (version 7) (lib (name "Mochi_B24") (type "KiCad") (uri "${KIPRJMOD}/Mochi_B24.kicad_sym") (options "") (descr "Supervised-loop candidate symbols")))\n')
    print(json.dumps(dict(sheets=len(groups)+1,instances=len(p),virtual_supply_assumptions=len(flags))))
if __name__=='__main__':main()
