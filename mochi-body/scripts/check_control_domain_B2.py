#!/usr/bin/env python3
"""CB1 native wiring audit and explicitly conditional control current ledger."""
import copy
import csv
import hashlib
import itertools
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from kicad_network_review import review

ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'reports/control_domain_B2'


def validate_migration(src,d,cfg):
    p={c['ref']:c for c in d['components']};rows={(r['ref'],r['pin']):r for r in d['migration_plan']}
    assert len(rows)==len(d['migration_plan'])==cfg['expected_battery_domain_endpoints']
    preserve=set(cfg['preserve_battery_endpoints']);usb=set(cfg['usb_pullup_endpoints'])
    for c in src['components']:
        assert p[c['ref']]['part']==c['part']
        assert p[c['ref']].get('population')==c.get('population')
        for pin,net in c['pins'].items():
            key=c['ref']+':'+pin
            expected=net if net!='VBAT_PROT' or key in preserve else 'VUSB_3V3' if key in usb else cfg['new_control_rail']
            assert p[c['ref']]['pins'][pin]==expected,(key,expected)
            if net=='VBAT_PROT':assert rows[(c['ref'],pin)]['new_net']==expected
    for ref,status in cfg['proposed_physical_population'].items():assert p[ref]['population']==status=='DNP'
    assert not d['charge_recovery_implemented'] and not d['review_approved'] and not d['manufacturing_release']


