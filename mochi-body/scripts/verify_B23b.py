#!/usr/bin/env python3
"""Check current delivery integrity, not physical safety."""
from pathlib import Path
import csv
import hashlib
import json

ROOT=Path(__file__).resolve().parents[1]
def main():
    checks=[]
    def check(name,ok):checks.append(dict(check=name,pass_=bool(ok)))
    out=ROOT/'reports/b23b'
    manifest=json.loads((out/'evidence_manifest.json').read_text())
    for row in manifest['files']:
        f=ROOT/row['file'];check(row['file'],f.is_file() and hashlib.sha256(f.read_bytes()).hexdigest()==row['sha256'])
    for row in json.loads((ROOT/'research/b23b/download_manifest.json').read_text())['files']:
        f=ROOT/row['file'];check('source '+row['id'],row['status']=='ARCHIVED' and hashlib.sha256(f.read_bytes()).hexdigest()==row['sha256'])
    cfgfile=ROOT/'electronics/power_network_B23b.json';cfg=json.loads(cfgfile.read_text());sha=hashlib.sha256(cfgfile.read_bytes()).hexdigest()
    model=json.loads((out/'continuity_checks.json').read_text());native=json.loads((out/'kicad_verification.json').read_text())
    check('source digest current in model and native report',sha==model['network_sha256']==native['network_sha256'])
    check('analysis inputs digest current',model['assumptions_sha256']==hashlib.sha256((ROOT/'config/continuity_B23b.json').read_bytes()).hexdigest())
    check('conditional checks and recovery scenarios complete',model['status']=='CONDITIONAL_CHECKS_PASS_DESIGN_OPEN' and model['fault_types']==16 and model['recovery_runs']==48 and model['boolean_health_combinations']==64)
    check('negative and residual aliases retained',model['too_short_qualification_negative_reproduced'] and model['static_healthy_alias_reproduced'] and len(model['unresolved_fault_aliases'])>=6)
    check('native connectivity and DNP match',native['status']=='CONNECTIVITY_PASS_DESIGN_OPEN' and native['dnp_instances_match'] and native['native_dnp_instances']==['R39'])
    check('native warnings not waived',native['erc_errors']==0 and native['erc_warnings']==4 and native['erc_exclusions_empty'] and native['erc_ignored_checks_empty'])
    with (out/'candidate_instances.csv').open() as f:rows=list(csv.DictReader(f))
    check('candidate/contract count and unknown prices preserved',len(rows)==len(cfg['components'])==156 and all(not x['unit_price'] for x in rows))
    directory=ROOT/'output/electronics/kicad_B23b'
    check('13 native pages and previews',len(list(directory.glob('*.svg')))==13 and len(list(directory.glob('*.png')))==13)
    check('no safety/production/SPICE claims',not any(cfg[k] for k in ['review_approved','manufacturing_release','hardware_implemented','analog_simulation_executed']) and not model['physical_safety_acceptance'] and not model['spice_executed'])
    stage=next(s for s in json.loads((ROOT/'config/stages.json').read_text())['stages'] if s['id']=='B2')
    check('B2 remains active with bounded substage delivery',stage['status']=='active' and stage['progress_report']=='B23b_continuity_review.md' and stage['substage_delivery']['scope_only'])
    failures=[x['check'] for x in checks if not x['pass_']]
    result=dict(status='FAIL' if failures else 'PASS',scope='Artifact integrity and bounded delivery evidence only; no safety approval',checks=checks,failures=failures)
    (out/'review_integrity.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(status=result['status'],checks=len(checks),failures=failures)))
    if failures:raise SystemExit(1)
if __name__=='__main__':main()
