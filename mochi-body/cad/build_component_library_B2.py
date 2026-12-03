#!/usr/bin/env python3
"""B2 source-measured library, independent of the still-unresolved P0 assemblies."""
import hashlib
import json
from pathlib import Path
import xml.etree.ElementTree as ET
import cadquery as cq

ROOT = Path(__file__).resolve().parents[1]


def bbox(shape):
    b = shape.BoundingBox()
    return {'min_mm': [b.xmin, b.ymin, b.zmin], 'size_mm': [b.xlen, b.ylen, b.zlen]}


def eagle_geometry(path):
    board = ET.parse(path).getroot().find('./drawing/board')
    wires = [w.attrib for w in board.find('plain') if w.tag == 'wire' and w.get('layer') == '20']
    xs = [float(w[k]) for w in wires for k in ['x1', 'x2']]
    ys = [float(w[k]) for w in wires for k in ['y1', 'y2']]
    holes = [{k: float(h.get(k)) for k in ['x', 'y', 'drill']} for h in board.find('plain') if h.tag == 'hole']
    # On these two archived boards no library package includes mechanical holes.
    package_holes = board.findall('./libraries/library/packages/package/hole')
    assert not package_holes, 'New package holes require element transform handling'
    connectors = [e.attrib for e in board.find('elements') if e.get('name', '').startswith(('JP', 'J', 'X'))]
    return {'coordinates': 'original Eagle board coordinates, mm', 'outline_wires': wires,
            'outline_endpoint_bbox_mm': [min(xs), min(ys), max(xs), max(ys)],
            'mechanical_holes': holes, 'connector_elements': connectors,
            'note': 'Rounded outline corner arcs remain in source; no signal pads mislabelled as screw holes.'}


def main():
    source = ROOT / 'research/b2/sources'
    out = ROOT / 'output/cad/components_B2'
    out.mkdir(parents=True, exist_ok=True)
    (ROOT / 'reports/b2').mkdir(parents=True, exist_ok=True)
    config = json.loads((ROOT / 'config/power_B2.json').read_text())
    library_config = json.loads((ROOT / 'config/component_library_B2.json').read_text())
    manifest = {'status': 'SOURCE_LIBRARY_NOT_ASSEMBLY_APPROVAL', 'units': 'mm', 'files': [], 'boards': {}}
    models = []
    for entry in library_config['vendor_models']:
        name, path, ids = entry['name'], ROOT / entry['path'], entry['source_ids']
        shape = cq.importers.importStep(str(path)).val()
        for axis, angle in zip([(1,0,0),(0,1,0),(0,0,1)],entry['rotation_xyz_deg']):
            shape = shape.rotate((0,0,0),axis,angle)
        shape = shape.translate(tuple(entry['translation_mm']))
        models.append((name, shape, ids, 'vendor geometry; supplier/order revision match still required'))
        manifest['files'].append({'name': name, 'source': str(path.relative_to(ROOT)),
                                  'source_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                                  'source_bbox': bbox(shape)})

    pack = config['selection']['battery']
    for kind in ['nominal', 'drawing_max']:
        size = pack['nominal_body_mm']
        if kind == 'drawing_max':
            size = [v + tol for v, tol in zip(size, pack['body_tolerance_plus_mm'])]
        shape = cq.Workplane('XY').box(*size, centered=(False, False, False)).val()
        models.append(('LP954896_' + kind + '_BODY_ONLY', shape, ['B201'],
                       'body envelope only; no growth, connector or routed wire clearance; corner form not claimed'))
    mcu = library_config['mcu_pcb']
    pcb = cq.Workplane('XY').box(*mcu['size'], centered=(False, False, False))
    holes = mcu['hole_xy']
    for x, y in holes:
        cutter = cq.Workplane('XY').circle(mcu['hole_diameter']/2).extrude(mcu['size'][2]+1).translate((x, y, -.5))
        pcb = pcb.cut(cutter)
    models.append(('mcu_PCB_source_dimensions', pcb.val(), ['B203'],
                   'PCB and four 2mm holes from manufacturer drawing; no connector/assembly replacement'))
    manifest['boards']['mcu_family'] = {'pcb_size_mm': mcu['size'],
                                        'hole_xy_mm': holes, 'hole_diameter_mm': mcu['hole_diameter'],
                                        'source': 'B203 mechanical drawing, visually reviewed'}
    for key, filename in [('amp', 'MAX98357A_mono.brd'), ('fuel_gauge', 'MAX17048.brd')]:
        manifest['boards'][key] = eagle_geometry(source / filename)

    exports = []
    for name, shape, ids, limitation in models:
        path = out / (name + '.step')
        assert shape.isValid(), name
        cq.exporters.export(shape, str(path))
        loaded = cq.importers.importStep(str(path)).val()
        error = max(abs(a-b) for a, b in zip(bbox(shape)['size_mm'], bbox(loaded)['size_mm']))
        assert loaded.isValid() and error < .001, name
        exports.append({'name': name, 'file': str(path.relative_to(ROOT)), 'source_ids': ids,
                        'bbox': bbox(loaded), 'solids': len(loaded.Solids()),
                        'valid_after_import': loaded.isValid(), 'bbox_roundtrip_error_mm': error,
                        'sha256': hashlib.sha256(path.read_bytes()).hexdigest(), 'limitation': limitation})
    manifest['exports'] = exports
    (ROOT / 'research/b2/component_library.json').write_text(json.dumps(manifest, indent=2) + '\n')
    (ROOT / 'reports/b2/component_library_verification.json').write_text(json.dumps({
        'status': 'PASS', 'scope': '6 component library STEP round-trips only; no updated assembly fit claim',
        'exports': exports}, indent=2) + '\n')
    print(json.dumps({'component_STEPs': len(exports), 'result': 'PASS', 'assembly_modified': False}))


if __name__ == '__main__':
    main()
