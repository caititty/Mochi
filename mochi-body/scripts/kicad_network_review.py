"""Shared native connectivity/ERC audit for new, independent candidate networks."""
from pathlib import Path
import json
import os
import subprocess
import xml.etree.ElementTree as ET


def review(root,network,project,target,reports):
    parts={p['ref']:p for p in network['components']}
    cli=root/'tools/kicad/KiCad.app/Contents/MacOS/kicad-cli'
    target.mkdir(parents=True,exist_ok=True);reports.mkdir(parents=True,exist_ok=True)
    env=os.environ.copy();env.update(KICAD_CONFIG_HOME=str(root/'.cache/kicad'),XDG_CACHE_HOME=str(root/'.cache'))
    commands=[['sch','export','svg','--output',str(target)+'/',str(project)],
              ['sch','export','netlist','--format','kicadxml','--output',str(target/'netlist.xml'),str(project)],
              ['sch','erc','--format','json','--severity-all','--exit-code-violations','--output',str(reports/'erc.json'),str(project)]]
    execution=[]
    for args in commands:
        r=subprocess.run([str(cli),*args],cwd=root,env=env,capture_output=True,text=True,timeout=180)
        execution.append(dict(command=args,exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr))
        if r.returncode not in ([0,5] if args[1]=='erc' else [0]):raise RuntimeError(r.stderr+r.stdout)
    (reports/'native_execution.json').write_text(json.dumps(execution,indent=2)+'\n')
    tree=ET.parse(target/'netlist.xml').getroot();expected={};actual={}
    expected_nc={(c['ref'],p) for c in parts.values() for p,n in c['pins'].items() if n is None}
    native_nc=set()
    for c in parts.values():
        for pin,net in c['pins'].items():
            if net is not None:expected.setdefault(net,set()).add((c['ref'],pin))
    for n in tree.findall('./nets/net'):
        nodes={(p.get('ref'),p.get('pin')) for p in n.findall('node') if p.get('ref') in parts}
        if n.get('name','').startswith('unconnected-') and nodes and nodes<=expected_nc:
            native_nc.update(nodes)
            continue
        if nodes:actual[n.get('name')]=nodes
    actual_parts={c.get('ref') for c in tree.findall('./components/comp')}
    libpins={p.get('part'):{pin.get('num'):(pin.get('name'),pin.get('type')) for pin in p.findall('./pins/pin')}
             for p in tree.findall('./libparts/libpart')}
    erc=json.loads((reports/'erc.json').read_text());v=[v for s in erc['sheets'] for v in s.get('violations',[])]
    exclusions=json.loads(project.with_suffix('.kicad_pro').read_text())['erc']['erc_exclusions']
    good_rules=not exclusions and not erc.get('ignored_checks') and not any(x.get('excluded') for x in v)
    result=dict(version=erc.get('kicad_version'),instances=len(parts),named_nets=len(expected),
                connectivity_match=expected==actual,instances_match=actual_parts==set(parts),
                explicit_no_connects_match=native_nc==expected_nc,explicit_no_connect_count=len(expected_nc),
                erc_errors=sum(x['severity']=='error' for x in v),erc_warnings=sum(x['severity']=='warning' for x in v),
                exclusions_and_ignored_checks_empty=good_rules,libpins=libpins)
    return result
