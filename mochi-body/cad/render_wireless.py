#!/usr/bin/env python3
import json
from build import ROOT,build,Part,box
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from build_wireless import make_expansion
from render_review import triangles,body_wire

def draw_scene(ax,objects):
    faces=[];colors=[]
    light=np.array([-.3,-.5,.8]);light/=np.linalg.norm(light)
    for shape,col,alpha in objects:
        tri=triangles(shape)
        normals=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
        normals/=np.maximum(np.linalg.norm(normals,axis=1)[:,None],1e-9)
        shade=.48+.48*np.maximum(0,normals@light)
        rgb=np.array(matplotlib.colors.to_rgb(col))
        faces.extend(tri);colors.extend(np.column_stack([rgb[None,:]*shade[:,None],np.full(len(shade),alpha)]))
    ax.add_collection3d(Poly3DCollection(faces,facecolors=colors,edgecolors='none',zsort='average'))

cfg=json.loads((ROOT/'config/design.json').read_text());w=json.loads((ROOT/'config/wireless.json').read_text())
base,_,_=build(cfg);s=w['shared_sensor_allocation'];base.append(Part(s['id'],box(s['size_mm'],s['center_mm']),'#d88941','electronic'))
p=next(p for p in w['placements'] if p['id']==w['selected_evaluation_placement']);ext=make_expansion(w,p)
fig=plt.figure(figsize=(15,8),facecolor='#faf8f3')
for i,title in enumerate(['Wi-Fi / BLE standard','4G expansion - evaluation only']):
    ax=fig.add_subplot(1,2,i+1,projection='3d');ax.set_facecolor('#faf8f3');ax.set_proj_type('ortho')
    objects=[]
    for part in base:
        if part.name in ['display','mask_bezel','screen_bracket']:continue
        objects.append((part.shape,part.color,1))
    if i:
        for part in ext:objects.append((part.shape,part.color,1))
        for seg in w['lte_antenna']['coax_corridors']:
            objects.append((box(seg['size_mm'],seg['center_mm']),'#61b7c9',.22))
    draw_scene(ax,objects)
    body_wire(ax,cfg['body']);ax.view_init(elev=21,azim=-70);ax.set_xlim(-85,85);ax.set_ylim(-70,70);ax.set_zlim(-8,158)
    ax.set_box_aspect((170,140,166),zoom=1.16);ax.set_axis_off();ax.set_title(title,fontsize=15,pad=0,color='#34483c')
fig.text(.055,.95,'MOCHI BODY / P0.2 / SAME EXTERIOR DATUM',fontsize=14,fontweight='bold',color='#5c4864')
fig.text(.055,.09,'Screen assembly hidden in both views to reveal the candidate bay. Orange parts are unselected budgets.',fontsize=10,color='#56685a')
fig.text(.055,.06,'No exterior enlargement. Geometric clearance is not RF, power, thermal or production approval.',fontsize=10,color='#9b684b')
fig.savefig(ROOT/'output/previews/wireless_comparison.png',dpi=150)
print('Wireless comparison rendered from CAD; exterior datum unchanged.')
