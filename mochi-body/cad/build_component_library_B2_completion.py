#!/usr/bin/env python3
"""Cross-check supplier PDF/DXF/STEP; export a separate, source-derived library."""
import hashlib
import json
from pathlib import Path
import cadquery as cq
import ezdxf
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.GeomAbs import GeomAbs_Cylinder

ROOT = Path(__file__).resolve().parents[1]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def bbox(shape):
    b = shape.BoundingBox()
    return [b.xlen, b.ylen, b.zlen]


def main():
    config = ROOT / 'config/component_library_B2_completion.json'
    p = json.loads(config.read_text())['pololu']
    sources = ROOT / 'research/b2_completion/sources'
    out = ROOT / 'output/cad/components_B2_completion'
    report_dir = ROOT / 'reports/b2_completion'
    out.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)
    vendor = cq.importers.importStep(str(sources / 'pololu_family.step')).val()
    assert max(abs(a-b) for a,b in zip(bbox(vendor)[:2],p['pcb_size_mm'][:2])) < .001
    # Read cylindrical through-hole surfaces, not inferred circles in product photos.
    cylinders = set()
    for face in vendor.Faces():
        surface = BRepAdaptor_Surface(face.wrapped)
        if surface.GetType() == GeomAbs_Cylinder:
            c = surface.Cylinder()
            d, loc = c.Axis().Direction(), c.Location()
            if abs(d.Z()) > .999:
                cylinders.add(tuple(round(v, 5) for v in (loc.X(), loc.Y(), c.Radius() * 2)))
    expected = [(xy, p['mounting_and_power_drill_mm']) for xy in
                p['mounting_holes_xy_mm'] + p['power_pad_holes_xy_mm']]
    expected += [(xy, p['header_drill_mm']) for xy in p['header_holes_xy_mm']]
    for (x, y), diameter in expected:
        assert any(max(abs(x-a), abs(y-b), abs(diameter-d)) < .001
                   for a, b, d in cylinders), ('STEP hole mismatch', x, y)

    # This particular DXF draws holes as crossed polylines; its CIRCLE blocks
    # at (0,0) are unused definitions and must not be interpreted as holes.
    doc = ezdxf.readfile(sources / 'pololu_drill.dxf')
    assert doc.units == 0, 'DXF unit metadata changed; recheck calibration against PDF'
    segments = []
    for entity in doc.modelspace():
        assert entity.dxftype() == 'POLYLINE', 'Review changed DXF format'
        vertices = [v.dxf.location for v in entity.vertices]
        if len(vertices) == 2:
            a, b = vertices
            mid = (a + b) / 2
            segments.append((mid.x * p['dxf_to_mm'], mid.y * p['dxf_to_mm'],
                             (a-b).magnitude * p['dxf_to_mm']))
    for (x, y), diameter in expected:
        crosses = [s for s in segments if max(abs(x-s[0]), abs(y-s[1]), abs(diameter-s[2])) < .006]
        assert len(crosses) == 2, ('DXF cross mismatch', x, y, crosses)

    pcb = cq.Workplane('XY').box(*p['pcb_size_mm'], centered=False)
    for (x, y), diameter in expected:
        cutter = cq.Workplane('XY').circle(diameter / 2).extrude(p['pcb_size_mm'][2]+2).translate((x,y,-1))
        pcb = pcb.cut(cutter)
    exports = []
    for name, shape, limitation in [
        ('pololu_U3V70x_FAMILY_VENDOR', vendor, 'Family with trimmer; not exact #2891 populated revision'),
        ('pololu_U3V70x_PCB_15_HOLES', pcb.val(), 'Source-derived PCB and holes only, no components or harness')
    ]:
        path = out / (name + '.step')
        assert shape.isValid()
        cq.exporters.export(shape, str(path))
        loaded = cq.importers.importStep(str(path)).val()
        error = max(abs(a-b) for a,b in zip(bbox(shape), bbox(loaded)))
        assert loaded.isValid() and error < .001
        exports.append(dict(file=str(path.relative_to(ROOT)), sha256=digest(path),
                            bbox_mm=bbox(loaded), solids=len(loaded.Solids()),
                            roundtrip_error_mm=error, limitation=limitation))
    # Engineering drill view, deliberately not a plush appearance rendering.
    width, height = p['pcb_size_mm'][:2]
    svg = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="-3 -5 {width+6} {height+11}" width="1100" height="550">',
           '<rect x="-3" y="-5" width="50" height="35" fill="#f6f8fa"/>',
           f'<rect width="{width}" height="{height}" fill="#cbe9d2" stroke="#174d32" stroke-width=".12"/>']
    for (x,y),d in expected:
        mounting = [x,y] in p['mounting_holes_xy_mm']
        svg.append(f'<circle cx="{x}" cy="{height-y}" r="{d/2}" fill="white" stroke="{"#d64933" if mounting else "#174d32"}" stroke-width=".14"/>')
    svg += ['<g font-family="sans-serif" fill="#1d2939" font-size="1.05">',
            '<text x="0" y="-2">U3V70x source geometry / mm / top view</text>',
            f'<text x="0" y="{height+2}">40.64 x 15.24 / 2 red mounting holes / 4 power + 9 header holes</text>',
            f'<text x="0" y="{height+4}">Family geometry only. No assembly, electrical or safety approval.</text>',
            '</g></svg>']
    (out/'pololu_drill_view.svg').write_text('\n'.join(svg))
    result = dict(status='PASS', scope='15 STEP/DXF hole correspondences and 2 STEP round-trips; no assembly fit claim',
                  mounting_holes=2, electrical_holes=13, dxf_units_declared=doc.units,
                  dxf_unit_calibration=p['dxf_units'], vendor_family_bbox_mm=bbox(vendor),
                  config_sha256=digest(config), exports=exports,
                  source_hashes={str(f.relative_to(ROOT)):digest(f) for f in sources.glob('pololu_*')})
    (report_dir/'component_verification.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(dict(status=result['status'], STEP_files=len(exports), holes_cross_checked=len(expected))))


if __name__ == '__main__':
    main()
