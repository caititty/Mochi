#!/usr/bin/env python3
"""Sequential native KiCad exports/ERC and independent connectivity comparison.

The runner does not install software, waive ERC violations, or edit ERC rules.
"""
from pathlib import Path
from collections import Counter,defaultdict
import hashlib
import json
import os
import subprocess
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]


def main():
    cli=ROOT/'tools/kicad/KiCad.app/Contents/MacOS/kicad-cli'
    if not cli.exists():raise SystemExit('Project-local KiCad is missing; install software only with user authorization.')
    project=ROOT/'electronics/kicad_B23b/mochi_power_B23b.kicad_sch'
    out=ROOT/'output/electronics/kicad_B23b';out.mkdir(exist_ok=True)
    reports=ROOT/'reports/b23b';reports.mkdir(exist_ok=True)
    env=os.environ.copy();env.update(KICAD_CONFIG_HOME=str(ROOT/'.cache/kicad'),XDG_CACHE_HOME=str(ROOT/'.cache'))
    commands=[['sch','export','svg','--output',str(out)+'/',str(project)],
              ['sch','export','netlist','--format','kicadxml','--output',str(out/'actual_netlist.xml'),str(project)],
              ['sch','erc','--format','json','--severity-all','--exit-code-violations','--output',str(reports/'kicad_erc.json'),str(project)]]
    results=[]
    for args in commands:
        r=subprocess.run([str(cli),*args],env=env,cwd=ROOT,capture_output=True,text=True,timeout=180)
        results.append({'command':args,'exit_code':r.returncode,'stdout':r.stdout,'stderr':r.stderr})
        if r.returncode not in ([0,5] if args[1]=='erc' else [0]):
            (reports/'kicad_execution.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
            raise SystemExit('KiCad failed: '+r.stderr+r.stdout)
    cfgpath=ROOT/'electronics/power_network_B23b.json';cfg=json.loads(cfgpath.read_text())
    expected=defaultdict(set)
    for c in cfg['components']:
        for pin,net in c['pins'].items():
            if net is not None:expected[net].add((c['ref'],str(pin)))
    refs={c['ref'] for c in cfg['components']};tree=ET.parse(out/'actual_netlist.xml').getroot()
    actual={}
    for net in tree.findall('./nets/net'):
        nodes={(n.get('ref'),n.get('pin')) for n in net.findall('node') if n.get('ref') in refs}
        if nodes and not net.get('name','').startswith('unconnected-'):actual[net.get('name')]=nodes
    mismatches=[]
    for name in sorted(expected.keys()|actual.keys()):
        if expected.get(name,set())!=actual.get(name,set()):
            mismatches.append({'net':name,'expected':sorted(expected.get(name,set())),'actual':sorted(actual.get(name,set()))})
    native_refs={c.get('ref') for c in tree.findall('./components/comp')}
    actual_refs=native_refs & refs
    # Only these explicitly declared supply assumptions may be omitted from
    # physical-instance comparison; do not silently discard arbitrary extras.
    virtual_refs={'#FLG0'+str(i) for i in range(1,8)}
    unexpected_refs=native_refs-refs-virtual_refs
    declared_dnp={c['ref'] for c in cfg['components'] if c.get('population')=='DNP'}
    native_dnp={c.get('ref') for c in tree.findall('./components/comp') if c.find('./property[@name="dnp"]') is not None}
    dnp_match=declared_dnp==native_dnp
    erc=json.loads((reports/'kicad_erc.json').read_text())
    violations=[v for sheet in erc['sheets'] for v in sheet.get('violations',[])]
    severity=Counter(v['severity'] for v in violations);types=Counter(v['type'] for v in violations)
    project_settings=json.loads(project.with_suffix('.kicad_pro').read_text())
    no_exclusions=not project_settings.get('erc',{}).get('erc_exclusions') and not any(
        v.get('excluded',False) or v['severity']=='exclusion' for v in violations)
    no_ignored_checks=not erc.get('ignored_checks')
    status='CONNECTIVITY_PASS_DESIGN_OPEN' if not mismatches and actual_refs==refs and not unexpected_refs and dnp_match and no_exclusions and no_ignored_checks else 'FAIL'
    manifest=[]
    for p in sorted((ROOT/'electronics/kicad_B23b').glob('*')):
        if p.is_file() and p.suffix in {'.kicad_sch','.kicad_sym','.kicad_pro'}:
            manifest.append({'file':str(p.relative_to(ROOT)),'sha256':hashlib.sha256(p.read_bytes()).hexdigest()})
    result={'status':status,'scope':'Native parse/export, exact pin-net comparison and unwaived ERC; no functional or safety approval',
            'native_version':erc.get('kicad_version'),'components_compared':len(actual_refs),'named_nets_compared':len(expected),
            'network_sha256':hashlib.sha256(cfgpath.read_bytes()).hexdigest(),'connectivity_mismatches':mismatches,
            'unexpected_components':sorted(unexpected_refs),'virtual_external_supply_flags':sorted(native_refs & virtual_refs),
            'declared_dnp_instances':sorted(declared_dnp),'native_dnp_instances':sorted(native_dnp),'dnp_instances_match':dnp_match,
            'erc_errors':severity['error'],'erc_warnings':severity['warning'],'erc_types':dict(types),
            'erc_exclusions_empty':no_exclusions,'erc_ignored_checks_empty':no_ignored_checks,
            'native_erc_exit_code':results[-1]['exit_code'],
            'native_project_files':manifest,'design_open_blocks':cfg['unresolved_blocks']}
    (reports/'kicad_execution.json').write_text(json.dumps(results,ensure_ascii=False,indent=2)+'\n')
    (reports/'kicad_verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({k:result[k] for k in ['status','components_compared','named_nets_compared','erc_errors','erc_warnings','erc_exclusions_empty']}))
    if status=='FAIL':raise SystemExit(1)


if __name__=='__main__':main()
