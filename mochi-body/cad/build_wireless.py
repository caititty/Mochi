#!/usr/bin/env python3
"""Two explicit assemblies, three placement checks; same exterior and base CAD.

LTE hardware is a counterfactual space model, never a V1 population instruction.
"""
import json, hashlib
from pathlib import Path
from build import ROOT, Part, build, box, rounded_xy, cylinder, bbox, intersection_volume, color
import cadquery as cq


def transform(s, p):
    return s.rotate((0,0,0),tuple(p['rotate_axis']),p['angle_deg']).translate(tuple(p['center_mm']))


def make_expansion(w,p):
    c=w['carrier']; items=[]
    pcb=box(c['pcb_size_mm'])
    for x,y in c['pcb_hole_xy_mm']:
        pcb=pcb.cut(cylinder(c['hole_diameter_mm']/2,c['pcb_size_mm'][2]+2,[x,y,0]))
    raw=[('lte_carrier',pcb,'#3b8971','custom carrier budget'),
         ('ec200u',box(w['ec200u']['module_size_mm'],c['module_center_local_mm']),'#a1abb3','W02 bare module nominal; no solder-pad reconstruction'),
         ('nano_sim_holder',box(c['sim_holder_size_mm'],c['sim_center_local_mm']),'#d88941',c['sim_status']),
         ('lte_power_parts',box(c['power_parts_size_mm'],c['power_parts_center_local_mm']),'#d88941','3.8V buck-boost/load switch budget; no circuit/part selected'),
         ('lte_level_shifters',box(c['logic_parts_size_mm'],c['logic_parts_center_local_mm']),'#d88941','1.8V level shifting and control budget'),
         ('lte_service_connector',box(c['connector_size_mm'],c['connector_center_local_mm']),'#d88941','logic/service connector allocation')]
    z0,z1=c['standoff_z_mm']
    bracket=rounded_xy(c['bracket_outer_mm'],3,c['bracket_center_local_mm'])
    bracket=bracket.cut(box(c['bracket_inner_mm'],c['bracket_center_local_mm']))
    for x,y in c['pcb_hole_xy_mm']:
        boss=cylinder(c['standoff_radius_mm'],z1-z0,[x,y,(z0+z1)/2])
        bracket=bracket.fuse(boss)
        bracket=bracket.cut(cylinder(c['hole_diameter_mm']/2,20,[x,y,-4]))
    raw.append(('lte_bracket',bracket.clean(),'#c6b5d8',c['mount_note']))
    for name,s,col,note in raw:
        items.append(Part(name,transform(s,p),col,'printable' if name=='lte_bracket' else 'electronic',note))
    a=w['lte_antenna']
    antenna=Part('lte_antenna_allocation',box(a['size_mm'],a['center_mm']),'#c2994b','electronic',a['status'])
    items.append(antenna)
    return items


