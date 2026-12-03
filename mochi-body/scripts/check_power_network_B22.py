#!/usr/bin/env python3
"""Candidate pin-network and arithmetic checks; deliberately not KiCad ERC/SPICE."""
from pathlib import Path
from collections import defaultdict
import copy
import hashlib
import itertools
import json
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]


def bypasses_main_cut(paths):
    adjacency=defaultdict(list)
    for edge in paths:
        if edge.get('via')!='U4':adjacency[edge['from']].append(edge['to'])
    for source in ['VBUS_RAW','VBAT_PROT','DEBUG_VBUS']:
        todo=[source];seen=set()
        while todo:
            net=todo.pop()
            if net=='MAIN_5V':return True
            if net not in seen:seen.add(net);todo.extend(adjacency[net])
    return False


def main():
    path=ROOT/'electronics/power_network_B22.json';d=json.loads(path.read_text())
    parts={p['ref']:p for p in d['components']};checks=[]
    def check(name,ok):checks.append({'check':name,'result':'PASS' if ok else 'FAIL'})
    check('unique references',len(parts)==len(d['components']))
    for p in parts.values():check(p['ref']+' pin names nonempty',bool(p['pins']) and all(str(k) for k in p['pins']))
    # Pin requirements independently selected from B209/B211/B212/B224 documents.
    for ref,pin,net in [('U1','8','GND'),('U1','11','NTC_TS'),('U1','9','CHG_CE_N'),
                        ('U4','5','SYS_BQ'),('U4','6','MAIN_BAT_LEVEL'),('U4','1','RUN_ALLOW_HW'),
                        ('U3','1','VBUS_PROTECTED'),('U3','6','CHG_IN'),('U6','3','GND'),
                        ('U6','11','GND'),('U6','7','CC_OUT1_N')]:
        check(ref+'.'+pin+' intended net',parts[ref]['pins'].get(pin)==net)
    check('CC GPIO ADDR left open',parts['U6']['pins']['5'] is None)
    check('external DPDM isolated',parts['U1']['pins']['2'] is None and parts['U1']['pins']['3'] is None)
    check('main cut dominates declared power paths',not bypasses_main_cut(d['power_paths']))
    mutated=copy.deepcopy(d['power_paths'])
    mutated.append({'from':'DEBUG_VBUS','to':'MAIN_5V','via':'UNISOLATED_DEVBOARD_USB'})
    check('negative fixture detects devboard USB bypass',bypasses_main_cut(mutated))
    check('unknown/default CC not accepted',d['source_policy']['accepted_cc_A']==[1.5,3.0])
    for ref in ['R29','R30','R31']:
        check(ref+' default-enable pulldown',parts[ref]['pins']['2']=='GND' and parts[ref]['value_ohm']==100000)
    check('boost default pulldown stronger than onboard bias',parts['R32']['value_ohm']==1000)
    check('unresolved blocks not erased',len(d['unresolved_blocks'])>=5)
    check('no manufacturing or actual-hardware claim',not d['review_approved'] and not d['manufacturing_release'] and not d['hardware_implemented'])
    # Comparators/leakage and divider resistance corners are analytical hypotheses.
    ov=[]
    for v,t,b,leak in itertools.product([1.183,1.223],[.99,1.01],[.99,1.01],[-.1e-6,.1e-6]):
        rt=parts['R7']['value_ohm']*t;rb=parts['R8']['value_ohm']*b
        ov.append(v*(1+rt/rb)+leak*rt)
    # TPS2553 Table9-2 already includes a 1% 37.4k resistor.
    input_current=[.6302,.6960,.7708]
    coarse_table={3320:[.850,1.007,1.150],6650:[.425,.500,.575]}
    coarse=coarse_table[parts['R4']['value_ohm']]
    worst_input_power=max(ov)*min(input_current[2],coarse[2]/.99)
    calc={'OVLO_nominal_V':1.2*(1+357000/100000),'OVLO_divider_corner_V':[min(ov),max(ov)],
          'input_switch_table_limit_A':input_current,
          'coarse_input_nominal_R_table_A':coarse,
          'steady_ideal_charge_upper_A_at_2p75V':worst_input_power/2.75,
          'main_limit_nominal_R_table_A':[1.8,2.028,2.2],
          'main_inverse_R_1percent_approx_A':[1.8/1.01,2.2/.99],
          'UV_RUN_nominal_V':.405*(1+66500/10000),
          'UV_RUN_guaranteed_corner_V':None,
          'no_precision_switch_single_fault_charge_upper_A':max(ov)*(coarse[2]/.99)/2.75,
          'no_coarse_switch_single_fault_charge_upper_A':max(ov)*input_current[2]/2.75,
          'earlier_1A_coarse_negative_fixture_charge_upper_A':max(ov)*(1.15/.99)/2.75,
          'BQ_ILIM_inverse_ratio_screening_A':[320/(parts['R3']['value_ohm']*1.01),355/parts['R3']['value_ohm'],390/(parts['R3']['value_ohm']*.99)],
          'boost_default_EN_V_nominal_5V_input':5*parts['R32']['value_ohm']/(100000+parts['R32']['value_ohm']),
          'boost_default_EN_V_assumed_minus20percent_internal_pullup':5*parts['R32']['value_ohm']*1.01/(80000+parts['R32']['value_ohm']*1.01),
          'boost_100k_external_negative_fixture_EN_V':5*100000/(100000+100000),
          'limitations':['Steady power bounds assume no other source, all main loads OFF and pack >=2.75V; no transient guarantee.',
                         'TPS25947 example table uses stated test conditions (including VIN=12V); 3-5V application accuracy still needs review.',
                         'Main inverse-resistance corner is an approximation, not a published guaranteed limit.',
                         'Supervisor threshold/temperature/leakage corners are not yet closed; only nominal divider result is shown.']}
    check('declared normal input arithmetic below conservative 2A',calc['steady_ideal_charge_upper_A_at_2p75V']<2)
    check('precision-switch short steady-bound screen',calc['no_precision_switch_single_fault_charge_upper_A']<2)
    check('coarse-switch short steady-bound screen',calc['no_coarse_switch_single_fault_charge_upper_A']<2)
    check('negative fixture detects earlier 1A coarse gap',calc['earlier_1A_coarse_negative_fixture_charge_upper_A']>2)
    check('boost default divider screening below 0.4V',calc['boost_default_EN_V_nominal_5V_input']<.4)
    check('negative fixture detects equal 100k default error',calc['boost_100k_external_negative_fixture_EN_V']>.4)
    # XML is a connectivity exchange file, not an authored/validated native schematic.
    export=ET.Element('export',version='D');design=ET.SubElement(export,'design')
    ET.SubElement(design,'source').text='power_network_B22.json'
    ET.SubElement(design,'tool').text='mochi-body B2.2 connectivity generator; NOT ERC'
    components=ET.SubElement(export,'components');nets=defaultdict(list)
    for ref,p in parts.items():
        component=ET.SubElement(components,'comp',ref=ref)
        value=p['part'] or (str(p.get('value_ohm',p.get('value_F','UNSELECTED'))))
        ET.SubElement(component,'value').text=value
        ET.SubElement(component,'footprint').text=''
        for pin,net in p['pins'].items():
            if net is not None:nets[net].append((ref,pin))
    network=ET.SubElement(export,'nets')
    for i,(name,nodes) in enumerate(sorted(nets.items()),1):
        net=ET.SubElement(network,'net',code=str(i),name=name)
        for ref,pin in nodes:ET.SubElement(net,'node',ref=ref,pin=pin)
    target=ROOT/'output/electronics';target.mkdir(parents=True,exist_ok=True)
    ET.indent(export);ET.ElementTree(export).write(target/'B22_connectivity.xml',encoding='utf-8',xml_declaration=True)
    bad=[x['check'] for x in checks if x['result']=='FAIL']
    out={'result':'FAIL' if bad else 'CHECKS_PASS_DESIGN_OPEN','scope':'pin-network consistency and conditional arithmetic; not ERC or safety approval',
         'network_sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'candidate_components':len(parts),'nets':len(nets),
         'checks':checks,'failures':bad,'arithmetic':calc,'open_blocks':d['unresolved_blocks']}
    (ROOT/'reports/b22/network_checks.json').write_text(json.dumps(out,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'result':out['result'],'checks':len(checks),'components':len(parts),'nets':len(nets),'failures':bad}))
    if bad:raise SystemExit(1)


if __name__=='__main__':main()
