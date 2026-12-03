#!/usr/bin/env python3
"""RC1 native supply audit, IP1 deadlock diagnosis and request-only checks."""
import csv
import hashlib
import itertools
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from kicad_network_review import review
from power_integration_model_B2 import IntegratedCircuit,settle
from recovery_model_B2 import RecoveryContract

ROOT=Path(__file__).resolve().parents[1]
OUT=ROOT/'reports/recovery_B2'


def main():
    OUT.mkdir(exist_ok=True);checks=[]
    def check(name,ok):
        checks.append(dict(check=name,passed=bool(ok)))
    def load(p):return json.loads((ROOT/p).read_text())
    def sha(p):return hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
    def csvfile(name,rows):
        with (OUT/name).open('w',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
    cfg=load('config/recovery_B2.json');net=load('electronics/recovery_B2.json')
    ip=load('electronics/power_integration_B2.json');icfg=load('config/power_integration_B2.json')
    p={c['ref']:c for c in net['components']};v=cfg['candidate_values'];a=cfg['assumptions'];confirmed=cfg['confirmed']
    check('configuration current',sha('config/recovery_B2.json')==net['config_sha256'])
    check('candidate mux pins match source fixture',p['URC1']['pin_names']==confirmed['pins'])
    check('VIN1 USB priority and MODE tie',p['URC1']['pins']['3']==p['URC1']['pins']['5']=='VUSB_3V3')
    check('both mux output pins join',p['URC1']['pins']['2']==p['URC1']['pins']['7']=='AUX_MUX_OUT')
    check('protected terminal only, no cell bypass',p['URC1']['pins']['6']=='VBAT_PROT' and
          all(not any(str(n).startswith(('CELL_','BMINUS','BPLUS')) for n in c['pins'].values()) for c in net['components']))
    check('isolation link stays DNP',p['RRC4']['population']=='DNP' and v['output_link_population']=='DNP')
    check('recovery approval remains false',not cfg['pack_recovery_evidence_complete'] and not cfg['recovery_hardware_implemented'])
    for r in load('research/recovery_B2/download_manifest.json')['files']:
        data=(ROOT/r['file']).read_bytes()
        check('complete archive '+r['id'],len(data)==r['bytes'] and sha(r['file'])==r['sha256'] and b'%%EOF' in data[-1024:])
    project=ROOT/'electronics/kicad_recovery_B2/mochi_recovery_supply_B2.kicad_sch'
    native=review(ROOT,net,project,ROOT/'output/electronics/recovery_B2',OUT)
    for k in ['connectivity_match','instances_match','explicit_no_connects_match','exclusions_and_ignored_checks_empty']:
        check('native '+k,native[k])
    check('native ERC no errors/warnings',native['erc_errors']==native['erc_warnings']==0)
    tree=ET.parse(ROOT/'output/electronics/recovery_B2/netlist.xml').getroot()
    dnps={c.get('ref') for c in tree.findall('./components/comp') if c.find('./property[@name="dnp"]') is not None}
    check('native output DNP preserved',dnps=={'RRC4'})
    check('native mux pin names match source fixture',all(native['libpins']['URC1_device'][pin][0]==name for pin,name in confirmed['pins'].items()))
    native.update(network_sha256=sha('electronics/recovery_B2.json'),native_project_files=[dict(file=str(f.relative_to(ROOT)),sha256=hashlib.sha256(f.read_bytes()).hexdigest()) for f in sorted(project.parent.iterdir()) if f.is_file()])
    (OUT/'native_verification.json').write_text(json.dumps(native,indent=2)+'\n')
    # Threshold equation includes signed input leakage: VIN_trip = VREF*(1+RT/RB) + I_leak*RT.
    thresholds=[];tol=v['resistor_tolerance_fraction']
    for ref,rt,rb,leak in itertools.product(confirmed['PR1_reference_min_typ_max_V'],
            [v['PR1_upper_ohm']*(1-tol),v['PR1_upper_ohm']*(1+tol)],
            [v['PR1_lower_ohm']*(1-tol),v['PR1_lower_ohm']*(1+tol)],
            [-confirmed['PR1_leakage_max_A'],confirmed['PR1_leakage_max_A']]):
        thresholds.append(dict(reference_V=ref,upper_ohm=rt,lower_ohm=rb,leakage_A=leak,trip_V=ref*(1+rt/rb)+leak*rt))
    csvfile('PR1_corners.csv',thresholds);low=min(r['trip_V'] for r in thresholds);high=max(r['trip_V'] for r in thresholds)
    check('USB lower exploratory voltage exceeds all PR1 corners',3.15>high)
    # Static selected channel only. The transfer waveform, fault shorts, leakage,
    # failed devices and loads are not simulated by this truth-table calculation.
    supply=[]
    for usb,bat,corner in itertools.product(a['usb_control_voltage_sensitivity_V'],a['battery_port_voltage_sensitivity_V'],thresholds):
        selected='USB' if usb>=corner['trip_V'] else 'BATTERY'
        voltage=usb if selected=='USB' else bat
        supply.append(dict(usb_V=usb,battery_port_V=bat,PR1_trip_V=corner['trip_V'],selected=selected,
             selected_voltage_V=voltage,selected_input_operating=1.6<=voltage<=5.5,
             supervisor_reference_reached=voltage>=a['supervisor_reference_voltage_V'],
             downstream_link_populated=False,downstream_voltage_claim='ISOLATED_NO_LOAD_MODEL'))
    csvfile('supply_corners.csv',supply)
    check('USB can power mux with zero protected port in declared static model',all(r['selected']=='USB' and r['supervisor_reference_reached'] for r in supply if r['usb_V']>=3.15 and r['battery_port_V']==0))
    check('battery-only mux selection in declared model',all(r['selected']=='BATTERY' for r in supply if r['usb_V']==0))
    # Explore a supply gap; 6.2us is a typical datasheet value, 100/1000us are
    # pressure assumptions, not manufacturer guaranteed upper bounds.
    gaps=[];inrush=[]
    for current,cap in itertools.product(a['control_load_sensitivity_A'],a['total_output_effective_capacitance_sensitivity_F']):
        charging=cap*3.3/(confirmed['soft_start_typ_ms_at_3V3']/1000)
        inrush.append(dict(load_A=current,effective_total_capacitance_F=cap,
            capacitor_current_typ_tss_A=charging,conditional_total_A=current+charging,
            exceeds_TLV704_nameplate_150mA=current+charging>.15,
            formula_scope='constant-load C*dV/dt using typical tSS; not actual regulator startup'))
        for gap in a['supply_gap_sensitivity_us']:
            end=max(0.,3.15-current*gap*1e-6/cap)
            gaps.append(dict(load_A=current,effective_total_capacitance_F=cap,gap_us=gap,
                  end_voltage_V=end,below_supervisor_reference=end<a['supervisor_reference_voltage_V']))
    csvfile('gap_sensitivity.csv',gaps);csvfile('inrush_sensitivity.csv',inrush)
    check('gap scan retains brownout counterexamples',any(r['below_supervisor_reference'] for r in gaps))
    check('inrush scan retains overload pressure cases',any(r['exceeds_TLV704_nameplate_150mA'] for r in inrush))
    # Show the REAL IP1 cut-set rather than claim the new supply fixes the charger.
    cm=load('config/charge_monitor_B2.json');cs=load('config/charge_session_B2.json')
    model=IntegratedCircuit(ip,icfg,cm,cs)
    powerless=model.tick(0,dict(battery_V=0,raw_V=5,usb_control_supply_ok=True))
    check('IP1 controls undefined without battery supply',powerless['logic_power_valid'] is False and powerless['INPUT_ALLOW_HW'] is None)
    controls=[c for c in ip['components'] if c['ref'].startswith(('UCS','UIP'))]
    nodes={'VBAT_PROT':True,'GND':False,'CS_AON_READY':True,'LOCAL_ON_RESOLVED':True,
        'CS_SESSION_ARMED':True,'IP_BUILD_CHARGE_AUTH':True,'CS_REQ_INPUT':True,'CS_REQ_PATH':True,
        'CS_REQ_CE':True,'CM_PROTECTED_READY':True,'CM_CHARGER_READY':True,'CS_CHARGE_ALLOWED':True,
        'IP_INPUT_TIMEOUT':False,'IP_PATH_TIMEOUT':False,**{k:True for k in icfg['static_health_inputs']}}
    blocked=settle(controls,{**nodes,'UV_RUN_OK_N':False})
    cutset={n:blocked[n] for n in ('IP_HARD_GUARD','CS_HEALTH_OK','IP_DRIVER_HEALTH','INPUT_ALLOW_HW','CHARGE_PATH_ALLOW_HW','CHARGE_CE_ALLOW_HW')}
    check('real IP1 run UV blocks all charge gates even with candidate external supply',not any(cutset.values()))
    direct_caps=[dict(ref=c['ref'],value_F=c['value_F']) for c in ip['components'] if c['role']=='capacitor' and set(c['pins'].values())=={'VBAT_PROT','GND'}]
    domainpins=[dict(ref=c['ref'],part=c['part'],role=c['role'],pin=pin,pin_name=c.get('pin_names',{}).get(pin,pin),
             action='MANUAL_CLASSIFICATION_REQUIRED_KEEP_BAT_SENSE_SEPARATE')
        for c in ip['components'] for pin,netname in c['pins'].items() if netname=='VBAT_PROT']
    csvfile('IP1_battery_domain_pin_inventory.csv',domainpins)
    # Exhaustive declared REQUEST input cut-set; software pack_evidence=True is
    # only a hypothetical fixture. Current project config remains False.
    bits=['power','usb','thermal','ntc','hardware_health','local_on','pack_evidence','remote_request']
    combos=[]
    for values in itertools.product([False,True],repeat=len(bits)):
        b=dict(zip(bits,values));m=RecoveryContract(a['recovery_request_deadline_s'],b.pop('pack_evidence'))
        m.tick(0,**{**b,'local_on':False});r=m.tick(1,**b)
        expected=all(b[k] for k in ('power','usb','thermal','ntc','hardware_health','local_on')) and m.pack_evidence
        combos.append(dict(**dict(zip(bits,values)),request=r['recovery_request'],expected=expected,passed=r['recovery_request']==expected and not r['run_request'] and r['hardware_CE'] is None))
    csvfile('request_cutset.csv',combos);check('request-only cut-set combinations',all(r['passed'] for r in combos))
    # Transition tests concern retained/forgotten local edges, fault return,
    # timeout, completion and remote-only requests; not an analog safety test.
    scenarios=[]
    def case(name,ok):scenarios.append(dict(name=name,passed=bool(ok)))
    for pack in (False,True):
        m=RecoveryContract(60,pack);rows=[m.tick(t,local_on=True,remote_request=True) for t in range(5)]
        case('held ON never arms on power up, pack fixture='+str(pack),not any(r['recovery_request'] for r in rows))
    m=RecoveryContract(60,False);m.tick(0,local_on=False);r=m.tick(1,local_on=True,remote_request=True)
    case('current missing pack evidence blocks physical and remote request',not r['recovery_request'])
    for fault in ('power','usb','thermal','ntc','hardware_health'):
        m=RecoveryContract(60,True);m.tick(0,local_on=False);start=m.tick(1,local_on=True)
        stop=m.tick(2,**{fault:False},local_on=True);returned=m.tick(3,local_on=True,remote_request=True)
        case(fault+' stops request; return/remote held ON cannot restart',start['recovery_request'] and not stop['recovery_request'] and not returned['recovery_request'])
    m=RecoveryContract(60,True);m.tick(0,local_on=False);m.tick(1,local_on=True)
    before=m.tick(60,local_on=True);deadline=m.tick(61,local_on=True);after=m.tick(62,local_on=True)
    case('deadline from request start stops and latches',before['recovery_request'] and not deadline['recovery_request'] and after['state']=='LOCKOUT')
    m.tick(63,usb=False,local_on=False);m.tick(64,usb=True,local_on=False);rearmed=m.tick(65,usb=True,local_on=True)
    case('powered USB absent OFF followed by fresh edge can request again in approved fixture',rearmed['recovery_request'])
    for option in ('completed','local_off'):
        m=RecoveryContract(60,True);m.tick(0,local_on=False);m.tick(1,local_on=True)
        r=m.tick(2,local_on=option!='local_off',completed=option=='completed')
        case(option+' stops without requesting run',not r['recovery_request'] and not r['run_request'])
    case('remote input has no effect on any cut-set row',all(
        combos[i]['request']==combos[i+1]['request'] for i in range(0,len(combos),2)))
    check('transition scenarios',all(r['passed'] for r in scenarios))
    result=dict(status='PASS' if all(r['passed'] for r in checks) else 'FAIL',checks=checks,
        source_pin_fixture=confirmed['pins'],PR1_trip_min_V=low,PR1_trip_max_V=high,
        threshold_corners=len(thresholds),supply_cases=len(supply),gap_cases=len(gaps),inrush_cases=len(inrush),
        gap_brownout_pressure_cases=sum(r['below_supervisor_reference'] for r in gaps),
        inrush_over_150mA_pressure_cases=sum(r['exceeds_TLV704_nameplate_150mA'] for r in inrush),
        request_cutset_cases=len(combos),transition_scenarios=scenarios,
        IP1_low_supply_observation=powerless,IP1_UV_charge_cutset=cutset,
        IP1_direct_battery_capacitance_sum_F=sum(r['value_F'] for r in direct_caps),
        IP1_direct_battery_caps=direct_caps,battery_domain_pin_count=len(domainpins),
        IP1_network_sha256=sha('electronics/power_integration_B2.json'),
        limits=['Candidate supply remains isolated and not integrated. No recovery charge hardware implemented.',
                'Request model does not simulate CE, cell current/voltage, PCM, NTC or actual temperature.',
                'Typical timings and exploratory droop/inrush equations are not guaranteed transient results.',
                'All pack recovery evidence is missing; hypothetical True fixtures do not change project approval.'])
    (OUT/'checks.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=result['status'],checks=len(checks),supply_cases=len(supply),
        request_cases=len(combos),transition_scenarios=len(scenarios),ERC=[native['erc_errors'],native['erc_warnings']],
        main_power_integrated=False,recovery_hardware_implemented=False)))
    raise SystemExit(0 if result['status']=='PASS' else 1)


if __name__=='__main__':main()
