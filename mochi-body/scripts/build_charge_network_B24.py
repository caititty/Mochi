#!/usr/bin/env python3
"""Build the separate charge-path/CE candidate from the B2.3b baseline."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[1]
def main():
    d=json.loads((ROOT/'electronics/power_network_B23b.json').read_text())
    d.update(revision='B2.4',date='2026-11-29',release_status='CHARGE_SEQUENCE_AND_CE_CANDIDATE_NOT_RELEASED',native_schematic='electronics/kicad_B24/mochi_power_B24.kicad_sch',native_erc_report='reports/b24/kicad_erc.json',erc_execution_evidence='reports/b24/kicad_verification.json')
    p={c['ref']:c for c in d['components']};p['U3']['pins']['3']='CHARGE_PATH_ALLOW_HW';p['R30']['pins']['1']='CHARGE_PATH_ALLOW_HW'
    p['R22'].update(pins={'1':'VBAT_PROT','2':'CHG_CE_N'},value_ohm=47000,origin='PROJECT_CANDIDATE_CE_PULLUP_NOT_RELEASED')
    d['components'] += [dict(ref='U32',part='SN74LVC1G06DBVR',role='charge_ce_open_drain',pins={'1':None,'2':'CHARGE_CE_ALLOW_HW','3':'GND','4':'CHG_CE_N','5':'VUSB_3V3'},pin_names={'1':'NC','2':'A','3':'GND','4':'Y','5':'VCC'},source_ids=['B232'],selection_status='CANDIDATE_NOT_RELEASED'),dict(ref='R68',part=None,role='resistor',pins={'1':'CHARGE_CE_ALLOW_HW','2':'GND'},pin_names={'1':'1','2':'2'},source_ids=[],value_ohm=100000,tolerance_fraction=.01,selection_status='CANDIDATE_NOT_RELEASED'),dict(ref='C42',part=None,role='capacitor',pins={'1':'VUSB_3V3','2':'GND'},pin_names={'1':'1','2':'2'},source_ids=[],value_F=1e-7,voltage_rating_V=10,selection_status='CANDIDATE_NOT_RELEASED')]
    for edge in d.get('power_paths',[]):
        if edge.get('gate')=='CHARGE_ALLOW_HW':edge['gate']='CHARGE_PATH_ALLOW_HW'
    d['logical_gate_contract']={'RUN_ALLOW_HW':'RUN_ARMED AND RUN_READY AND LOCAL_ON_RESOLVED AND BUILD_RUN_AUTH',
        'RUN_CLEAR_N_HW':'RUN_READY AND RUN_OFF_SEEN','BOOST_ALLOW_HW':'buffered RUN_ALLOW_HW',
        'INPUT_ALLOW_HW':'host-contract InputWait/ChargerWait/Charge; physical driver NOT implemented',
        'CHARGE_PATH_ALLOW_HW':'host-contract ChargerWait/Charge; physical driver NOT implemented',
        'CHARGE_CE_ALLOW_HW':'host-contract Charge only; physical driver NOT implemented'}
    for b in d['unresolved_blocks']:
        if b['id']=='CHARGE_LOGIC':b.update(ports=['INPUT_ALLOW_HW','CHARGE_PATH_ALLOW_HW','CHARGE_CE_ALLOW_HW'],state='HOST_CONTRACT_ONLY_HARDWARE_NOT_IMPLEMENTED',note='No actual source/rail sensors, GPIO, off-state control supply or physical session latch. Host contract only.')
    d['known_limitations']+=['CE sink and precision switch EN are separate; R22 now pulls CE to battery domain. Full leakage/backfeed/power transitions remain unqualified.','Timing values are synthetic host fixtures. Actual permit drivers and autonomous hardware session latch are not implemented.']
    (ROOT/'electronics/power_network_B24.json').write_text(json.dumps(d,ensure_ascii=False,indent=2)+'\n')
    print('159 candidate/contract instances written; no safety release.')
if __name__=='__main__':main()
