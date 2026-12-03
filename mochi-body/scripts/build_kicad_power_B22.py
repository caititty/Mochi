#!/usr/bin/env python3
"""Generate an editable hierarchical KiCad draft from the declared pin network.

Custom project symbols retain manufacturer pin numbers. Unknown footprints and
hardware permission/ESD/isolation blocks remain explicitly unfinished; no dummy
drivers or ERC exclusions are inserted to make checks appear clean.
"""
from pathlib import Path
import json
import uuid

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'electronics/kicad_B22'
PROJECT='mochi_power_B22'


def uid(key):return str(uuid.uuid5(uuid.NAMESPACE_URL,'mochi-body/B22/'+key))
def q(value):return json.dumps(str(value),ensure_ascii=False)
def effects(size=1.0,hide=False):return f'(effects (font (size {size} {size}))'+(' hide' if hide else '')+')'


def value(c):
    if c['part']:return c['part']
    if 'value_ohm' in c:return f"{c['value_ohm']:g} ohm 1%"
    if 'value_F' in c:return f"{c['value_F']*1e6:g}uF {c['voltage_rating_V']:g}V"
    return 'UNSELECTED / logical interface'


def typ(c,pin):
    ref=c['ref'];name=c.get('pin_names',{}).get(pin,'')
    if c['role'] in ['resistor','capacitor','charger_inductor','usb_connector','battery_interface']:return 'passive'
    if name in ['GND','PGND','VCC','VDD','EP']:return 'power_in'
    if ref=='U1':
        if pin in ['1','13','14']:return 'power_in'
        if pin in ['15','19','22','23']:return 'power_out'
        if pin in ['16','20','21','10','11']:return 'passive'
        if pin in ['2','3','6']:return 'bidirectional'
        if pin in ['4','7','24']:return 'open_collector'
        return 'input'
    if ref in ['U2','U4']:
        if pin=='5':return 'power_in'
        if pin=='6':return 'power_out'
        if pin in ['3','4']:return 'open_collector'
        if pin in ['7','9','10']:return 'passive'
        return 'input'
    if ref=='U3':
        return {'1':'power_in','2':'power_in','3':'input','4':'open_collector','5':'passive','6':'power_out'}[pin]
    if ref=='U5':return {'1':'power_in','2':'power_in','3':'power_out','4':'no_connect','5':'no_connect'}[pin]
    if ref=='U6':
        if pin in ['1','2']:return 'bidirectional'
        if pin in ['6','7','8','9']:return 'open_collector'
        return 'input'
    if ref=='U7':return {'1':'open_collector','2':'power_in','3':'input','4':'passive','5':'input','6':'power_in'}[pin]
    if ref in ['U8','U9']:return {'1':'passive','2':'power_in','3':'passive','4':'open_collector','5':'power_in','6':'open_collector'}[pin]
    if ref=='U10':return 'output' if pin in ['3','5'] else 'input'
    if c['role']=='boost_module_interface':return {'VIN':'power_in','GND':'power_in','VOUT':'power_out','EN':'input'}[pin]
    if c['role']=='power_flag':return 'power_out'
    return 'passive'


