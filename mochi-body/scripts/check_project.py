#!/usr/bin/env python3
"""Check relocation, declared evidence links and Body environment isolation.

This verifies project organization, not mechanical or electrical safety. Brain
hashes are compared with a one-time migration snapshot, not a long-term freeze.
"""
import hashlib
import importlib.metadata
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

from update_stage_report import validate

ROOT = Path(__file__).resolve().parents[1]


def main():
    report_path = ROOT / 'reports/project_check.json'
    report_path.write_text(json.dumps({'status': 'RUNNING'}) + '\n')
    checks = []

    def record(name, ok, detail):
        checks.append({'check': name, 'status': 'PASS' if ok else 'FAIL', 'detail': detail})

    manifest = json.loads((ROOT / 'reports/reorganization_manifest.json').read_text())
    changed = []
    for relative, expected in manifest['brain_source_sha256_before'].items():
        p = ROOT.parent / relative
        if not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != expected:
            changed.append(relative)
    notes = []
    brain_observation = {
        'checked_files': len(manifest['brain_source_sha256_before']), 'changed_or_missing': changed,
        'scope': 'observation only; this audit cannot identify who changed a file; Brain development is independent',
        'action': 'preserve both the before snapshot and current Brain files; do not overwrite or roll back Brain'
    }
    if changed:
        notes.append({'note': 'Brain differs from the migration snapshot; review the bridge before integration',
                      'detail': brain_observation})

    missing = [p for p in manifest['moved_entries'] if not (ROOT / p).exists()]
    leftovers = [p for p in manifest['moved_entries'] if p != 'README.md' and (ROOT.parent / p).exists()]
    record('Body content relocated', not missing and not leftovers,
           {'missing_in_body': missing, 'remaining_at_old_root': leftovers})
    ref = ROOT / 'references'
    record('Shared original references', ref.is_symlink() and ref.resolve() == ROOT.parent / 'references', str(ref.resolve()))
    record('Body-owned interpreter', Path(sys.prefix).resolve() == (ROOT / '.venv').resolve(), sys.prefix)

    versions = {}
    for package in ['cadquery', 'jsonschema']:
        try:
            versions[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            versions[package] = None
    record('Body dependencies present', all(versions.values()), versions)

    # A forbidden interpreter reference must not itself appear as a literal here.
    forbidden = '/'.join(('mochi-brain', '.venv'))
    coupling = []
    for directory in ['cad', 'scripts', 'firmware']:
        for p in (ROOT / directory).rglob('*'):
            if p.is_file() and p.suffix in {'.py', '.hpp', '.cpp', '.cmake'}:
                if forbidden in p.read_text():
                    coupling.append(str(p.relative_to(ROOT)))
    record('No Brain interpreter borrowed by Body code', not coupling, coupling)

    stage = json.loads((ROOT / 'config/stages.json').read_text())
    try:
        validate(stage)
    except AssertionError as exc:
        record('Stage acceptance records consistent', False, str(exc))
    else:
        record('Stage acceptance records consistent', True,
               {'stages': len(stage['stages']), 'current_stage': stage['current_stage'],
                'scope': 'record consistency and evidence existence, not technical review'})

    broken, seen = [], 0
    docs = [ROOT / 'README.md', ROOT.parent / 'README.md']
    for directory in ['docs', 'electronics', 'firmware', 'protocol', 'research', 'reports']:
        docs.extend(p for p in (ROOT / directory).rglob('*.md')
                    if 'history' not in p.relative_to(ROOT).parts
                    and not p.is_relative_to(ROOT / 'research/b2/sources'))
    docs.extend((ROOT / 'output').glob('*.html'))
    for p in docs:
        text = p.read_text()
        if p.suffix == '.md':
            urls = re.findall(r'!?\[[^\]]*\]\(([^)\n]+)\)', text)
        else:
            urls = re.findall(r'(?:href|src)=[\"\x27]([^\"\x27]+)', text)
        for url in urls:
            url = url.strip().strip('<>')
            split = urlsplit(url)
            if split.scheme or split.netloc or not split.path:
                continue
            seen += 1
            if not (p.parent / unquote(split.path)).exists():
                broken.append({'file': str(p.relative_to(ROOT.parent)), 'target': url})
    record('Current Markdown and review links resolve', not broken,
           {'checked_local_links': seen, 'broken': broken, 'excluded': 'historical snapshots and upstream source archives keep original paths'})

    stale = []
    expected = (ROOT / '.venv').resolve()
    for filename in ['environment.json', 'body_protocol_tests.json']:
        data = json.loads((ROOT / 'reports' / filename).read_text())
        if Path(data.get('environment_prefix', '')).resolve() != expected:
            stale.append(filename)
    host = json.loads((ROOT / 'reports/body_host_tests.json').read_text())
    if not any(str(ROOT / 'firmware') in token for token in host['command']):
        stale.append('body_host_tests.json')
    record('Current checks use relocated Body paths', not stale, stale)

    for filename in ['export_verification.json', 'wireless_export_verification.json']:
        result = json.loads((ROOT / 'reports' / filename).read_text())
        record(filename, result['status'] == 'PASS' and not result['failures'], result['scope'])

    failures = [x['check'] for x in checks if x['status'] == 'FAIL']
    result = {'checked_at': datetime.now().astimezone().isoformat(), 'project_root': str(ROOT),
              'status': 'FAIL' if failures else 'PASS', 'scope': 'organization, isolation and links only',
              'checks': checks, 'failures': failures, 'notes': notes,
              'brain_snapshot_observation': brain_observation}
    report_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({'status': result['status'], 'checks': len(checks), 'failures': failures,
                      'notes': len(notes)}, ensure_ascii=False))
    if failures:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
