#!/usr/bin/env python3
"""Read only whitelisted Brain contract files; no Brain imports/processes/env."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tomllib
from jsonschema import Draft202012Validator,FormatChecker

ROOT=Path(__file__).resolve().parents[1];BRAIN=ROOT.parent/'mochi-brain'


def main():
    fingerprints=[];checks=[]
    def read(path):
        data=path.read_bytes()
        fingerprints.append(dict(file=str(path.relative_to(ROOT.parent)),sha256=hashlib.sha256(data).hexdigest()))
        return data
    def load(path):return json.loads(read(path))
    def check(name,ok):checks.append(dict(check=name,passed=bool(ok)))
    project=tomllib.loads(read(BRAIN/'pyproject.toml').decode())
    readiness=load(BRAIN/'protocol/body-readiness.json')
    check('Brain metadata versions consistent',project['project']['version']==readiness['brain_version'])
    for name in ('status.schema.json','status.example.json','command.schema.json','command.example.json','gatt.json'):
        body=read(ROOT/'protocol/body'/name);snapshot=read(BRAIN/'protocol/body-reference'/name)
        check('Brain reference matches current Body '+name,body==snapshot)
    status=load(ROOT/'protocol/body/status.example.json')
    own=Draft202012Validator(load(ROOT/'protocol/body/status.schema.json'),format_checker=FormatChecker())
    peer=Draft202012Validator(load(BRAIN/'protocol/body-status.schema.json'),format_checker=FormatChecker())
    check('Body example accepted by both status schemas',own.is_valid(status) and peer.is_valid(status))
    unknown=copy.deepcopy(status);unknown['battery'].update(soc_percent=None,temperature_C=None,sample_age_ms=None,charging_state='unknown')
    unknown['core_temperature_C']=None;unknown['core_sample_age_ms']=None
    check('unknown telemetry stays null in both schemas',own.is_valid(unknown) and peer.is_valid(unknown))
    for name,value in [('soc_percent',101),('sample_age_ms',-1)]:
        bad=copy.deepcopy(status);bad['battery'][name]=value
        check('both reject bad battery '+name,not own.is_valid(bad) and not peer.is_valid(bad))
    bad=copy.deepcopy(status);bad['clear_hardware_trip']=True
    check('both reject invented remote safety field',not own.is_valid(bad) and not peer.is_valid(bad))
    hello=load(BRAIN/'evaluation/fixtures/body-hello.json')
    hs=Draft202012Validator(load(BRAIN/'protocol/body-hello.schema.json'),format_checker=FormatChecker())
    check('Brain synthetic hello conforms to JSON schema only',hs.is_valid(hello))
    # Retain rather than conceal constraints absent from exported JSON Schema.
    # No import/execution of Brain Pydantic validators is performed here.
    exposed=[]
    for name,value in [('cancel_ack',False),('actions',['nod']),('max_action_ms',3000)]:
        h=copy.deepcopy(hello);h['capabilities'][name]=value
        exposed.append(dict(field=name,test_value=value,accepted_by_exported_schema=hs.is_valid(h),
            runtime_constraint_evidence='Brain app/gateway/body_models.py BodyHello.body_contract, read-only source inspection; NOT executed'))
    check('current exported hello rejects native capability counterexamples',all(not r['accepted_by_exported_schema'] for r in exposed))
    read(BRAIN/'app/gateway/body_models.py');read(BRAIN/'protocol/body-integration.md')
    check('readiness does not claim frozen joint hardware compatibility',not readiness['protocol_frozen'] and not readiness['joint_confirmation'] and not readiness['hardware_tested'])
    result=dict(status='PASS' if all(r['passed'] for r in checks) else 'FAIL',date='2026-11-30',checks=checks,
        brain_version=readiness['brain_version'],brain_native_profile=readiness['native_profile'],
        Body_protocol='body-mgmt/0.2-draft',source_fingerprints=fingerprints,
        hello_schema_native_restriction_samples=exposed,
        body_host_WSS_implemented=True,body_host_cancel_ack_implemented=True,
        body_target_WSS_implemented=False,body_target_cancel_ack_implemented=False,
        joint_confirmation=False,end_to_end_tested=False,hardware_tested=False,
        scope='Read-only snapshot and selected JSON schema fixtures; no network, Brain import, runtime-validator execution or full compatibility proof',
        executable=sys.executable,remaining=['ESP-IDF trusted transport/session/clock adapter',
            'ESP-IDF cancellation ports and truthful target capability advertisement',
            'Action mapping and local reviewed limits', 'Audio buffering/playback acknowledgements',
            'Joint positive/negative network tests with pinned revisions'])
    (ROOT/'reports/brain_handoff_check.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(status=result['status'],checks=len(checks),brain_version=readiness['brain_version'],
        schema_runtime_gaps=sum(r['accepted_by_exported_schema'] for r in exposed),end_to_end_tested=False)))
    raise SystemExit(0 if result['status']=='PASS' else 1)


if __name__=='__main__':main()
