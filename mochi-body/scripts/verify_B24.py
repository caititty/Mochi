#!/usr/bin/env python3
"""Verify review artifacts without approving hardware."""
from pathlib import Path
import hashlib,json
ROOT=Path(__file__).resolve().parents[1]
checks=[]
for r in json.loads((ROOT/'reports/b24/evidence_manifest.json').read_text())['files']:
    p=ROOT/r['file'];checks.append({'check':r['file'],'pass':p.exists() and hashlib.sha256(p.read_bytes()).hexdigest()==r['sha256']})
native=json.loads((ROOT/'reports/b24/kicad_verification.json').read_text())
checks.append({'check':'native pass and DNP preserved','pass':native['status']=='CONNECTIVITY_PASS_DESIGN_OPEN' and native['dnp_instances_match']})
checks.append({'check':'14 PNG previews','pass':len(list((ROOT/'output/electronics/kicad_B24').glob('*.png')))==14})
review=json.loads((ROOT/'reports/b24/charge_review_checks.json').read_text());checks.append({'check':'CE review conditions pass with open design','pass':review['status']=='CHECKS_PASS_DESIGN_OPEN'})
fails=[x['check'] for x in checks if not x['pass']]
result={'status':'FAIL' if fails else 'PASS','scope':'Artifact integrity only; no safety/manufacturing approval','checks':checks,'failures':fails}
(ROOT/'reports/b24/review_integrity.json').write_text(json.dumps(result,indent=2)+'\n')
print(json.dumps(dict(status=result['status'],checks=len(checks),failures=fails)))
if fails:raise SystemExit(1)
