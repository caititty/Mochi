#!/usr/bin/env python3
"""Generate B2.3 without overwriting the superseded B2.2 project."""
from pathlib import Path
import json
import uuid
import build_kicad_power_B22 as base

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'electronics/kicad_B23'
PROJECT='mochi_power_B23'
base.PROJECT=PROJECT
base.uid=lambda key:str(uuid.uuid5(uuid.NAMESPACE_URL,'mochi-body/B23/'+key))
original_type=base.typ
original_value=base.value
base.value=lambda c:'DNP release link - MPN TBD' if c['ref']=='R39' else original_value(c)

def typ(c,pin):
    role=c['role'];name=c.get('pin_names',{}).get(pin,'')
    if name in ['VCC','VDD','GND']:return 'power_in'
    if role.startswith('logic_'):return 'output' if name in ['1Y','2Y','Y'] else ('no_connect' if name=='NC' else 'input')
    if role in ['cc_esd_shunt','usb_presence_npn','local_switch_contract']:return 'passive'
    if c['ref'] in ['U8','U9']:return 'open_collector' if pin in ['4','6'] else 'passive'
    return original_type(c,pin)

base.typ=typ
def symbol(c):return base.library_symbol(c,True).replace('Mochi_B22:','Mochi_B23:')
def instance(c,x,y,path,tag):
    s=base.instance(c,x,y,path,tag).replace('Mochi_B22:','Mochi_B23:')
    return s.replace('(dnp no)','(dnp yes)') if c.get('population')=='DNP' else s
def header(uid,title):
    return base.header(uid,title).replace('B2.2 DRAFT','B2.3 DRAFT')

def main():
    OUT.mkdir(exist_ok=True)
    d=json.loads((ROOT/'electronics/power_network_B23.json').read_text());parts={c['ref']:c for c in d['components']}
    groups=[
        ('01_charger','Charger - charge logic OPEN',['U1'],['R1','R2','R3','L1','C1','C2','C3','C4','C5','C6','C7','R20','R21','R22','R33','R34']),
        ('02_input','USB input - qualification OPEN',['U2','U3','U5','U6'],['R4','R5','R7','R8','R17','R18','R19','R23','R24','R29','R30','C8','C9','C10','C12','C27']),
        ('03_safety','Run cutoff and corrected sensor pins',['U4','U7','U8','U9','U10'],['R6','R9','R10','R11','R12','R13','R14','R15','R16','R25','R26','R27','R28','R31','R32','C11','C13','R35']),
        ('04_ports','Ports and CC shunt candidate',['J1','J2','J3','D1'],[]),
        ('05_switch','SPDT NAND switch debounce',['U13','J4'],['R37','R38','C16']),
        ('06_health','Run health and OFF-seen latch',['U11','U12','U14','U15'],['C14','C15','C17','C18','C23','C24','C25','C26','C28']),
        ('07_run','Local arm, raw USB veto, release link',['U16','U17','U18','U19','Q1'],['R39','R40','R41','R42','R43','C19','C20','C21','C22'])]
    refs=[r for _,_,ics,ps in groups for r in ics+ps]
    assert len(refs)==len(set(refs))==len(parts) and set(refs)==set(parts)
    flags=[dict(ref='#FLG0'+str(i),part='ASSUMED EXTERNAL SUPPLY',source_ids=[],pins={'1':net},role='power_flag',virtual=True)
           for i,net in enumerate(['VBUS_RAW','VBAT_PROT','GND'],1)]
    rootid=base.uid('root');root=[header(rootid,'Mochi Body B2.3 candidate power'),'(lib_symbols)',
        base.text('RUN INTERLOCK CANDIDATE / BUILD_RUN_AUTH LINK DNP / NOT FOR HARDWARE',210,20,1.5),
        base.text('Charge qualification, continuity diagnostics, isolation and transient validation remain OPEN.',210,30)]
    for index,(filename,title,ics,ps) in enumerate(groups,2):
        sheetid=base.uid(filename+'/sheet');ident=base.uid(filename+'/file');flaghere=flags if filename=='04_ports' else []
        child=[header(ident,title),'(lib_symbols',*[symbol(parts[r]) for r in ics+ps],*[symbol(c) for c in flaghere],')',
            base.text('DRAFT: manufacturer pin audit separate from ERC; no footprints or hardware release',210,15)]
        for i,r in enumerate(ics):child.append(instance(parts[r],80+(i%2)*125,55+(i//2)*77,'/'+rootid+'/'+sheetid,filename))
        for i,r in enumerate(ps):
            if filename=='01_charger':x,y=245+(i%2)*105,40+(i//2)*28
            else:x,y=330,25+i*12.7
            child.append(instance(parts[r],x,y,'/'+rootid+'/'+sheetid,filename))
        for i,c in enumerate(flaghere):child.append(instance(c,65+i*110,245,'/'+rootid+'/'+sheetid,filename))
        child += [base.text('OPEN: charge logic, wiring diagnostics, VBUS TVS, I2C isolation, shield and actual host branches.',210,273,1.0),')']
        (OUT/(filename+'.kicad_sch')).write_text('\n'.join(child)+'\n')
        x=35+190*((index-2)%2);y=55+48*((index-2)//2)
        root.append(f'(sheet (at {x} {y}) (size 160 25) (stroke (width .1524) (type default)) (fill (color 0 0 0 0)) (uuid {base.q(sheetid)}) (property "Sheetname" {base.q(title)} (at {x} {y-1.27} 0) {base.effects(1.1)}) (property "Sheetfile" {base.q(filename+".kicad_sch")} (at {x} {y+26.27} 0) {base.effects(1.1)}) (instances (project {base.q(PROJECT)} (path {base.q("/"+rootid)} (page {base.q(index)})))))')
    root+=['(sheet_instances (path "/" (page "1")))',')']
    (OUT/(PROJECT+'.kicad_sch')).write_text('\n'.join(root)+'\n')
    setting={'erc':{'erc_exclusions':[],'rule_severities':{k:'warning' for k in ['single_global_label','four_way_junction','simulation_model_issue','footprint_filter']}}}
    (OUT/(PROJECT+'.kicad_pro')).write_text(json.dumps(setting,indent=2)+'\n')
    lib=['(kicad_symbol_lib (version 20241209) (generator "mochi_body")',*[base.library_symbol(c,False) for c in [*parts.values(),*flags]],')']
    (OUT/'Mochi_B23.kicad_sym').write_text('\n'.join(lib)+'\n')
    (OUT/'sym-lib-table').write_text('(sym_lib_table (version 7) (lib (name "Mochi_B23") (type "KiCad") (uri "${KIPRJMOD}/Mochi_B23.kicad_sym") (options "") (descr "B2.3 candidate project symbols")))\n')
    print('Generated B2.3 root + 7 child schematics; native checks required.')

if __name__=='__main__':main()