def screen(w,p,base,virtual):
    ext=make_expansion(w,p);tol=.01;v={x.name:x for x in virtual}
    collisions=[];outside=[];rf=[];ant=[];coax=[];tools=[]
    for a in ext:
        for b in base:
            vol=intersection_volume(a.shape,b.shape)
            if vol>tol:collisions.append({'new':a.name,'existing':b.name,'mm3':round(vol,3)})
        if a.name!='lte_antenna_allocation':
            vol=abs(a.shape.cut(v['inner_cavity_with_face_bay'].shape).Volume())
            if vol>tol:outside.append({'part':a.name,'mm3':round(vol,3)})
        vol=intersection_volume(a.shape,v['antenna_clearance'].shape)
        if vol>tol:rf.append({'part':a.name,'mm3':round(vol,3)})
    # Internal component collisions (including module/PCB contacts) are also checked.
    internal=[]
    for i,a in enumerate(ext):
        for b in ext[i+1:]:
            vol=intersection_volume(a.shape,b.shape)
            if vol>tol:internal.append({'a':a.name,'b':b.name,'mm3':round(vol,3)})
    antvol=box(w['lte_antenna']['screening_keepout_size_mm'],w['lte_antenna']['center_mm'])
    a=w['lte_antenna']
    segments=a.get('coax_corridors',[{'id':'initial','size_mm':a['coax_corridor_size_mm'],'center_mm':a['coax_corridor_center_mm']}])
    for part in base+ext:
        if part.role=='electronic' and part.name!='lte_antenna_allocation':
            vol=intersection_volume(part.shape,antvol)
            if vol>tol:ant.append({'part':part.name,'mm3':round(vol,3)})
        if part.name in ['lte_antenna_allocation','lte_carrier','lte_service_connector','ec200u']:continue
        for seg in segments:
            vol=intersection_volume(part.shape,box(seg['size_mm'],seg['center_mm']))
            if vol>tol:coax.append({'segment':seg['id'],'part':part.name,'mm3':round(vol,3)})
    for seg in segments:
        vol=intersection_volume(v['vent_channel'].shape,box(seg['size_mm'],seg['center_mm']))
        if vol>tol:coax.append({'segment':seg['id'],'part':'reserved_vent_channel','mm3':round(vol,3)})
    # Check continuous conservative extraction box after explicitly listed removals.
    carrier_parts=[a.shape for a in ext if a.name!='lte_antenna_allocation']
    bb=bbox(cq.Compound.makeCompound(carrier_parts));d=p['removal_direction'];travel=w['carrier']['extraction_travel_mm']
    size=[bb['size'][i]+abs(d[i])*travel for i in range(3)]
    center=[(bb['min'][i]+bb['max'][i])/2+d[i]*travel/2 for i in range(3)]
    swept=box(size,center);removal=[]
    for b in base:
        if b.name in p['remove_before_service']:continue
        vol=intersection_volume(swept,b.shape)
        if vol>tol:removal.append({'part':b.name,'mm3':round(vol,3)})
    for x,y in w['carrier']['pcb_hole_xy_mm']:
        tool=transform(cylinder(w['carrier']['driver_radius_mm'],w['carrier']['driver_travel_mm'],[x,y,25]),p)
        for b in base:
            if b.name in p['remove_before_service']:continue
            vol=intersection_volume(tool,b.shape)
            if vol>tol:tools.append({'hole_local':[x,y],'part':b.name,'mm3':round(vol,3)})
    # SIM access is verified on removed carrier against its own parts, not through fur.
    sim_access=transform(box(w['carrier']['sim_access_local_size_mm'],w['carrier']['sim_access_local_center_mm']),p)
    sim_block=[]
    for part in ext:
        if part.name in ['nano_sim_holder','lte_antenna_allocation']:continue
        vol=intersection_volume(sim_access,part.shape)
        if vol>tol:sim_block.append({'part':part.name,'mm3':round(vol,3)})
    return {'placement':p['id'],'collision_pairs':collisions,'internal_overlap_pairs':internal,
            'outside_inner_cavity':outside,'esp32_antenna_intrusions':rf,
            'lte_assumed_keepout_conductors':ant,'coax_corridor_blockers':coax,
            'extraction_blockers_after_listed_removals':removal,'remove_before_service':p['remove_before_service'],
            'driver_path_blockers_after_removals':tools,'sim_access_blockers_on_removed_carrier':sim_block,
            'electromagnetic_validation':'NOT_PERFORMED; LTE keepout is an assumed screening volume',
            'mount_to_main_frame':'UNRESOLVED; mounting holes are project-defined, not Quectel holes',
            'score':len(collisions)*10+len(internal)*10+len(outside)*5+len(rf)*5+len(removal)*2}


