#!/usr/bin/env python3
"""Body-owned test report; --network binds only an ephemeral loopback TLS port."""
import argparse
import hashlib
import importlib.metadata
import io
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--network',action='store_true');args=parser.parse_args()
    modules=['firmware.body.tests.test_native_host']
    if args.network:modules.append('firmware.body.tests.test_native_wss')
    suite=unittest.defaultTestLoader.loadTestsFromNames(modules)
    def names(s):
        for t in s:
            if isinstance(t,unittest.TestSuite):yield from names(t)
            else:yield t.id()
    ids=list(names(suite));stream=io.StringIO()
    result=unittest.TextTestRunner(stream=stream,verbosity=2).run(suite)
    folder=ROOT/'reports/native_host';folder.mkdir(exist_ok=True)
    tag='with_tls' if args.network else 'policy'
    (folder/(tag+'.log')).write_text(stream.getvalue())
    dependencies={name:importlib.metadata.version(name) for name in ['aiohttp','jsonschema']}
    files=[ROOT/'protocol/brain_073_reference/manifest.json',ROOT/'scripts/test_body_native.py']
    files+=list((ROOT/'firmware/body/host').glob('*.py'))
    files+=list((ROOT/'firmware/body/tests').glob('test_native_*.py'))
    files+=list((ROOT/'protocol/brain_073_reference').glob('*.schema.json'))
    record=dict(status='PASS' if result.wasSuccessful() else 'FAIL',date='2026-11-30',body_version='body-host/0.1.0',
        tests_run=result.testsRun,test_ids=ids,failures=[t.id() for t,_ in result.failures],errors=[t.id() for t,_ in result.errors],
        skipped=[t.id() for t,_ in result.skipped],loopback_TLS_mock_peer_tested=args.network,
        Brain_service_contacted=False,joint_confirmation=False,protocol_frozen=False,ESP_IDF_built=False,
        physical_actions=0,ASR_TTS_tested=False,simulated_buffers_only=True,
        dependencies=dependencies,executable=sys.executable,
        source_fingerprints=[dict(file=str(p.relative_to(ROOT)),sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(set(files))],
        scope='Body-only host policies and optional real TLS/WS to its own mock peer; no Brain runtime, real audio or physical safety proof')
    (folder/(tag+'.json')).write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:record[k] for k in ['status','tests_run','loopback_TLS_mock_peer_tested','Brain_service_contacted','physical_actions']}))
    if not result.wasSuccessful():print(stream.getvalue(),file=sys.stderr)
    raise SystemExit(0 if result.wasSuccessful() else 1)


if __name__=='__main__':main()
