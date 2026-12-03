#!/usr/bin/env python3
"""Diagnose original CAD depth without moving parts or changing the exterior."""
import hashlib
import html
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'cad'))
import build


def main():
    source=ROOT/'config/design.json';cfg=json.loads(source.read_text())
    parts,details,virtual=build.build(cfg)
    core=[p for p in parts if p.name not in ('usb','usb_bezel')]
    rows=[]
    for p in core:
        b=p.shape.BoundingBox()
        rows.append(dict(part=p.name,xmin=b.xmin,xmax=b.xmax,ymin=b.ymin,ymax=b.ymax,zmin=b.zmin,zmax=b.zmax))
    front=min(r['ymin'] for r in rows);rear=max(r['ymax'] for r in rows)
    target=cfg['body']['initial_core_box'][1];rear_limit=front+target
    for r in rows:r['forward_shift_lower_bound_mm']=max(0,r['ymax']-rear_limit)
    blockers=sorted([r for r in rows if r['forward_shift_lower_bound_mm']>.01],key=lambda r:-r['forward_shift_lower_bound_mm'])
    record=dict(status='DEPTH_DIAGNOSIS_ONLY_NOT_LAYOUT_APPROVAL',source='config/design.json',
        source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),baseline_revision=cfg['revision'],
        front_y_mm=front,rear_y_mm=rear,depth_mm=rear-front,target_mm=target,rear_limit_mm=rear_limit,
        excess_mm=rear-front-target,parts=rows,blockers=blockers,
        exterior_modified=False,parts_moved=False,full_design_verified=False,
        limitations=['Original concept geometry only, not CB1 PCB or final selected parts.',
          'Forward shifts are necessary individual bounds for a fixed front datum, not a simultaneous feasible layout.',
          'Cavity, harness, thermal, antenna, servo sweep and disassembly require full revalidation after any layout change.'])
    out=ROOT/'reports/core_depth';out.mkdir(exist_ok=True)
    (out/'diagnosis.json').write_text(json.dumps(record,ensure_ascii=False,indent=2)+'\n')
    svg=['<svg xmlns="http://www.w3.org/2000/svg" width="1000" height="'+str(140+len(rows)*28)+'" viewBox="0 0 1000 '+str(140+len(rows)*28)+'">',
       '<rect width="100%" height="100%" fill="#faf6ed"/>',
       '<text x="30" y="30" font-size="20">Body concept depth diagnosis / NOT a verified new layout</text>']
    scale=5.;x0=550
    for i,r in enumerate(sorted(rows,key=lambda r:r['ymax'],reverse=True)):
        y=70+i*28;color='#bf613d' if r['forward_shift_lower_bound_mm']>.01 else '#568c83'
        svg += [f'<text x="30" y="{y+15}" font-size="13">{html.escape(r["part"])}</text>',
          f'<rect x="{x0+r["ymin"]*scale}" y="{y}" width="{(r["ymax"]-r["ymin"])*scale}" height="18" fill="{color}"/>',
          f'<text x="820" y="{y+15}" font-size="12">shift bound {r["forward_shift_lower_bound_mm"]:.2f} mm</text>']
    end=80+len(rows)*28
    svg += [f'<path d="M{x0+rear_limit*scale},45 V{end}" stroke="#aa302b" stroke-dasharray="5 4"/>',
        f'<text x="30" y="{end+20}" font-size="14">Fixed front {front:.2f} mm; 90 mm target rear {rear_limit:.2f} mm; current depth {rear-front:.2f} mm.</text>','</svg>']
    (out/'depth_projection.svg').write_text('\n'.join(svg))
    text=['# 原概念机芯深度归因','',
      '**这是既有CAD的诊断，不是已经压缩成功的新装配。原始外观未改，零件未移动。**','',
      f'从实际CadQuery实体提取，前沿Y={front:.2f}mm、后沿Y={rear:.2f}mm，深度{rear-front:.2f}mm。固定当前前沿时，90mm目标要求所有刚性件后沿不超过Y={rear_limit:.2f}mm。','',
      '| 零件 | 当前后沿Y/mm | 必要前移量下界/mm |','|---|---:|---:|']
    text += [f'| {r["part"]} | {r["ymax"]:.2f} | {r["forward_shift_lower_bound_mm"]:.2f} |' for r in blockers]
    text += ['','这些位移不能直接同时应用：还会改变支架、托盘、屏幕空间、天线、线束与拆装关系。把所有零件一起向前平移也不会缩短包围盒。后续需要内部布局与支架联合重设计，不能只改报告中的90mm目标。','',
      '当前输入仍是P0.1概念代理件，并未覆盖B2最新电源候选或准确模块版本；因此不能以此冻结B3。12/16mm填充及实际PCB空间仍需重新检验。','',
      '[逐件坐标与来源哈希](core_depth/diagnosis.json) · [实际几何深度投影](core_depth/depth_projection.svg)','',
      '复现：`.venv/bin/python scripts/analyze_core_depth.py`。不安装软件、不修改原图、Brain或已有CAD输出。']
    (ROOT/'reports/core_depth_diagnosis.md').write_text('\n'.join(text)+'\n')
    print(json.dumps(dict(depth_mm=rear-front,target_mm=target,blocking_parts=[r['part'] for r in blockers],layout_closed=False)))


if __name__=='__main__':main()