def save_assembly(path,parts,volumes=()):
    a=cq.Assembly(name=path.stem)
    for p in parts:a.add(p.shape,name=p.name,color=color(p.color))
    for p in volumes:a.add(p.shape,name=p.name,color=color(p.color,.16))
    a.save(str(path))
    imported=cq.importers.importStep(str(path)).val()
    return {'file':str(path.relative_to(ROOT)),'valid_after_import':imported.isValid(),
            'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}


def main():
    cfg=json.loads((ROOT/'config/design.json').read_text());w=json.loads((ROOT/'config/wireless.json').read_text())
    base,_,v=build(cfg)
    sensor=w['shared_sensor_allocation']
    base.append(Part(sensor['id'],box(sensor['size_mm'],sensor['center_mm']),'#d88941','electronic',sensor['status']))
    # Check the shared new sensor against the baseline too, rather than assuming it fits.
    shared_check=[{'part':b.name,'mm3':intersection_volume(base[-1].shape,b.shape)} for b in base[:-1] if intersection_volume(base[-1].shape,b.shape)>.01]
    vd={x.name:x for x in v}
    shared_fit={'outside_inner_cavity_mm3':abs(base[-1].shape.cut(vd['inner_cavity_with_face_bay'].shape).Volume()),
                'esp32_antenna_intrusion_mm3':intersection_volume(base[-1].shape,vd['antenna_clearance'].shape)}
    out=ROOT/'output/cad/wireless';out.mkdir(parents=True,exist_ok=True)
    reports=[screen(w,p,base,v) for p in w['placements']]
    p=next(p for p in w['placements'] if p['id']==w['selected_evaluation_placement']);ext=make_expansion(w,p)
    ant=Part('lte_antenna_screening_keepout',box(w['lte_antenna']['screening_keepout_size_mm'],w['lte_antenna']['center_mm']),'#ce9b50','keepout')
    coax_volumes=[Part('coax_'+s['id'],box(s['size_mm'],s['center_mm']),'#5aa5ba','keepout','Routing budget, not a cable bend sweep') for s in w['lte_antenna'].get('coax_corridors',[])]
    vol=Part('future_carrier_budget',cq.Compound.makeCompound([x.shape for x in ext if x.name!='lte_antenna_allocation']),'#b4a5d2','allocation')
    files=[save_assembly(out/'mochi_wifi_ble_P02.step',base),
           save_assembly(out/'mochi_wifi_ble_reservation_review_P02.step',base,[vol,ant,*coax_volumes]),
           save_assembly(out/'mochi_4g_expansion_eval_P02.step',base+ext),
           save_assembly(out/'mochi_4g_clearance_review_P02.step',base+ext,[*v[3:],ant,*coax_volumes])]
    for part in ext:
        cq.exporters.export(part.shape,str(out/(part.name+'.step')))
        if part.role=='printable':cq.exporters.export(part.shape,str(out/(part.name+'_CONCEPT.stl')))
    (out/'manifest.json').write_text(json.dumps({'revision':w['revision'],'body_size_unchanged':cfg['body']['datum_size'],
        'standard_lte_population':0,'evaluation_only_population':1,'files':files,
        'added_parts':[{'name':p.name,'note':p.note,**bbox(p.shape)} for p in ext]},ensure_ascii=False,indent=2)+'\n')
    r={'revision':w['revision'],'base_config_sha256':hashlib.sha256((ROOT/'config/design.json').read_bytes()).hexdigest(),
       'wireless_config_sha256':hashlib.sha256((ROOT/'config/wireless.json').read_bytes()).hexdigest(),
       'exterior_modified':False,'shared_sensor_collision_pairs':shared_check,'shared_sensor_fit':shared_fit,'selected_for_evaluation':p['id'],'candidates':reports,
       'conclusion':'NOT_RELEASED: reserved architecture, not proof of RF/thermal/power feasibility'}
    (ROOT/'reports/wireless_geometry.json').write_text(json.dumps(r,ensure_ascii=False,indent=2)+'\n')
    for x in reports:print(json.dumps({k:x[k] for k in ['placement','score','collision_pairs','outside_inner_cavity','esp32_antenna_intrusions','internal_overlap_pairs']},ensure_ascii=False))


if __name__=='__main__':main()