def main():
    OUT.mkdir(exist_ok=True)
    def load(p):return json.loads((ROOT/p).read_text())
    def sha(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
    def writecsv(file,rows):
        with (OUT/file).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    checks=[]
    def check(name,ok):checks.append(dict(check=name,passed=bool(ok)))
    cfg=load('config/control_domain_B2.json');d=load('electronics/control_domain_B2.json');src=load(cfg['input_network'])
    check('parameter hash current',d['config_sha256']==sha('config/control_domain_B2.json'))
    for file,digest in d['source_network_hashes'].items():check('source hash '+file,sha(file)==digest)
    validate_migration(src,d,cfg);check('all original pin changes explicitly permitted',True)
    writecsv('migration_plan.csv',d['migration_plan'])
    for ref,pin,net in [('U1','13','AON_CTRL_CANDIDATE'),('R11','1','AON_CTRL_CANDIDATE'),('RRC4','population','POPULATED')]:
        bad=copy.deepcopy(d);c=next(c for c in bad['components'] if c['ref']==ref)
        if pin=='population':c['population']=net
        else:c['pins'][pin]=net
        try:validate_migration(src,bad,cfg)
        except AssertionError:check('negative migration rejected '+ref+':'+pin,True)
        else:check('negative migration rejected '+ref+':'+pin,False)
    project=ROOT/'electronics/kicad_control_domain_B2/mochi_control_domain_B2.kicad_sch'
    native=review(ROOT,d,project,ROOT/'output/electronics/control_domain_B2',OUT)
    for k in ['connectivity_match','instances_match','explicit_no_connects_match','exclusions_and_ignored_checks_empty']:
        check('native '+k,native[k])
    # RRC4 is physically DNP. KiCad correctly reports the isolated AON power
    # domain as undriven. Preserve this error; do not add a fake power flag or
    # populate the link to turn the candidate into an apparent ERC-zero design.
    erc=load('reports/control_domain_B2/erc.json')
    errors=[v for s in erc['sheets'] for v in s.get('violations',[]) if v['severity']=='error']
    expected_isolation_error=(len(errors)==1 and errors[0]['type']=='power_pin_not_driven'
        and any('U7' in i['description'] and 'VDD' in i['description'] for i in errors[0]['items']))
    check('only declared isolated-domain ERC error retained',expected_isolation_error)
    tree=ET.parse(ROOT/'output/electronics/control_domain_B2/netlist.xml').getroot()
    dnps={c.get('ref') for c in tree.findall('./components/comp') if c.find('./property[@name="dnp"]') is not None}
    check('all three native DNP links preserved',dnps=={'R39','RIP1','RRC4'})
    native.update(network_sha256=sha('electronics/control_domain_B2.json'),native_project_files=[dict(file=str(f.relative_to(ROOT)),sha256=hashlib.sha256(f.read_bytes()).hexdigest()) for f in sorted(project.parent.iterdir()) if f.is_file()])
    (OUT/'native_verification.json').write_text(json.dumps(native,indent=2)+'\n')
    sources=load('research/control_domain_B2/source_manifest.json')['sources']
    for r in sources:
        check('primary source '+r['id'],sha(r['file'])==r['sha256'] and sha(r['text_file'])==r['text_sha256'])
    parts={c['ref']:c for c in d['components']};aon=cfg['new_control_rail'];a=cfg['pressure_assumptions'];t=cfg['datasheet_samples']
    # Wire aliases only: normal harness topology. DNP links are NOT unioned.
    alias={'PACK_SENSOR_VDD':aon,'CORE_SENSOR_VDD':aon,'PACK_SENSOR_GND':'GND','CORE_SENSOR_GND':'GND'}
    resolve=lambda n:alias.get(n,n)
    check('normal remote feeds match declared alias',parts['W4']['pins']=={'1':aon,'2':'PACK_SENSOR_VDD'} and parts['W7']['pins']=={'1':aon,'2':'CORE_SENSOR_VDD'})
    icrows=[];inputrows=[];driver_nets=set();supply_pins={}
    for c in d['components']:
        if not c['ref'].startswith('U'):continue
        pins=native['libpins'][c['ref']+'_device'];mpn=c['part']
        candidates=[n for pin,n in c['pins'].items() if pins[pin][0] in ('VCC','VDD')]
        if not candidates:continue
        rail=resolve(candidates[0]);supply_pins[c['ref']]=rail
        if rail not in [aon,'VUSB_3V3']:continue
        if mpn.startswith('SN74LVC'):
            base=t['LVC_ICC_A'];scope='ICC table requires stated input levels and zero output load; DeltaICC/dynamic/output loads separate.'
            for pin,n in c['pins'].items():
                typ=pins[pin][1]
                if typ=='output' and n is not None and rail==aon:driver_nets.add(n)
                if typ=='input' and n is not None:
                    nonrail=resolve(n) not in [aon,'VUSB_3V3','GND']
                    inputrows.append(dict(ref=c['ref'],pin=pin,net=n,supply=rail,nonrail_signal=nonrail))
        elif mpn.startswith('TPS3808'):base=t['TPS3808_IDD_A'];scope=t['TPS3808_scope']
        elif mpn.startswith('TMP390'):base=t['TMP390_average_IQ_A'];scope=t['TMP390_scope']
        elif mpn=='TLV7044PWR':base=4*t['TLV7044_per_channel_A'];scope=t['TLV7044_scope']
        elif mpn=='TLV6700DDCR':base=t['TLV6700_IDD_A'];scope=t['TLV6700_scope']
        elif mpn=='TUSB320LAIRWBR':base=t['TUSB320_UFP_typ_A'];scope=t['TUSB320_scope']
        else:raise AssertionError(('unclassified control IC',c['ref'],mpn))
        icrows.append(dict(ref=c['ref'],part=mpn,rail=rail,current_sample_A=base,scope=scope,source_ids=','.join(c['source_ids'])))
    writecsv('IC_current_ledger.csv',icrows);writecsv('LVC_inputs.csv',inputrows)
    check('all 72 AON ICs accounted',sum(r['rail']==aon for r in icrows)==72)
    check('two direct USB control ICs accounted',sum(r['rail']=='VUSB_3V3' for r in icrows)==2)
    check('152 nonrail logic endpoints retained as pressure input',sum(r['nonrail_signal'] for r in inputrows)==152)
    # Resistor currents are deliberately bounding branches, not simultaneous
    # circuit operating states. All considered return nodes are placed at 0V.
    resistors=[]
    for c in d['components']:
        if c['role']!='resistor' or c.get('population')=='DNP' or c.get('value_ohm',0)<=0:continue
        nets={resolve(n) for n in c['pins'].values()}
        if aon in nets:rail=aon;kind='direct rail, all other nodes forced zero pressure'
        elif 'VUSB_3V3' in nets:rail='VUSB_3V3';kind='direct rail, all other nodes forced zero pressure'
        elif nets & driver_nets:rail=aon;kind='logic output driven high, other resistor end forced zero pressure'
        else:continue
        resistors.append(dict(ref=c['ref'],rail=rail,value_ohm=c['value_ohm'],minimum_ohm=c['value_ohm']*(1-c.get('tolerance_fraction',.01)),basis=kind))
    writecsv('resistor_pressure_branches.csv',resistors)
    caps=[]
    for c in d['components']:
        if c['role']!='capacitor':continue
        nets={resolve(n) for n in c['pins'].values()}
        if nets=={aon,'GND'} or nets=={'AUX_MUX_OUT','GND'}:
            caps.append(dict(ref=c['ref'],rail='mux output plus migration load',nominal_F=c['value_F']))
        elif nets=={'VUSB_3V3','GND'}:caps.append(dict(ref=c['ref'],rail='direct USB regulator output',nominal_F=c['value_F']))
    writecsv('capacitance_ledger.csv',caps)
    loadcap=sum(r['nominal_F'] for r in caps if r['rail'].startswith('mux'))
    usbcap=sum(r['nominal_F'] for r in caps if r['rail'].startswith('direct'))
    check('charger BAT capacitor never charged from auxiliary in ledger',not any(r['ref']=='C5' for r in caps))
    check('merged nominal output capacitance includes remote and mux caps',abs(loadcap-17.2e-6)<1e-12)
    base_aon=sum(r['current_sample_A'] for r in icrows if r['rail']==aon)
    base_usb=sum(r['current_sample_A'] for r in icrows if r['rail']=='VUSB_3V3')
    lvc_count=sum(r['part'].startswith('SN74LVC') and r['rail']==aon for r in icrows)
    leak=sum(r['supply']==aon for r in inputrows)*a['additional_input_leakage_per_LVC_pin_A']
    supervisors=sum(r['part'].startswith('TPS3808') for r in icrows if r['rail']==aon)
    budget=[]
    for voltage,nonrail,freq in itertools.product(a['control_voltages_V'],a['nonrail_input_counts_sensitivity'],a['logic_activity_sensitivity_Hz']):
        resistor=sum(voltage/r['minimum_ohm'] for r in resistors if r['rail']==aon)
        usbres=sum(3.3/r['minimum_ohm'] for r in resistors if r['rail']=='VUSB_3V3')
        mr=supervisors*voltage/t['TPS3808_MR_min_ohm']
        dyn=lvc_count*a['effective_switching_capacitance_per_logic_IC_F']*voltage*freq
        delta=nonrail*t['LVC_delta_ICC_one_input_A']
        aon_current=base_aon+resistor+mr+leak+dyn+delta
        # USB sources all AON load when selected; mux Q and divider current are
        # small but not silently omitted. 10uA is an ASSUMED mux allowance,
        # not a substituted guaranteed TPS2116 current specification.
        usb_current=aon_current+base_usb+usbres+10e-6
        budget.append(dict(control_V=voltage,nonrail_pressure_inputs=nonrail,activity_Hz=freq,
            IC_table_samples_A=base_aon,resistor_branch_pressure_A=resistor,MR_low_pressure_A=mr,
            input_leakage_pressure_A=leak,dynamic_pressure_A=dyn,delta_ICC_pressure_A=delta,
            AON_pressure_A=aon_current,direct_USB_pressure_A=base_usb+usbres+10e-6,
            total_USB_pressure_A=usb_current,guaranteed_maximum=False))
    writecsv('current_pressure.csv',budget)
    startup=[]
    # USB-selected case is 3.3V control, not the 4.2V battery-selected case.
    usbrows=[r for r in budget if r['control_V']==3.3]
    for b,factor,rise in itertools.product(usbrows,a['capacitance_effective_factors'],a['startup_rise_ms_sensitivity']):
        cap=(loadcap+usbcap)*factor;icap=cap*3.3/(rise/1000);total=b['total_USB_pressure_A']+icap+2*t['TMP390_startup_typ_A']
        startup.append(dict(nonrail_pressure_inputs=b['nonrail_pressure_inputs'],activity_Hz=b['activity_Hz'],
             effective_cap_factor=factor,rise_ms=rise,total_charged_cap_F=cap,
             constant_load_pressure_A=b['total_USB_pressure_A'],capacitor_current_pressure_A=icap,
             sensor_startup_typ_allowance_A=2*t['TMP390_startup_typ_A'],total_pressure_A=total,
             exceeds_TLV704_150mA=total>t['TLV704_rated_output_A'],is_guaranteed_or_simulated_waveform=False))
    writecsv('startup_pressure.csv',startup)
    worst=max(usbrows,key=lambda r:r['total_USB_pressure_A'])
    thermal=[]
    for vin,ambient,rth in itertools.product(a['USB_raw_voltage_sensitivity_V'],a['ambient_temperature_C'],a['thermal_resistance_sensitivity_K_per_W']):
        power=(vin-3.3)*worst['total_USB_pressure_A']
        thermal.append(dict(USB_raw_V=vin,ambient_C=ambient,assumed_thermal_resistance_K_per_W=rth,
             regulator_dissipation_pressure_W=power,conditional_junction_C=ambient+power*rth,
             not_measured_not_toy_thermal_model=True))
    writecsv('LDO_thermal_pressure.csv',thermal)
    check('20mA assumption has retained contrary pressure scenarios',any(r['total_USB_pressure_A']>.020 for r in usbrows))
    check('startup retains above-nameplate pressure scenarios',any(r['exceeds_TLV704_150mA'] for r in startup))
    result=dict(status='CHECKS_PASS_DESIGN_OPEN' if all(r['passed'] for r in checks) else 'FAIL',scope='Native connectivity and conditional load ledger; retains one undriven AON power error, not electrical approval',
        date=cfg['date'],checks=checks,native=native,IC_count=sum(c['ref'].startswith('U') for c in d['components']),
        current_main_power_revision='IP1',migrated_endpoints=190,preserved_endpoints=5,USB_CE_endpoints=1,
        AON_IC_count=72,direct_USB_IC_count=2,LVC_nonrail_endpoint_count=152,
        AON_base_IC_table_samples_A=base_aon,USB_base_IC_table_samples_A=base_usb,
        nominal_mux_and_load_capacitance_F=loadcap,nominal_direct_USB_capacitance_F=usbcap,
        current_pressure_rows=len(budget),startup_rows=len(startup),thermal_rows=len(thermal),
        startup_over_150mA_pressure_rows=sum(r['exceeds_TLV704_150mA'] for r in startup),
        USB_selected_pressure_min_A=min(r['total_USB_pressure_A'] for r in usbrows),
        USB_selected_pressure_max_A=worst['total_USB_pressure_A'],
        startup_pressure_min_A=min(r['total_pressure_A'] for r in startup),startup_pressure_max_A=max(r['total_pressure_A'] for r in startup),
        guaranteed_worst_case_current_A=None,auxiliary_source_frozen=False,
        charge_recovery_implemented=False,safety_approval=False,manufacturing_release=False,
        retained_gaps=cfg['known_gaps'])
    (OUT/'checks.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=result['status'],checks=len(checks),ERC=[native['erc_errors'],native['erc_warnings']],
        AON_ICs=72,USB_current_pressure_mA=[1000*result['USB_selected_pressure_min_A'],1000*result['USB_selected_pressure_max_A']],
        startup_over_150mA_rows=result['startup_over_150mA_pressure_rows'],guaranteed_current=None)))
    raise SystemExit(0 if result['status']=='CHECKS_PASS_DESIGN_OPEN' else 1)


if __name__=='__main__':main()
