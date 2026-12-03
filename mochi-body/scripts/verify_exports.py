#!/usr/bin/env python3
"""Integration checks: STEP round trip, STL edge closure, validity and file hashes."""
import json,struct,hashlib,sys
from collections import Counter
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'cad'))
from build import ROOT,build,bbox
import cadquery as cq


def stl_check(path):
    b=path.read_bytes()
    if len(b)<84:return {'error':'not binary STL'}
    n=struct.unpack_from('<I',b,80)[0]
    if len(b)!=84+n*50:return {'error':'binary STL length mismatch'}
    edges=Counter();degenerate=0
    for i in range(n):
        nums=struct.unpack_from('<12f',b,84+i*50)
        vs=[tuple(round(t,5) for t in nums[j:j+3]) for j in [3,6,9]]
        if len(set(vs))<3:degenerate+=1
        for a,c in [(0,1),(1,2),(2,0)]:edges[tuple(sorted((vs[a],vs[c])))]+=1
    return {'triangles':n,'non_two_manifold_edges':sum(v!=2 for v in edges.values()),'degenerate_triangles':degenerate}


def main():
    cfg=json.loads((ROOT/'config/design.json').read_text());parts,_,_=build(cfg);out=ROOT/'output/cad'
    rows=[];fail=[]
    for p in parts:
        f=out/'parts_step'/(p.name+'.step');s=cq.importers.importStep(str(f)).val()
        da=bbox(p.shape)['size'];db=bbox(s)['size']
        err=max(abs(a-b) for a,b in zip(da,db))
        v1=p.shape.Volume();v2=s.Volume();verr=abs(v1-v2)/max(abs(v1),1)
        row={'name':p.name,'valid_after_import':s.isValid(),'max_bbox_error_mm':err,'relative_volume_error':verr}
        if not s.isValid() or err>0.001 or verr>1e-5:fail.append(p.name)
        if p.role=='printable':
            row['stl']=stl_check(out/'print_concepts_stl'/(p.name+'.stl'))
            row['solid_count']=len(p.shape.Solids())
            if any(row['stl'].get(k,1)!=0 for k in ['non_two_manifold_edges','degenerate_triangles']) or row['solid_count']!=1:fail.append(p.name+' STL')
        rows.append(row)
    # Re-open the delivered assembly as well as individual files.
    asm=cq.importers.importStep(str(out/'mochi_assembly_P01.step')).val()
    if not asm.isValid():fail.append('assembly')
    r={'status':'PASS' if not fail else 'FAIL','scope':'export integrity only, not design/manufacture validation',
       'failures':fail,'parts':rows,'assembly_valid_after_import':asm.isValid(),'assembly_solid_count':len(asm.Solids()),
       'files':[{'file':str(f.relative_to(ROOT)),'bytes':f.stat().st_size,'sha256':hashlib.sha256(f.read_bytes()).hexdigest()} for f in sorted(out.rglob('*')) if f.is_file()]}
    (ROOT/'reports/export_verification.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps({'status':r['status'],'parts':len(rows),'printables':sum(p.role=='printable' for p in parts),'failures':fail}))
    if fail:raise SystemExit(1)


if __name__=='__main__':main()
