#!/usr/bin/env python3
"""Archive public manufacturer documents; never execute downloaded content."""
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def fetch(row):
    row = dict(row)
    dest = ROOT / row['file']
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + '.download')
    command = ['curl', '--location', '--fail', '--silent', '--show-error',
               '--max-time', '40', '--output', str(tmp), row['url']]
    try:
        if dest.exists():
            data = dest.read_bytes()
            row['cache_reused'] = True
        else:
            subprocess.run(command, check=True, capture_output=True, timeout=45)
            data = tmp.read_bytes()
        kind = row['kind']
        if kind == 'pdf':
            assert data.startswith(b'%PDF-'), 'not PDF'
        elif kind == 'step':
            assert b'ISO-10303-21' in data[:100], 'not STEP'
        elif kind == 'zip':
            assert zipfile.is_zipfile(dest if row.get('cache_reused') else tmp), 'not ZIP'
        elif kind == 'xml':
            assert ET.fromstring(data).tag == 'eagle', 'not Eagle XML'
        elif kind == 'html':
            assert b'<html' in data.lower() or b'<!doctype html' in data.lower(), 'not HTML'
        if tmp.exists():
            tmp.replace(dest)
        row.update(status='ARCHIVED', bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    except Exception as exc:
        row.update(status='FAILED', error=str(exc))
        if tmp.exists():
            tmp.unlink()
    return row


def main():
    rows = json.loads((ROOT / 'research/b2/resources.json').read_text())
    with ThreadPoolExecutor(max_workers=5) as pool:
        result = list(pool.map(fetch, rows))
    manifest = {'fetched_at': datetime.now().astimezone().isoformat(),
                'scope': 'public technical documents, no software installed or executed', 'files': result}
    (ROOT / 'research/b2/download_manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(json.dumps([{'id': r['id'], 'status': r['status'], 'bytes': r.get('bytes'),
                       'error': r.get('error')} for r in result], indent=2))


if __name__ == '__main__':
    main()