def shape(c):
    pins=list(c['pins']);is_small=c['role'] in ['resistor','capacitor','charger_inductor','power_flag']
    left=pins[:(len(pins)+1)//2];right=pins[len(left):]
    halfw=2.54 if is_small else 12.7
    halfh=1.27 if is_small else max(5.08,(max(len(left),len(right))-1)*1.27+2.54)
    loc=[]
    for side,group in [(-1,left),(1,right)]:
        for index,pin in enumerate(group):
            y=((len(group)-1)/2-index)*2.54
            loc.append((pin,side*(halfw+2.54),y,0 if side==-1 else 180,side))
    return halfw,halfh,loc


def library_symbol(c,embedded):
    name=c['ref']+'_device';libid=('Mochi_B22:' if embedded else '')+name
    w,h,pins=shape(c)
    included='no' if c.get('virtual') else 'yes'
    body=[f'(symbol {q(libid)} (pin_names (offset 0.508)) (in_bom {included}) (on_board {included})',
          f'(property "Reference" {q(c["ref"].rstrip("0123456789"))} (at 0 {h+4} 0) {effects()})',
          f'(property "Value" {q(value(c))} (at 0 {-h-4} 0) {effects()})',
          f'(symbol {q(name+"_0_1")} (rectangle (start {-w} {h}) (end {w} {-h}) (stroke (width 0.254) (type default)) (fill (type background))))',
          f'(symbol {q(name+"_1_1")}']
    for pin,x,y,angle,_ in pins:
        pname=c.get('pin_names',{}).get(pin,pin)
        body.append(f'(pin {typ(c,pin)} line (at {x} {y} {angle}) (length 2.54) (name {q(pname)} {effects(.9)}) (number {q(pin)} {effects(.9)}))')
    body+=['))']
    return '\n'.join(body)


def text(message,x,y,size=1.2):
    return f'(text {q(message)} (at {x} {y} 0) {effects(size)} (uuid {q(uid(message+str(x)+str(y)))}))'


def instance(c,x,y,path,tag):
    x=round(x/1.27)*1.27;y=round(y/1.27)*1.27
    w,h,pins=shape(c);name='Mochi_B22:'+c['ref']+'_device'
    included='no' if c.get('virtual') else 'yes'
    out=[f'(symbol (lib_id {q(name)}) (at {x} {y} 0) (unit 1) (in_bom {included}) (on_board {included}) (dnp no) (uuid {q(uid(tag+c["ref"]))})',
         f'(property "Reference" {q(c["ref"])} (at {x} {y-h-3.5} 0) {effects(1.1)})',
         f'(property "Value" {q(value(c))} (at {x} {y+h+3.5} 0) {effects(.9)})',
         f'(property "Footprint" "" (at {x} {y} 0) {effects(1,True)})',
         f'(property "Source_IDs" {q(",".join(c["source_ids"]))} (at {x} {y} 0) {effects(1,True)})',
         f'(instances (project {q(PROJECT)} (path {q(path)} (reference {q(c["ref"])}) (unit 1)))))']
    for pin,px,py,_,side in pins:
        xx,yy=x+px,y-py;net=c['pins'][pin]
        if net is None:
            out.append(f'(no_connect (at {xx} {yy}) (uuid {q(uid(tag+c["ref"]+pin+"NC"))}))')
            continue
        endx=xx+side*2.54
        out.append(f'(wire (pts (xy {xx} {yy}) (xy {endx} {yy})) (stroke (width 0) (type default)) (uuid {q(uid(tag+c["ref"]+pin+"wire"))}))')
        angle=180 if side==-1 else 0
        justify='right' if side==-1 else 'left'
        label_effects=f'(effects (font (size .85 .85)) (justify {justify}))'
        out.append(f'(global_label {q(net)} (shape bidirectional) (at {endx} {yy} {angle}) {label_effects} (uuid {q(uid(tag+c["ref"]+pin+"label"))}))')
    return '\n'.join(out)


def header(ident,title):
    return f'(kicad_sch (version 20250114) (generator "mochi_body") (uuid {q(ident)}) (paper "A3")\n(title_block (title {q(title)}) (date "2026-11-28") (rev "B2.2 DRAFT") (comment 1 "Incomplete circuit: no manufacture/safety release"))'


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    d=json.loads((ROOT/'electronics/power_network_B22.json').read_text());parts={c['ref']:c for c in d['components']}
    groups=[('01_charger','Charger and NTC', ['U1'], ['R1','R2','R3','L1','C1','C2','C3','C4','C5','C6','C7','R20','R21','R22','R33','R34']),
            ('02_input','USB CC, OVP and input limit',['U2','U3','U5','U6'],['R4','R5','R7','R8','R17','R18','R19','R23','R24','R29','R30','C8','C9','C10','C12']),
            ('03_safety','Main disconnect and safety candidates',['U4','U7','U8','U9','U10'],['R6','R9','R10','R11','R12','R13','R14','R15','R16','R25','R26','R27','R28','R31','R32','C11','C13','R35','R36']),
            ('04_interfaces','External interfaces and remaining blocks',['J1','J2','J3'],[])]
    assigned=[ref for _,_,ics,passives in groups for ref in ics+passives]
    assert len(assigned)==len(set(assigned))==len(parts) and set(assigned)==set(parts)
    flags=[dict(ref='#FLG0'+str(i),part='ASSUMED EXTERNAL SUPPLY',source_ids=[],pins={'1':net},role='power_flag',virtual=True)
           for i,net in enumerate(['VBUS_RAW','VBAT_PROT','GND'],1)]
    rootuuid=uid('root');root=[header(rootuuid,'Mochi Body B2.2 power draft'),'(lib_symbols)',
                              text('EDITABLE DRAFT - HARDWARE PERMISSION / ESD / ISOLATION INCOMPLETE',210,20,1.8),
                              text('All global nets join across sheets. Empty footprints and missing blocks are intentional open work.',210,32)]
    for index,(filename,title,ics,passives) in enumerate(groups,2):
        sheetuid=uid(filename+'/sheet');ident=uid(filename+'/file');refs=ics+passives
        flags_here=flags if filename=='04_interfaces' else []
        child=[header(ident,title),'(lib_symbols',*[library_symbol(parts[r],True) for r in refs],*[library_symbol(c,True) for c in flags_here],')',
               text('INCOMPLETE / NOT FOR WIRING - project symbols preserve pin numbers, not PCB footprints',210,15)]
        for i,ref in enumerate(ics):
            if filename=='01_charger':x,y=85,100
            elif filename=='04_interfaces':x,y=[(80,90),(220,70),(220,170)][i]
            else:x,y=70+(i%2)*125,55+(i//2)*77
            child.append(instance(parts[ref],x,y,'/'+rootuuid+'/'+sheetuid,filename))
        for i,ref in enumerate(passives):
            if filename=='01_charger':x,y=245+(i%2)*105,40+(i//2)*28
            else:x,y=330,25+i*12.7
            child.append(instance(parts[ref],x,y,'/'+rootuuid+'/'+sheetuid,filename))
        for i,c in enumerate(flags_here):child.append(instance(c,70+110*i,230,'/'+rootuuid+'/'+sheetuid,filename))
        child.append(text('OPEN: HW_LOGIC, CC_ESD, VBUS_TVS, I2C_ISOLATION, SHIELD_TERMINATION. No dummy drivers or ERC exclusions.',210,273,1.0))
        child.append(')');(OUT/(filename+'.kicad_sch')).write_text('\n'.join(child)+'\n')
        yy=55+(index-2)*45
        root.append(f'(sheet (at 65 {yy}) (size 220 27) (stroke (width 0.1524) (type default)) (fill (color 0 0 0 0)) (uuid {q(sheetuid)}) (property "Sheetname" {q(title)} (at 65 {yy-1.27} 0) {effects(1.27)}) (property "Sheetfile" {q(filename+".kicad_sch")} (at 65 {yy+28.27} 0) {effects(1.27)}) (instances (project {q(PROJECT)} (path {q("/"+rootuuid)} (page {q(index)})))))')
    root.extend([text('Review gate: pack documentation, actual protection/permission circuits and target electrical tests remain OPEN.',210,257,1.15),
                 '(sheet_instances (path "/" (page "1")))',')'])
    (OUT/(PROJECT+'.kicad_sch')).write_text('\n'.join(root)+'\n')
    # Raise the four checks ignored by KiCad 10 defaults; never suppress a
    # violation in order to make an unfinished design look complete.
    project_settings={'erc':{'erc_exclusions':[], 'rule_severities':{
        key:'warning' for key in ['single_global_label','four_way_junction',
                                  'simulation_model_issue','footprint_filter']}}}
    (OUT/(PROJECT+'.kicad_pro')).write_text(json.dumps(project_settings,indent=2)+'\n')
    syms=['(kicad_symbol_lib (version 20241209) (generator "mochi_body")',*[library_symbol(c,False) for c in [*parts.values(),*flags]],')']
    (OUT/'Mochi_B22.kicad_sym').write_text('\n'.join(syms)+'\n')
    (OUT/'sym-lib-table').write_text('(sym_lib_table (version 7) (lib (name "Mochi_B22") (type "KiCad") (uri "${KIPRJMOD}/Mochi_B22.kicad_sym") (options "") (descr "Project pin-number symbols; unfinished design")))\n')
    print('Generated 5 KiCad schematic files and project symbol library; awaiting native parser/ERC.')


if __name__=='__main__':main()
