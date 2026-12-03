#!/usr/bin/env python3
"""Separate native KiCad subcircuit; never changes the B2.4 power baseline."""
import json
from pathlib import Path
import uuid
import build_kicad_power_B22 as base

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'electronics/kicad_charge_monitor_B2'
PROJECT='mochi_charge_monitor_B2'
base.PROJECT=PROJECT
base.uid=lambda key:str(uuid.uuid5(uuid.NAMESPACE_URL,'mochi-body/CM1/'+key))


def typ(c,pin):
    name=c['pin_names'].get(pin,'')
    if c['role']=='precision_window':
        return 'power_in' if name in ['GND','VDD'] else 'open_collector' if name in ['OUTA','OUTB'] else 'input'
    if c['role']=='source_qualification_supervisor':
        return 'power_in' if name in ['GND','VDD'] else 'open_collector' if name=='RESET' else 'passive' if name=='CT' else 'input'
    return 'power_out' if c['role']=='power_flag' else 'passive'


base.typ=typ
original_value=base.value
base.value=lambda c: 'LOGICAL BOUNDARY / NO CONNECTOR MPN' if c['role']=='logical_boundary' else (f'{c["value_ohm"]:g} ohm {c["tolerance_fraction"]*100:g}%' if c['role']=='resistor' else original_value(c))


def symbol(c,embedded=True):
    return base.library_symbol(c,embedded).replace('Mochi_B22:','Mochi_CM1:')


def header(ident,title):
    return base.header(ident,title).replace('B2.2 DRAFT','CM1 CANDIDATE').replace('2026-11-28','2026-11-29')


def main():
    OUT.mkdir(exist_ok=True)
    data=json.loads((ROOT/'electronics/charge_monitor_B2.json').read_text())
    parts={c['ref']:c for c in data['components']}
    flags=[dict(ref='#PWR01',part='ASSUMED BATTERY SUPPLY',role='power_flag',pins={'1':'VBAT_PROT'},pin_names={'1':'SUPPLY'},source_ids=[],virtual=True),
           dict(ref='#PWR02',part='ASSUMED BOARD RETURN',role='power_flag',pins={'1':'GND'},pin_names={'1':'RETURN'},source_ids=[],virtual=True)]
    rid=base.uid('root')
    root=[header(rid,'Mochi independent charge observations'),'(lib_symbols)',
          base.text('CM1 / OBSERVATIONS ONLY / PERMISSION DRIVERS STILL DISCONNECTED',210,20,1.5),
          base.text('Battery domain 3.0-4.2V; no ESP32 dependency; no session latch or transient/safety approval.',210,30,1.1)]
    for index,group in enumerate(data['groups'],2):
        name=group['name'];filename=f'{index-1:02}_{name}.kicad_sch';sid=base.uid(name+'/sheet');fid=base.uid(name+'/file')
        rows=[parts[r] for r in group['refs']]
        fs=flags if name=='boundary' else []
        child=[header(fid,'Charge observation - '+name),'(lib_symbols',*[symbol(c) for c in rows+fs],')',
               base.text('CANDIDATE: thresholds are conditional. JCM1 is a logical boundary, not a selected connector.',210,15,1.0)]
        for i,c in enumerate(rows):
            if c['ref'].startswith('U'):x,y=95,80
            elif c['role']=='logical_boundary':x,y=180,110
            else:
                j=i-1;x,y=280+(j%2)*95,50+(j//2)*45
            child.append(base.instance(c,x,y,'/'+rid+'/'+sid,name).replace('Mochi_B22:','Mochi_CM1:'))
        for i,c in enumerate(fs):child.append(base.instance(c,90+i*170,220,'/'+rid+'/'+sid,name).replace('Mochi_B22:','Mochi_CM1:'))
        notes={'raw':'OUTA/OUTB share CM_SOURCE_STATIC_OK with the CC/supply monitor; high requires both chips released.',
               'cc':'R18=10k is on the B2.4 main schematic. Divider loading is included in conditional checks.',
               'protected':'Output is only an observation of VBUS_PROTECTED; no input-switch permission is driven.',
               'charger':'Output observes CHG_IN; no precision-switch or CE permission is driven.',
               'qualifier':'CT to VBAT through 100k: 180/300/420ms min/typ/max, not an exact 300ms timer.',
               'boundary':'Supply/input voltages are external assumptions. Outputs go to an unfinished controller, not directly to charger EN.'}
        child += [base.text(notes[name],210,245,1.0),base.text('OPEN: hardware session latch, source-class change detection, timing proof, exact passives/PCB and physical validation.',210,260,.9),')']
        (OUT/filename).write_text('\n'.join(child)+'\n')
        x=35+190*((index-2)%2);y=60+52*((index-2)//2)
        root.append(f'(sheet (at {x} {y}) (size 160 25) (stroke (width .1524) (type default)) (fill (color 0 0 0 0)) (uuid {base.q(sid)}) (property "Sheetname" {base.q(name)} (at {x} {y-1.27} 0) {base.effects(1.1)}) (property "Sheetfile" {base.q(filename)} (at {x} {y+26.27} 0) {base.effects(1.1)}) (instances (project {base.q(PROJECT)} (path {base.q("/"+rid)} (page {base.q(index)})))))')
    root += ['(sheet_instances (path "/" (page "1")))',')']
    (OUT/(PROJECT+'.kicad_sch')).write_text('\n'.join(root)+'\n')
    # KiCad defaults ignore these categories. Explicitly enable them, rather
    # than accepting a zero-warning report with hidden ignored checks.
    rules={k:'warning' for k in ['single_global_label','four_way_junction','simulation_model_issue','footprint_filter']}
    (OUT/(PROJECT+'.kicad_pro')).write_text(json.dumps({'erc':{'erc_exclusions':[],'rule_severities':rules}},indent=2)+'\n')
    (OUT/'Mochi_CM1.kicad_sym').write_text('\n'.join(['(kicad_symbol_lib (version 20241209) (generator "mochi_body")',*[symbol(c,False) for c in [*parts.values(),*flags]],')'])+'\n')
    (OUT/'sym-lib-table').write_text('(sym_lib_table (version 7) (lib (name "Mochi_CM1") (type "KiCad") (uri "${KIPRJMOD}/Mochi_CM1.kicad_sym") (options "") (descr "CM1 candidate pin maps")))\n')
    print(json.dumps(dict(sheets=len(data['groups'])+1,candidate_and_contract_instances=len(parts),supply_assumptions=2)))


if __name__=='__main__':main()
