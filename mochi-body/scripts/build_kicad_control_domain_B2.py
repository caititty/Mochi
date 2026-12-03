#!/usr/bin/env python3
"""Native CB1 branch; leaves every historical project and current pointer intact."""
import json
from pathlib import Path
import uuid
import build_kicad_power_integration_B2 as ip

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'electronics/kicad_control_domain_B2';PROJECT='mochi_control_domain_B2'
base=ip.base;base.PROJECT=PROJECT
base.uid=lambda key:str(uuid.uuid5(uuid.NAMESPACE_URL,'mochi-body/CB1/'+key))


def typ(c,pin):
    if c['role']=='supply_mux':
        return {'1':'power_in','2':'power_out','3':'power_in','4':'input','5':'input',
                '6':'power_in','7':'passive','8':'open_collector'}[pin]
    return ip.typ(c,pin)


base.typ=typ
def symbol(c,embedded=True):return base.library_symbol(c,embedded).replace('Mochi_B22:','Mochi_CB1:')
def instance(c,x,y,path,tag):
    s=base.instance(c,x,y,path,tag).replace('Mochi_B22:','Mochi_CB1:')
    return s.replace('(dnp no)','(dnp yes)') if c.get('population')=='DNP' else s
def header(ident,title):return base.header(ident,title).replace('B2.2 DRAFT','CB1 MIGRATION BENCH').replace('2026-11-28','2026-11-30')


def main():
    OUT.mkdir(exist_ok=True);d=json.loads((ROOT/'electronics/control_domain_B2.json').read_text())
    parts={c['ref']:c for c in d['components']};groups=[]
    for g in d['groups']:
        ics=[r for r in g['refs'] if r.startswith(('U','Q'))];ps=[r for r in g['refs'] if r not in ics]
        chunks=max(1,(len(ics)+5)//6,(len(ps)+9)//10)
        for i in range(chunks):groups.append(dict(name=g['name']+(f' [{i+1}]' if chunks>1 else ''),ics=ics[i*6:i*6+6],ps=ps[i*10:i*10+10]))
    flags=[dict(ref='#PWRCB'+str(i),part='NORMAL WIRING SUPPLY ASSUMPTION',role='power_flag',source_ids=[],
                pins={'1':net},pin_names={'1':'SUPPLY'},virtual=True)
           for i,net in enumerate(['VBUS_RAW','VBAT_PROT','GND','PACK_SENSOR_VDD','PACK_SENSOR_GND','CORE_SENSOR_VDD','CORE_SENSOR_GND'],1)]
    groups.append(dict(name='Normal-wiring boundary assumptions',ics=[],ps=[]))
    rid=base.uid('root');rows=[header(rid,'Mochi CB1 control-domain wiring bench'),'(lib_symbols)',
        base.text('CB1 / WIRING BENCH ONLY / R39 RIP1 RRC4 DNP / CURRENT MAIN IS IP1',210,18,1.25),
        base.text('Battery power/sense retained; CE pullup now USB; no recovery charge or migrated timing approval.',210,29,1.0)]
    for index,g in enumerate(groups,2):
        name=g['name'];filename=f'{index-1:02}_sheet.kicad_sch';sid=base.uid(filename+'/sheet');fid=base.uid(filename+'/file')
        refs=g['ics']+g['ps'];fs=flags if index==len(groups)+1 else []
        child=[header(fid,name),'(lib_symbols',*[symbol(parts[r]) for r in refs],*[symbol(c) for c in fs],')',
               base.text('CB1 CANDIDATE: control supply migrated only. All three authorization/isolation links stay DNP. Not for hardware.',210,15,.9)]
        for i,r in enumerate(g['ics']):child.append(instance(parts[r],75+(i%2)*125,60+(i//2)*65,'/'+rid+'/'+sid,filename))
        for i,r in enumerate(g['ps']):
            x,y=(85+(i%3)*110,55+(i//3)*45) if not g['ics'] else (295+(i%2)*75,40+(i//2)*40)
            child.append(instance(parts[r],x,y,'/'+rid+'/'+sid,filename))
        for i,c in enumerate(fs):child.append(instance(c,75+(i%3)*120,75+(i//3)*70,'/'+rid+'/'+sid,filename))
        child += [base.text('OPEN: nonrail CMOS current, supply startup/thermal/backfeed, pack recovery, failed-normal sensors, async timing and PCB fit.',210,260,.85),')']
        (OUT/filename).write_text('\n'.join(child)+'\n')
        x,y=20+130*((index-2)%3),43+16*((index-2)//3)
        rows.append(f'(sheet (at {x} {y}) (size 118 10) (stroke (width .1524) (type default)) (fill (color 0 0 0 0)) (uuid {base.q(sid)}) (property "Sheetname" {base.q(name)} (at {x} {y-.8} 0) {base.effects(.75)}) (property "Sheetfile" {base.q(filename)} (at {x} {y+10.8} 0) {base.effects(.7)}) (instances (project {base.q(PROJECT)} (path {base.q("/"+rid)} (page {base.q(index)})))))')
    rows += ['(sheet_instances (path "/" (page "1")))',')']
    (OUT/(PROJECT+'.kicad_sch')).write_text('\n'.join(rows)+'\n')
    rules={k:'warning' for k in ['single_global_label','four_way_junction','simulation_model_issue','footprint_filter']}
    (OUT/(PROJECT+'.kicad_pro')).write_text(json.dumps({'erc':{'erc_exclusions':[],'rule_severities':rules}},indent=2)+'\n')
    (OUT/'Mochi_CB1.kicad_sym').write_text('\n'.join(['(kicad_symbol_lib (version 20241209) (generator "mochi_body")',*[symbol(c,False) for c in [*parts.values(),*flags]],')'])+'\n')
    (OUT/'sym-lib-table').write_text('(sym_lib_table (version 7) (lib (name "Mochi_CB1") (type "KiCad") (uri "${KIPRJMOD}/Mochi_CB1.kicad_sym") (options "") (descr "CB1 control wiring candidate")))\n')
    reports=ROOT/'reports/control_domain_B2';reports.mkdir(exist_ok=True)
    (reports/'sheet_index.json').write_text(json.dumps([dict(file=f'{i+1:02}_sheet.kicad_sch',title=g['name']) for i,g in enumerate(groups)],indent=2)+'\n')
    print(json.dumps(dict(sheets=len(groups)+1,instances=len(parts),ICs=sum(c['ref'].startswith('U') for c in parts.values()),DNP=['R39','RIP1','RRC4'])))


if __name__=='__main__':main()
