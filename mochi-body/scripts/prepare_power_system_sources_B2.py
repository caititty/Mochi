#!/usr/bin/env python3
"""Extract existing primary PDFs for PS1 (adding TCA9406 B234 and TPS2553 B224) using host Poppler."""
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def main():
    out = ROOT / 'research/power_system_B2'
    (out / 'text').mkdir(parents=True, exist_ok=True)
    cli = Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies/native/poppler/poppler/bin/pdftotext'
    assert cli.is_file(), 'Existing Poppler not found; no installation attempted'
    ids = {'B209', 'B211', 'B213', 'B224', 'B225', 'B226', 'B228', 'B229', 'B230', 'B231', 'B232', 'B235', 'B236', 'B240', 'BM01', 'BR01', 'BR02'}
    rows = []
    for r in json.loads((ROOT / 'research/sources.json').read_text()):
        if r['id'] not in ids:
            continue
        p = ROOT / r['local_file']
        q = out / 'text' / (r['id'] + '_' + p.stem + '.txt')
        subprocess.run([str(cli), '-layout', str(p), str(q)], check=True, capture_output=True, timeout=30)
        rows.append(dict(
            id=r['id'],
            file=str(p.relative_to(ROOT)),
            sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
            text_file=str(q.relative_to(ROOT)),
            text_sha256=hashlib.sha256(q.read_bytes()).hexdigest(),
            url=r['url'],
        ))
    assert {r['id'] for r in rows} == ids, sorted(ids - {r['id'] for r in rows})
    (out / 'source_manifest.json').write_text(json.dumps(dict(sources=rows), indent=2) + '\n')
    print(json.dumps(dict(existing_primary_PDFs=len(rows), includes_TCA9406_and_TPS2553=True, new_software_installed=False)))


if __name__ == '__main__':
    main()
