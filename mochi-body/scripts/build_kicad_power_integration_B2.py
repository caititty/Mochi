#!/usr/bin/env python3
"""One editable IP1 project with all three prior circuits and actual control gates."""
import json
from pathlib import Path
import uuid
import build_kicad_power_B24 as old
import build_kicad_charge_session_B2 as cs

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'electronics/kicad_power_integration_B2';PROJECT='mochi_power_integration_B2'
base=old.base;base.PROJECT=PROJECT;base.uid=lambda key:str(uuid.uuid5(uuid.NAMESPACE_URL,'mochi-body/IP1/'+key))


def typ(c,pin):
    if c['role'] in ['integration_phase_latch']:
        return 'output' if pin in ['3','5'] else 'power_in' if pin in ['4','8'] else 'input'
    if c['role'] in ['integration_qualifier','integration_timeout']:
        return {'1':'open_collector','2':'power_in','3':'input','4':'passive','5':'input','6':'power_in'}[pin]
    if c['ref'].startswith(('UCS','UCM','UIP')):return cs.typ(c,pin)
    return old.typ(c,pin)


base.typ=typ;base.shape=old.shape
def value(c):
    if c.get('population')=='DNP':return 'DNP AUTHORIZATION LINK'
    if c.get('part'):return c['part']
    if c.get('value_ohm') is not None:
        tol=c.get('tolerance_fraction')
        return f'{c["value_ohm"]:g} ohm'+(f' {tol*100:g}%' if tol is not None else ' / tolerance TBD')
    if 'value_F' in c:return f'{c["value_F"]*1e6:g}uF {c["voltage_rating_V"]:g}V'
    return 'UNSELECTED / CONTRACT VALUE TBD'
base.value=value


def symbol(c,embedded=True):return base.library_symbol(c,embedded).replace('Mochi_B22:','Mochi_IP1:')
def instance(c,x,y,path,tag):
    s=base.instance(c,x,y,path,tag).replace('Mochi_B22:','Mochi_IP1:')
    return s.replace('(dnp no)','(dnp yes)') if c.get('population')=='DNP' else s
def header(ident,title):return base.header(ident,title).replace('B2.2 DRAFT','IP1 INTEGRATION CANDIDATE').replace('2026-11-28','2026-11-29')


def main():
    OUT.mkdir(exist_ok=True);d=json.loads((ROOT/'electronics/power_integration_B2.json').read_text());parts={c['ref']:c for c in d['components']}
    groups=[]
    for g in d['groups']:
        ics=[r for r in g['refs'] if r.startswith(('U','Q'))]
        ps=[r for r in g['refs'] if r not in ics]
        chunks=max(1,(len(ics)+5)//6,(len(ps)+9)//10)
        for i in range(chunks):groups.append(dict(name=g['name']+(f' [{i+1}]' if chunks>1 else ''),ics=ics[i*6:i*6+6],ps=ps[i*10:i*10+10]))
    flags=[dict(ref='#PWR'+str(i+1),part='NORMAL WIRING SUPPLY ASSUMPTION',role='power_flag',source_ids=[],pins={'1':net},pin_names={'1':'SUPPLY'},virtual=True)
           for i,net in enumerate(['VBUS_RAW','VBAT_PROT','GND','PACK_SENSOR_VDD','PACK_SENSOR_GND','CORE_SENSOR_VDD','CORE_SENSOR_GND'])]
    groups.append(dict(name='Normal-wiring supply assumptions',ics=[],ps=[]))
    rid=base.uid('root');root=[header(rid,'Mochi IP1 integrated power reference'),'(lib_symbols)',
          base.text('IP1 / INTEGRATED REFERENCE / RIP1 AND R39 DNP / NOT FOR HARDWARE',210,18,1.3),
          base.text('Latched requests, local recovery, stage health, timeout and real enable pin paths; dynamic/physical review OPEN.',210,29,1.0)]
    for index,g in enumerate(groups,2):
        name=g['name'];filename=f'{index-1:02}_sheet.kicad_sch';sid=base.uid(filename+'/sheet');fid=base.uid(filename+'/file')
        rows=[parts[r] for r in g['ics']+g['ps']];fs=flags if index==len(groups)+1 else []
        child=[header(fid,name),'(lib_symbols',*[symbol(c) for c in rows+fs],')',
               base.text('CANDIDATE: source-derived pins, logical cables/interfaces, unknown passive/PCB ratings. No safety/manufacture approval.',210,15,.85)]
        for i,r in enumerate(g['ics']):child.append(instance(parts[r],75+(i%2)*125,60+(i//2)*65,'/'+rid+'/'+sid,filename))
        for i,r in enumerate(g['ps']):
            if not g['ics']:x,y=85+(i%3)*110,55+(i//3)*45
            else:x,y=295+(i%2)*75,40+(i//2)*40
            child.append(instance(parts[r],x,y,'/'+rid+'/'+sid,filename))
        for i,c in enumerate(fs):child.append(instance(c,75+(i%3)*120,75+(i//3)*70,'/'+rid+'/'+sid,filename))
        child += [base.text('OPEN: common/stuck-normal faults, actual analog timing, exact pack/NTC, ESD/TVS, isolation, host branches, PCB area and thermal fit.',210,260,.85),')']
        (OUT/filename).write_text('\n'.join(child)+'\n')
        x,y=20+130*((index-2)%3),43+16*((index-2)//3)
        root.append(f'(sheet (at {x} {y}) (size 118 10) (stroke (width .1524) (type default)) (fill (color 0 0 0 0)) (uuid {base.q(sid)}) (property "Sheetname" {base.q(name)} (at {x} {y-.8} 0) {base.effects(.75)}) (property "Sheetfile" {base.q(filename)} (at {x} {y+10.8} 0) {base.effects(.7)}) (instances (project {base.q(PROJECT)} (path {base.q("/"+rid)} (page {base.q(index)})))))')
    root += ['(sheet_instances (path "/" (page "1")))',')'];(OUT/(PROJECT+'.kicad_sch')).write_text('\n'.join(root)+'\n')
    rules={k:'warning' for k in ['single_global_label','four_way_junction','simulation_model_issue','footprint_filter']}
    (OUT/(PROJECT+'.kicad_pro')).write_text(json.dumps({'erc':{'erc_exclusions':[],'rule_severities':rules}},indent=2)+'\n')
    (OUT/'Mochi_IP1.kicad_sym').write_text('\n'.join(['(kicad_symbol_lib (version 20241209) (generator "mochi_body")',*[symbol(c,False) for c in [*parts.values(),*flags]],')'])+'\n')
    (OUT/'sym-lib-table').write_text('(sym_lib_table (version 7) (lib (name "Mochi_IP1") (type "KiCad") (uri "${KIPRJMOD}/Mochi_IP1.kicad_sym") (options "") (descr "IP1 integrated reference symbols")))\n')
    (ROOT/'reports/power_integration_B2').mkdir(exist_ok=True)
    (ROOT/'reports/power_integration_B2/sheet_index.json').write_text(json.dumps([dict(file=f'{i+1:02}_sheet.kicad_sch',title=g['name']) for i,g in enumerate(groups)],indent=2)+'\n')
    print(json.dumps(dict(sheets=len(groups)+1,instances=len(parts),ICs=sum(c['ref'].startswith('U') for c in parts.values()))))


if __name__=='__main__':main()
