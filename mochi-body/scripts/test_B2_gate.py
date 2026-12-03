#!/usr/bin/env python3
"""Negative tests against falsely declaring the present B2 evidence complete."""
from copy import deepcopy
import json
from unittest.mock import patch
import audit_B2
from update_stage_report import validate


def main():
    result=audit_B2.evaluate()
    assert result['integrity_status']=='PASS'
    assert not result['b2_complete_eligible']
    cases=[]
    stage=audit_B2.read(audit_B2.ROOT,'config/stages.json')
    forged=deepcopy(stage)
    b2=next(s for s in forged['stages'] if s['id']=='B2')
    b2['status']='complete'
    b2['gaps']=[]
    for item in b2['acceptance']:
        item['state']='met'
    try:
        validate(forged)
    except ValueError as exc:
        assert 'B2 cannot be marked complete' in str(exc)
        cases.append('Changing every stage checkbox cannot bypass missing implementation/evidence')
    else:
        raise AssertionError('Forged completion accepted')
    original=audit_B2.read
    def hide_blockers(root,path):
        d=original(root,path)
        if path=='config/power_B2.json':
            d['selection']['battery']['blockers']=[]
        return d
    with patch.object(audit_B2,'read',hide_blockers):
        hidden=audit_B2.evaluate()
        assert not hidden['gates'][1]['met']
        cases.append('Deleting battery blocker strings cannot bypass missing required fields')
    # Known hardware gaps remain blocking even with PASS host/geometry/ERC evidence.
    assert result['power_summary']['erc_errors']==0
    assert result['power_summary']['host_assertions']>0
    assert not result['gates'][2]['met']
    cases.append('Passing software and native ERC checks cannot approve unimplemented power logic')
    report=dict(status='PASS',scope='3 negative acceptance tests, not battery/electrical simulation',cases=cases)
    (audit_B2.ROOT/'reports/b2_completion/gate_tests.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(status='PASS',negative_cases=len(cases))))


if __name__=='__main__':
    main()
