#!/usr/bin/env python3
"""Technical projections from the actual CAD B-reps. No cosmetic/fur rendering."""
import json
from pathlib import Path
import numpy as np
from build import ROOT, build, ellipsoid, tail_shape, box
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection


def triangles(shape):
    vertices, faces=shape.tessellate(0.7,0.22)
    vertices=np.array([[v.x,v.y,v.z] for v in vertices])
    return vertices[np.array(faces)] if faces else np.zeros((0,3,3))


def draw(ax,shape,c,offset=(0,0,0),alpha=1):
    pts=triangles(shape)+np.array(offset)
    if not len(pts):return
    normals=np.cross(pts[:,1]-pts[:,0],pts[:,2]-pts[:,0])
    n=np.linalg.norm(normals,axis=1)
    normals=normals/np.maximum(n[:,None],1e-9)
    light=np.array([-0.3,-0.5,0.8]);light/=np.linalg.norm(light)
    shade=.48+.48*np.maximum(0,normals@light)
    rgb=np.array(matplotlib.colors.to_rgb(c))
    rgba=np.column_stack([rgb[None,:]*shade[:,None],np.full(len(shade),alpha)])
    ax.add_collection3d(Poly3DCollection(pts,facecolors=rgba,edgecolors='none',zsort='average'))


def body_wire(ax,b):
    rx,ry,rz=np.array(b['datum_size'])/2;c=np.array(b['center'])
    a=np.linspace(0,2*np.pi,100)
    for lat in np.linspace(-1.1,1.1,7):
        ax.plot(c[0]+rx*np.cos(lat)*np.cos(a),c[1]+ry*np.cos(lat)*np.sin(a),
                c[2]+rz*np.sin(lat)*np.ones_like(a),c='#c5b69c',lw=.5,alpha=.28)
    for phi in np.linspace(0,np.pi,6):
        ax.plot(c[0]+rx*np.cos(a)*np.cos(phi),c[1]+ry*np.cos(a)*np.sin(phi),
                c[2]+rz*np.sin(a),c='#c5b69c',lw=.5,alpha=.28)


def main():
    cfg=json.loads((ROOT/'config/design.json').read_text());parts,details,virtual=build(cfg)
    out=ROOT/'output/previews';out.mkdir(parents=True,exist_ok=True)
    scenes=[('internal_isometric',22,-62,'Internal assembly'),('front',0,-90,'Front projection'),
            ('left',0,180,'Left projection'),('rear',0,90,'Rear projection'),
            ('top',90,-90,'Top projection'),('bottom',-90,-90,'Bottom projection'),
            ('cutaway',20,-58,'Section at X = 0'),('exploded',19,-58,'Concept exploded view')]
    for name,elev,azim,title in scenes:
        fig=plt.figure(figsize=(8,8),facecolor='#faf8f3');ax=fig.add_subplot(111,projection='3d',computed_zorder=True)
        ax.set_facecolor('#faf8f3');ax.set_proj_type('ortho')
        cut=box([200,400,400],[-100,0,100])
        for i,p in enumerate(parts):
            s=p.shape
            if name=='cutaway':s=s.intersect(cut)
            offset=(0,0,0)
            if name=='exploded':
                if p.name in ['bottom_cover','usb_bezel','usb']:offset=(0,0,-25)
                elif p.name=='battery_tray':offset=(0,0,-10)
                elif p.name=='battery_lid':offset=(0,0,17)
                elif p.name in ['display','screen_bracket','mask_bezel']:offset=(0,-35,30)
                elif p.role=='electronic' and p.name not in ['battery']:offset=(0,0,40)
                else:offset=(0,0,5)
            if p.role=='electronic':
                for detail in details:
                    if detail.name.startswith(p.name+'__'):
                        ds=detail.shape.intersect(cut) if name=='cutaway' else detail.shape
                        draw(ax,ds,detail.color,offset)
            else:
                draw(ax,s,p.color,offset)
        if name not in ['cutaway','exploded']:
            body_wire(ax,cfg['body'])
        if name in ['internal_isometric','rear','left']:
            s,_=tail_shape(cfg,0);draw(ax,s,'#cda171',alpha=.75)
        ax.view_init(elev=elev,azim=azim,roll=0)
        ax.set_xlim(-90,90);ax.set_ylim(-105,80);ax.set_zlim(-8,172 if name!='exploded' else 200)
        ax.set_box_aspect((180,185,180 if name!='exploded' else 208),zoom=1.38);ax.set_axis_off()
        fig.text(.07,.94,'MOCHI  /  P0.1',fontweight='bold',fontsize=13,color='#55445b')
        fig.text(.07,.90,title,fontsize=18,color='#283c36')
        fig.text(.07,.06,'CAD mechanical proxies | mm | source: config/design.json',fontsize=9,color='#5b6761')
        fig.text(.07,.035,'CONCEPT ONLY - unverified dimensions and incomplete mounts',fontsize=9,color='#9e694e')
        fig.savefig(out/(name+'.png'),dpi=150,bbox_inches=None);plt.close(fig)
    # Contact sheet keeps views reviewable without a CAD desktop app.
    from PIL import Image,ImageOps,ImageDraw
    sheet=Image.new('RGB',(1800,1800),'#faf8f3')
    for i,(name,*_) in enumerate(scenes):
        im=Image.open(out/(name+'.png')).convert('RGB').resize((600,600))
        sheet.paste(im,((i%3)*600,(i//3)*600))
    d=ImageDraw.Draw(sheet);d.text((1230,1390),'ORIGINAL IMAGES REMAIN',fill='#55445b');d.text((1230,1420),'THE EXTERIOR AUTHORITY',fill='#55445b')
    sheet.save(out/'review_sheet.png')
    print('Rendered 8 technical views and contact sheet; no photorealistic exterior render claimed.')


if __name__=='__main__':main()
