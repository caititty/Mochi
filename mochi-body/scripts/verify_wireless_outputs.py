#!/usr/bin/env python3
from pathlib import Path
import sys,json,hashlib
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'cad'));sys.path.insert(0,str(ROOT/'scripts'))
from build import bbox,build
from build_wireless import make_expansion
from verify_exports import stl_check
import cadquery as cq
cfg=json.loads((ROOT/'config/design.json').read_text());w=json.loads((ROOT/'config/wireless.json').read_text());p=next(p for p in w['placements'] if p['id']==w['selected_evaluation_placement'])
ext=make_expansion(w,p);out=ROOT/'output/cad/wireless';fail=[];rows=[]
for part in ext:
    imported=cq.importers.importStep(str(out/(part.name+'.step'))).val()
    err=max(abs(a-b) for a,b in zip(bbox(imported)['size'],bbox(part.shape)['size']))
    ve=abs(imported.Volume()-part.shape.Volume())/max(1,abs(part.shape.Volume()))
    r={'part':part.name,'valid':imported.isValid(),'bbox_error_mm':err,'relative_volume_error':ve}
    if not imported.isValid() or err>.001 or ve>1e-5:fail.append(part.name)
    if part.role=='printable':
        r['stl']=stl_check(out/(part.name+'_CONCEPT.stl'));r['solid_count']=len(part.shape.Solids())
        if r['solid_count']!=1 or r['stl'].get('non_two_manifold_edges',1) or r['stl'].get('degenerate_triangles',1):fail.append(part.name+' STL')
    rows.append(r)
manifest=json.loads((out/'manifest.json').read_text())
antenna=next(p for p in ext if p.name=='lte_antenna_allocation')
ab=bbox(antenna.shape);center=cfg['body']['center'];radii=[x/2 for x in cfg['body']['datum_size']]
import itertools
max_q=max(sum(((xyz[i]-center[i])/radii[i])**2 for i in range(3)) for xyz in itertools.product(*[(ab['min'][i],ab['max'][i]) for i in range(3)]))
if max_q>1:fail.append('antenna allocation outside unchanged body datum')
for f in manifest['files']:
    if hashlib.sha256((ROOT/f['file']).read_bytes()).hexdigest()!=f['sha256'] or not f['valid_after_import']:fail.append(f['file'])
geo=json.loads((ROOT/'reports/wireless_geometry.json').read_text())
if hashlib.sha256((ROOT/'config/wireless.json').read_bytes()).hexdigest()!=geo['wireless_config_sha256']:fail.append('stale wireless geometry')
baseline=json.loads((ROOT/'reports/geometry_check.json').read_text())
if hashlib.sha256(json.dumps(cfg,sort_keys=True).encode()).hexdigest()!=baseline['config_sha256']:fail.append('baseline config changed')
r={'status':'PASS' if not fail else 'FAIL','scope':'STEP/STL and provenance integrity; not design approval','antenna_max_corner_normalized_q':max_q,'added_parts':rows,'assemblies':manifest['files'],'failures':fail}
(ROOT/'reports/wireless_export_verification.json').write_text(json.dumps(r,indent=2)+'\n')
print(json.dumps({'status':r['status'],'added_parts':len(rows),'assemblies':len(manifest['files']),'failures':fail}))
if fail:raise SystemExit(1)
