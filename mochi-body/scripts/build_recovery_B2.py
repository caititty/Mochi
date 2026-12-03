#!/usr/bin/env python3
"""Standalone USB-priority control supply; never edits the IP1 power network."""
import hashlib
import json
from pathlib import Path
import uuid
import build_kicad_power_B22 as base

ROOT=Path(__file__).resolve().parents[1]
PROJECT='mochi_recovery_supply_B2'
OUT=ROOT/'electronics/kicad_recovery_B2'
base.PROJECT=PROJECT
base.uid=lambda key:str(uuid.uuid5(uuid.NAMESPACE_URL,'mochi-body/RC1/'+key))


def typ(c,pin):
    if c['role']=='supply_mux':
        return {'1':'power_in','2':'power_out','3':'power_in','4':'input',
                '5':'input','6':'power_in','7':'passive','8':'open_collector'}[pin]
    return 'power_out' if c['role']=='power_flag' else 'passive'


base.typ=typ
original_value=base.value
base.value=lambda c: 'DNP / ISOLATION LINK' if c.get('population')=='DNP' else original_value(c)


def main():
    cfgpath=ROOT/'config/recovery_B2.json';cfg=json.loads(cfgpath.read_text());v=cfg['candidate_values']
    parts=[]
    def add(ref,role,pins,part=None,**kw):
        c=dict(ref=ref,role=role,pins=pins,part=part,source_ids=['BR01'] if role=='supply_mux' else [],
               pin_names={p:p for p in pins},selection_status='STANDALONE_CANDIDATE_NOT_RELEASED',**kw)
        parts.append(c);return c
    u=add('URC1','supply_mux',{'1':'GND','2':'AUX_MUX_OUT','3':'VUSB_3V3',
         '4':'AUX_PR1','5':'VUSB_3V3','6':'VBAT_PROT','7':'AUX_MUX_OUT','8':'AUX_USB_STATUS'},cfg['mux_part'])
    u['pin_names']=cfg['confirmed']['pins']
    for ref,a,b,r in [('RRC1','VUSB_3V3','AUX_PR1',v['PR1_upper_ohm']),
                      ('RRC2','AUX_PR1','GND',v['PR1_lower_ohm']),
                      ('RRC3','AUX_MUX_OUT','AUX_USB_STATUS',10000),
                      ('RRC4','AUX_MUX_OUT','AON_CTRL_CANDIDATE',0)]:
        add(ref,'resistor',{'1':a,'2':b},value_ohm=r,tolerance_fraction=.01,
            **({'population':v['output_link_population']} if ref=='RRC4' else {}))
    for ref,net,cap in [('CRC1','VUSB_3V3',v['input_capacitance_F']),
                        ('CRC2','VBAT_PROT',v['input_capacitance_F']),
                        ('CRC3','AUX_MUX_OUT',v['output_capacitance_F'])]:
        add(ref,'capacitor',{'1':net,'2':'GND'},value_F=cap,voltage_rating_V=10,
            exact_MPN=None,effective_capacitance_unverified=True)
    j=add('JRC1','logical_boundary',{'USB':'VUSB_3V3','BAT':'VBAT_PROT','GND':'GND',
          'AON':'AON_CTRL_CANDIDATE','STATUS':'AUX_USB_STATUS'})
    j['virtual']=True
    network=dict(revision='RC1',components=parts,main_power_integrated=False,
        config_sha256=hashlib.sha256(cfgpath.read_bytes()).hexdigest(),
        physical_hardware_built=False,output_link_population='DNP',
        charge_permission_hardware_implemented=False,safety_approval=False,
        limitations=['Supply-only candidate. Does not bypass UV_RUN or implement cell recovery.',
          'JRC1 is a logical boundary, not a selected connector. VUSB_3V3 is an external assumption.',
          'Only the mux power path has specified reverse blocking; signal and NTC paths remain open.',
          'VOUT pin 7 is passive in ERC because it is the same internal output as pin 2; both are connected.'])
    (ROOT/'electronics/recovery_B2.json').write_text(json.dumps(network,ensure_ascii=False,indent=2)+'\n')
    OUT.mkdir(exist_ok=True);rid=base.uid('root')
    flags=[dict(ref='#PWRRC'+str(i),part='EXTERNAL SUPPLY ASSUMPTION',role='power_flag',source_ids=[],
           virtual=True,pins={'1':n},pin_names={'1':'SUPPLY'}) for i,n in enumerate(['GND','VUSB_3V3','VBAT_PROT'],1)]
    symbol=lambda c,embedded=True:base.library_symbol(c,embedded).replace('Mochi_B22:','Mochi_RC1:')
    rows=[base.header(rid,'RC1 standalone control supply - not integrated').replace('B2.2 DRAFT','RC1 CANDIDATE').replace('2026-11-28',cfg['date']),
          '(lib_symbols',*[symbol(c) for c in parts+flags],')',
          base.text('RC1 SUPPLY ONLY / RRC4 DNP / NO CHARGE AUTHORIZATION / NOT FOR HARDWARE',210,20,1.2)]
    positions={'URC1':(100,100),'RRC1':(260,55),'RRC2':(350,55),'RRC3':(260,95),
               'RRC4':(350,95),'CRC1':(260,135),'CRC2':(350,135),'CRC3':(260,175),'JRC1':(100,185)}
    for c in parts+flags:
        xy=positions[c['ref']] if c['ref'] in positions else (80+100*flags.index(c),240)
        item=base.instance(c,*xy,'/'+rid,'RC1').replace('Mochi_B22:','Mochi_RC1:')
        if c.get('population')=='DNP':item=item.replace('(dnp no)','(dnp yes)')
        rows.append(item)
    rows += [base.text('VIN1=USB 3.3V priority; VIN2=protected battery port. MODE tied to VIN1, PR1=180k/100k.',210,260,.95),
             base.text('External source flags are assumptions. No IP1 control pin has been moved. All signal backfeed/pack recovery remain OPEN.',210,273,.9),
             '(sheet_instances (path "/" (page "1")))',')']
    (OUT/(PROJECT+'.kicad_sch')).write_text('\n'.join(rows)+'\n')
    rules={k:'warning' for k in ['single_global_label','four_way_junction','simulation_model_issue','footprint_filter']}
    (OUT/(PROJECT+'.kicad_pro')).write_text(json.dumps({'erc':{'erc_exclusions':[],'rule_severities':rules}},indent=2)+'\n')
    (OUT/'Mochi_RC1.kicad_sym').write_text('\n'.join(['(kicad_symbol_lib (version 20241209) (generator "mochi_body")',*[symbol(c,False) for c in parts+flags],')'])+'\n')
    (OUT/'sym-lib-table').write_text('(sym_lib_table (version 7) (lib (name "Mochi_RC1") (type "KiCad") (uri "${KIPRJMOD}/Mochi_RC1.kicad_sym") (options "") (descr "RC1 supply candidate")))\n')
    print(json.dumps(dict(revision='RC1',instances=len(parts),ICs=1,output_link='DNP',main_power_integrated=False)))


if __name__=='__main__':main()
