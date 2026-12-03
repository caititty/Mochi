#!/usr/bin/env python3
"""Verify the assembled review evidence; does not approve the circuit."""
from pathlib import Path
import csv
import hashlib
import json

ROOT=Path(__file__).resolve().parents[1]
def main():
    checks=[]
    def check(name,ok):checks.append({'check':name,'pass':bool(ok)})
    manifest=json.loads((ROOT/'reports/b23/evidence_manifest.json').read_text())
    for row in manifest['files']:
        p=ROOT/row['file'];check(row['file'],p.exists() and hashlib.sha256(p.read_bytes()).hexdigest()==row['sha256'])
    sources=json.loads((ROOT/'research/b23/download_manifest.json').read_text())
    for row in sources['files']:
        p=ROOT/row['file'];check('archive '+row['id'],row['status']=='ARCHIVED' and p.exists() and hashlib.sha256(p.read_bytes()).hexdigest()==row['sha256'])
    cfgpath=ROOT/'electronics/power_network_B23.json';cfg=json.loads(cfgpath.read_text());sha=hashlib.sha256(cfgpath.read_bytes()).hexdigest()
    native=json.loads((ROOT/'reports/b23/kicad_verification.json').read_text());logic=json.loads((ROOT/'reports/b23/logic_checks.json').read_text())
    check('source digest current in both check reports',native['network_sha256']==logic['source_sha256']==sha)
    check('native exact connectivity and DNP comparison passed',native['status']=='CONNECTIVITY_PASS_DESIGN_OPEN' and native['dnp_instances_match'] and native['native_dnp_instances']==['R39'])
    check('ERC open warnings retained',native['erc_errors']==0 and native['erc_warnings']==4 and native['erc_exclusions_empty'] and native['erc_ignored_checks_empty'])
    check('gate-level tests conditional, known hazard retained',logic['status']=='CHECKS_PASS_DESIGN_OPEN' and logic['fault_boolean_combinations']==32 and logic['known_unresolved_faults']['switch_common_open_retains_run'] and not logic['safety_acceptance'])
    with (ROOT/'reports/b23/candidate_instances.csv').open() as f:rows=list(csv.DictReader(f))
    check('candidate list current, all prices unquoted',len(rows)==len(cfg['components'])==96 and all(not r['unit_price'] for r in rows))
    check('eight native pages exported',len(list((ROOT/'output/electronics/kicad_B23').glob('*.svg')))==8 and len(list((ROOT/'output/electronics/kicad_B23').glob('*.png')))==8)
    check('not released as safe or manufacturing-ready',not any(cfg[k] for k in ['review_approved','manufacturing_release','hardware_implemented','analog_simulation_executed']))
    check('B2.2 retired with correction record',json.loads((ROOT/'reports/b22/superseded_by_B23.json').read_text())['status']=='SUPERSEDED_DO_NOT_USE')
    stage=json.loads((ROOT/'config/stages.json').read_text());b2=next(s for s in stage['stages'] if s['id']=='B2')
    check('B2 remains active with an existing current review',b2['status']=='active' and (ROOT/'reports'/b2['progress_report']).exists())
    failures=[c['check'] for c in checks if not c['pass']]
    result={'status':'FAIL' if failures else 'PASS','scope':'B2.3 evidence integrity only; not electrical/safety/manufacture approval','checks':checks,'failures':failures}
    (ROOT/'reports/b23/review_integrity.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'status':result['status'],'checks':len(checks),'failures':failures}))
    if failures:raise SystemExit(1)

if __name__=='__main__':main()
