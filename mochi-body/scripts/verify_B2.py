#!/usr/bin/env python3
"""Verify B2 evidence integrity and preserve the earlier assembly baseline."""
from datetime import datetime
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    checks = []
    def check(name, ok, detail=None):
        checks.append({'check': name, 'result': 'PASS' if ok else 'FAIL', 'detail': detail})
    resources = json.loads((ROOT/'research/b2/download_manifest.json').read_text())['files']
    for r in resources:
        p=ROOT/r['file']
        ok=r['status']=='ARCHIVED' and p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==r['sha256']
        check('archive '+r['id'],ok,r['file'])
    library=json.loads((ROOT/'research/b2/component_library.json').read_text())
    for r in library['exports']:
        p=ROOT/r['file']
        check('component export '+r['name'],p.is_file() and hashlib.sha256(p.read_bytes()).hexdigest()==r['sha256']
              and r['valid_after_import'] and r['bbox_roundtrip_error_mm']<.001,
              'Round-trip validity checked by library builder; current file hash matches that result.')
    for r in library['files']:
        check('vendor geometry source '+r['name'],hashlib.sha256((ROOT/r['source']).read_bytes()).hexdigest()==r['source_sha256'])
    bom=json.loads((ROOT/'research/bom.json').read_text())
    ids=[r['id'] for r in bom['items']]
    sources={r['id'] for r in json.loads((ROOT/'research/sources.json').read_text())}
    check('BOM identity and evidence',len(ids)==len(set(ids)) and all(set(r['source_ids'])<=sources for r in bom['items']))
    check('BOM remains research only',bom['status']=='RESEARCH_BOM_NOT_PURCHASE_RELEASE' and bom['total_price'] is None)
    pack=next(r for r in bom['items'] if r['id']=='E07')
    check('Pack is conditional, not silently released',pack['selection_status']=='PCM_NTC_DOCUMENTED_CONDITIONAL'
          and 'LP954896' in pack['manufacturer_part'])
    cfgpath=ROOT/'config/power_B2.json'
    power=json.loads((ROOT/'reports/b2/power_screening.json').read_text())
    check('Electrical analysis current inputs',power['config_sha256']==hashlib.sha256(cfgpath.read_bytes()).hexdigest())
    check('Electrical limitations retained',power['status']=='CONDITIONAL_ANALYSIS_ONLY_NOT_RELEASED'
          and len(power['limitations'])>=4)
    baseline=json.loads((ROOT/'reports/geometry_check.json').read_text())
    actual=hashlib.sha256(json.dumps(json.loads((ROOT/'config/design.json').read_text()),sort_keys=True).encode()).hexdigest()
    check('P0.1 geometry config preserved',actual==baseline['config_sha256'])
    wireless=json.loads((ROOT/'reports/wireless_geometry.json').read_text())
    check('P0.2 wireless config preserved',hashlib.sha256((ROOT/'config/wireless.json').read_bytes()).hexdigest()==wireless['wireless_config_sha256'])
    # New library lives outside output/cad/wireless and must not invalidate earlier delivered STEP files.
    for r in json.loads((ROOT/'output/cad/wireless/manifest.json').read_text())['files']:
        check('P0.2 assembly preserved '+Path(r['file']).name,
              hashlib.sha256((ROOT/r['file']).read_bytes()).hexdigest()==r['sha256'])
    for r in json.loads((ROOT/'reports/export_verification.json').read_text())['files']:
        if not r['file'].startswith('output/cad/wireless/'):
            check('P0.1 artifact preserved '+Path(r['file']).name,
                  hashlib.sha256((ROOT/r['file']).read_bytes()).hexdigest()==r['sha256'])
    stage=json.loads((ROOT/'config/stages.json').read_text())
    from audit_B2 import assert_stage_claim
    try:
        assert_stage_claim(stage)
        claim_consistent=True
    except ValueError:
        claim_consistent=False
    check('B2 completion claim matches current acceptance gates',claim_consistent)
    failures=[r['check'] for r in checks if r['result']=='FAIL']
    result={'date':datetime.now().astimezone().isoformat(),'status':'FAIL' if failures else 'PASS',
            'scope':'source/export integrity and declared boundaries; not electrical or safety validation',
            'checks':checks,'failures':failures}
    (ROOT/'reports/b2/verification.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'status':result['status'],'checks':len(checks),'failures':failures}))
    if failures:raise SystemExit(1)


if __name__=='__main__':main()
