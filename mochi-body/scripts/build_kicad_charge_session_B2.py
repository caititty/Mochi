#!/usr/bin/env python3
"""Editable CS1 circuit, preserving CM1 and B2.4 as separate baselines."""
import json
from pathlib import Path
import uuid
import build_kicad_charge_monitor_B2 as cm

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'electronics/kicad_charge_session_B2'
PROJECT='mochi_charge_session_B2'
base=cm.base
base.PROJECT=PROJECT
base.uid=lambda key:str(uuid.uuid5(uuid.NAMESPACE_URL,'mochi-body/CS1/'+key))


def typ(c,pin):
    role=c['role'];name=c['pin_names'].get(pin,'')
    if role.startswith('logic_'):
        return 'power_in' if name in ['VCC','GND'] else 'output' if name.endswith('Y') else 'input'
    if role=='session_dff':return 'output' if pin in ['3','5'] else 'power_in' if pin in ['4','8'] else 'input'
    if role in ['quiet_qualifier','aon_supervisor']:
        return 'power_in' if name in ['GND','VDD'] else 'open_collector' if name=='RESET' else 'passive' if name=='CT' else 'input'
    return cm.typ(c,pin)


base.typ=typ


def symbol(c,embedded=True):return cm.symbol(c,embedded).replace('Mochi_CM1:','Mochi_CS1:')
def header(ident,title):return cm.header(ident,title).replace('CM1 CANDIDATE','CS1 CANDIDATE')


def main():
    OUT.mkdir(exist_ok=True)
    d=json.loads((ROOT/'electronics/charge_session_B2.json').read_text());parts={c['ref']:c for c in d['components']}
    flags=[dict(ref='#PWR01',part='ASSUMED BATTERY SUPPLY',role='power_flag',pins={'1':'VBAT_PROT'},pin_names={'1':'SUPPLY'},source_ids=[],virtual=True),
           dict(ref='#PWR02',part='ASSUMED COMMON RETURN',role='power_flag',pins={'1':'GND'},pin_names={'1':'RETURN'},source_ids=[],virtual=True)]
    rid=base.uid('root');root=[header(rid,'Mochi CS1 local-ack session latch'),'(lib_symbols)',
          base.text('CS1 / LOCAL ACKNOWLEDGMENT REQUIRED / MAIN CHARGING ENABLES NOT CONNECTED',210,20,1.4),
          base.text('Low voltage is NOT proof of physical USB unplug. Fault recovery requires local OFF-to-ON after qualification.',210,30,1.05)]
    for index,g in enumerate(d['groups'],2):
        name=g['name'];filename=f'{index-1:02}_{name}.kicad_sch';sid=base.uid(name+'/sheet');fid=base.uid(name+'/file')
        rows=[parts[r] for r in g['refs']];fs=flags if name=='boundary' else []
        child=[header(fid,'CS1 - '+name),'(lib_symbols',*[symbol(c) for c in rows+fs],')',
               base.text('CANDIDATE / VBAT 3.0-4.2V / real package pins; unknown passive MPNs and timing qualification remain OPEN.',210,15,.95)]
        ics=[c for c in rows if c['ref'].startswith('U')];ps=[c for c in rows if c not in ics]
        for i,c in enumerate(ics):
            x,y=85+(i%2)*125,65+(i//2)*90
            child.append(base.instance(c,x,y,'/'+rid+'/'+sid,name).replace('Mochi_B22:','Mochi_CS1:'))
        for i,c in enumerate(ps):
            x,y=(180,110) if c['role']=='logical_boundary' else (300+(i%2)*80,40+(i//2)*38)
            child.append(base.instance(c,x,y,'/'+rid+'/'+sid,name).replace('Mochi_B22:','Mochi_CS1:'))
        for i,c in enumerate(fs):child.append(base.instance(c,90+170*i,220,'/'+rid+'/'+sid,name).replace('Mochi_B22:','Mochi_CS1:'))
        child += [base.text('CS_HEALTH_OK is an unfinished hardware interface with a default pulldown. No stage sequencer or power enable is implemented.',210,252,.9),')']
        (OUT/filename).write_text('\n'.join(child)+'\n')
        x,y=35+190*((index-2)%2),60+52*((index-2)//2)
        root.append(f'(sheet (at {x} {y}) (size 160 25) (stroke (width .1524) (type default)) (fill (color 0 0 0 0)) (uuid {base.q(sid)}) (property "Sheetname" {base.q(name)} (at {x} {y-1.27} 0) {base.effects(1.1)}) (property "Sheetfile" {base.q(filename)} (at {x} {y+26.27} 0) {base.effects(1.1)}) (instances (project {base.q(PROJECT)} (path {base.q("/"+rid)} (page {base.q(index)})))))')
    root += ['(sheet_instances (path "/" (page "1")))',')']
    (OUT/(PROJECT+'.kicad_sch')).write_text('\n'.join(root)+'\n')
    rules={k:'warning' for k in ['single_global_label','four_way_junction','simulation_model_issue','footprint_filter']}
    (OUT/(PROJECT+'.kicad_pro')).write_text(json.dumps({'erc':{'erc_exclusions':[],'rule_severities':rules}},indent=2)+'\n')
    (OUT/'Mochi_CS1.kicad_sym').write_text('\n'.join(['(kicad_symbol_lib (version 20241209) (generator "mochi_body")',*[symbol(c,False) for c in [*parts.values(),*flags]],')'])+'\n')
    (OUT/'sym-lib-table').write_text('(sym_lib_table (version 7) (lib (name "Mochi_CS1") (type "KiCad") (uri "${KIPRJMOD}/Mochi_CS1.kicad_sym") (options "") (descr "CS1 candidate package pin maps")))\n')
    print(json.dumps(dict(sheets=len(d['groups'])+1,instances=len(parts),policy='local acknowledgment; not physical unplug detection')))


if __name__=='__main__':main()
