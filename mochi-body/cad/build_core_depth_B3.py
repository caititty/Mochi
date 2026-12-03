#!/usr/bin/env python3
"""Build B3-CD1 compressed core candidate (depth <= 90mm, unchanged outer plush) and run full 3D CadQuery checks."""
import hashlib
import html
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("XDG_CACHE_HOME", str(ROOT / ".cache"))
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".cache/matplotlib"))
sys.path.insert(0, str(ROOT / "cad"))
import cadquery as cq
import build as base_cad


def main():
    cfg_path = ROOT / "config/core_depth_B3.json"
    cfg = json.loads(cfg_path.read_text())
    p01_diag = json.loads((ROOT / "reports/core_depth/diagnosis.json").read_text())

    parts, details, virtual = base_cad.build(cfg)
    result = base_cad.checks(cfg, parts, virtual)

    # Core bounding box excluding external bottom USB inlet/bezel
    core_parts = [p for p in parts if p.name not in ("usb", "usb_bezel")]
    part_rows = []
    for p in core_parts:
        bb = p.shape.BoundingBox()
        part_rows.append(dict(
            part=p.name, bom=p.bom, role=p.role,
            xmin=round(bb.xmin, 3), xmax=round(bb.xmax, 3),
            ymin=round(bb.ymin, 3), ymax=round(bb.ymax, 3),
            zmin=round(bb.zmin, 3), zmax=round(bb.zmax, 3),
            xlen=round(bb.xlen, 3), ylen=round(bb.ylen, 3), zlen=round(bb.zlen, 3),
        ))
    front_y = min(r["ymin"] for r in part_rows)
    rear_y = max(r["ymax"] for r in part_rows)
    depth_mm = round(rear_y - front_y, 3)
    width_mm = round(max(r["xmax"] for r in part_rows) - min(r["xmin"] for r in part_rows), 3)
    height_mm = round(max(r["zmax"] for r in part_rows) - min(r["zmin"] for r in part_rows), 3)
    target_box = cfg["body"]["initial_core_box"]

    # Export STEP assembly and re-import verify
    out_cad = ROOT / "output/cad/core_depth_B3"
    out_cad.mkdir(parents=True, exist_ok=True)
    assy = cq.Assembly(name="mochi_core_depth_B3_CD1")
    for p in parts:
        assy.add(p.shape, name=p.name, color=base_cad.color(p.color))
    step_path = out_cad / "mochi_core_depth_B3_CD1.step"
    assy.save(str(step_path))
    reimported = cq.importers.importStep(str(step_path))
    re_solids = len(reimported.solids().vals())
    re_bb = reimported.val().BoundingBox()

    # Summarize stuffing sensitivity (8 / 12 / 16 mm)
    stuffing_summary = {
        str(s["soft_layer_mm"]) + "mm": dict(
            failing_parts=len(s["outside"]),
            total_outside_mm3=round(sum(x["outside_mm3"] for x in s["outside"]), 2),
            details=s["outside"],
        )
        for s in result["soft_layer_sensitivity"]
    }

    checks_list = [
        dict(check="outer plush datum unchanged (150x136x150 mm)", passed=cfg["body"]["datum_size"] == [150, 136, 150]),
        dict(check="all CAD shapes valid", passed=len(result["invalid_shapes"]) == 0),
        dict(check="core depth <= 90.0 mm target", passed=depth_mm <= target_box[1] + 0.001),
        dict(check="core width <= 112.0 mm target", passed=width_mm <= target_box[0] + 0.001),
        dict(check="core height <= 110.0 mm target", passed=height_mm <= target_box[2] + 0.001),
        dict(check="zero static part-to-part overlaps", passed=len(result["static_overlaps"]) == 0),
        dict(check="zero protrusions outside 8mm soft-layer cavity", passed=len(result["outside_inner_cavity"]) == 0),
        dict(check="zero protrusions outside 12mm soft-layer cavity", passed=stuffing_summary["12mm"]["failing_parts"] == 0),
        dict(check="zero conductive intrusions into 15mm ESP32-S3 antenna keepout", passed=len(result["antenna_conductive_intrusions"]) == 0),
        dict(check="zero blocked wire/vent/USB-plug corridors", passed=len(result["blocked_corridors"]) == 0),
        dict(check="zero tail linkage collisions across -25..+25 deg", passed=len(result["tail_sampled_collisions"]) == 0),
        dict(check="zero downward tray+battery module extraction blockers (service concept)", passed=len(result["tray_module_downward_extraction_blockers"]) == 0),
        dict(check="STEP re-import valid with solids", passed=re_solids >= len(parts)),
    ]

    out_rep = ROOT / "reports/core_depth_B3"
    out_rep.mkdir(parents=True, exist_ok=True)

    # Generate side-by-side Y-depth projection SVG comparing P0.1 (107.5mm) vs B3-CD1 (<=90mm)
    rear_limit = front_y + target_box[1]
    scale = 5.0
    x0 = 560
    svg_h = 150 + len(part_rows) * 28
    svg = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="1020" height="{svg_h}" viewBox="0 0 1020 {svg_h}">',
        '<rect width="100%" height="100%" fill="#faf6ed"/>',
        f'<text x="30" y="32" font-size="20" font-family="system-ui">B3-CD1 Compressed Core Depth Projection ({depth_mm:.2f} mm vs P0.1 {p01_diag["depth_mm"]:.2f} mm)</text>',
        f'<text x="30" y="54" font-size="13" fill="#445" font-family="system-ui">Fixed front Y={front_y:.2f} mm | 90mm target rear Y={rear_limit:.2f} mm | Actual rear Y={rear_y:.2f} mm | Outer plush 150x136x150 mm UNCHANGED</text>',
    ]
    for i, r in enumerate(sorted(part_rows, key=lambda x: x["ymax"], reverse=True)):
        y = 75 + i * 28
        ok = r["ymax"] <= rear_limit + 0.001
        col = "#2f7d68" if ok else "#bf4f36"
        svg += [
            f'<text x="30" y="{y + 14}" font-size="13" font-family="system-ui">{html.escape(r["part"])}</text>',
            f'<rect x="{x0 + r["ymin"] * scale:.1f}" y="{y}" width="{(r["ymax"] - r["ymin"]) * scale:.1f}" height="18" rx="3" fill="{col}"/>',
            f'<text x="815" y="{y + 14}" font-size="12" font-family="monospace">Y=[{r["ymin"]:.1f}, {r["ymax"]:.1f}]</text>',
        ]
    end_y = 85 + len(part_rows) * 28
    svg += [
        f'<path d="M{x0 + rear_limit * scale:.1f},62 V{end_y}" stroke="#aa302b" stroke-width="2" stroke-dasharray="6 4"/>',
        f'<path d="M{x0 + p01_diag["rear_y_mm"] * scale:.1f},62 V{end_y}" stroke="#888" stroke-width="1.5" stroke-dasharray="3 3"/>',
        f'<text x="{x0 + rear_limit * scale - 60:.1f}" y="{end_y + 20}" font-size="12" fill="#aa302b" font-family="system-ui">90mm limit ({rear_limit:.1f})</text>',
        f'<text x="{x0 + p01_diag["rear_y_mm"] * scale - 40:.1f}" y="{end_y + 20}" font-size="12" fill="#666" font-family="system-ui">P0.1 rear ({p01_diag["rear_y_mm"]:.1f})</text>',
        "</svg>",
    ]
    (out_rep / "depth_projection_B3_CD1.svg").write_text("\n".join(svg))

    summary = dict(
        revision=cfg["revision"],
        date=cfg["date"],
        status="CANDIDATE_PASS_MECHANICAL_DETAILS_OPEN" if all(c["passed"] for c in checks_list) else "FAIL",
        config_sha256=hashlib.sha256(cfg_path.read_bytes()).hexdigest(),
        exterior_modified=False,
        p01_depth_mm=p01_diag["depth_mm"],
        b3_depth_mm=depth_mm,
        depth_reduction_mm=round(p01_diag["depth_mm"] - depth_mm, 3),
        core_bbox_mm=dict(width_X=width_mm, depth_Y=depth_mm, height_Z=height_mm,
                          front_Y=front_y, rear_Y=rear_y, target=target_box),
        checks=checks_list,
        stuffing_sensitivity=stuffing_summary,
        static_overlaps=result["static_overlaps"],
        near_pairs_under_1mm=result["near_pairs_under_1mm"],
        antenna_conductive_intrusions=result["antenna_conductive_intrusions"],
        blocked_corridors=result["blocked_corridors"],
        tail_sampled_collisions=result["tail_sampled_collisions"],
        battery_downward_extraction_blockers=result["battery_downward_extraction_blockers"],
        tray_module_downward_extraction_blockers=result["tray_module_downward_extraction_blockers"],
        step_export=dict(
            file=str(step_path.relative_to(ROOT)),
            sha256=hashlib.sha256(step_path.read_bytes()).hexdigest(),
            bytes=step_path.stat().st_size,
            reimported_solids=re_solids,
            reimported_bbox=[round(re_bb.xlen, 3), round(re_bb.ylen, 3), round(re_bb.zlen, 3)],
        ),
        parts=part_rows,
        retained_gaps=[
            "Candidate layout only; B2 battery revision/NTC/PCM, INMP441 breakout, and PS1 actual routed PCB outline remain open.",
            "Mounting bosses, fasteners, board retention clamps, servo reaction bracket, cable bend radii and disassembly tool clearance belong to BODY-005.",
            "12mm and 16mm soft-layer stuffing margins are explicitly computed without moving the 150x136x150mm exterior; any 16mm physical chord constraint with a 97mm-wide battery is reported honestly.",
            "Thermal/CFD/plush insulation re-simulation belongs to B4; physical testing belongs to B7.",
        ],
    )
    (out_rep / "checks.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    print(json.dumps(dict(
        status=summary["status"],
        depth_mm=depth_mm,
        p01_depth_mm=p01_diag["depth_mm"],
        width_mm=width_mm,
        height_mm=height_mm,
        passed=sum(c["passed"] for c in checks_list),
        total=len(checks_list),
        overlaps=len(result["static_overlaps"]),
        antenna=len(result["antenna_conductive_intrusions"]),
        corridors=len(result["blocked_corridors"]),
        stuffing={k: v["failing_parts"] for k, v in stuffing_summary.items()},
    ), ensure_ascii=False))
    if summary["status"] != "CANDIDATE_PASS_MECHANICAL_DETAILS_OPEN":
        print("FAILED CHECKS:", json.dumps([c for c in checks_list if not c["passed"]], indent=2))
        if result["static_overlaps"]:
            print("OVERLAPS:", json.dumps(result["static_overlaps"], indent=2))
        if result["outside_inner_cavity"]:
            print("OUTSIDE 8MM:", json.dumps(result["outside_inner_cavity"], indent=2))
        if result["antenna_conductive_intrusions"]:
            print("ANTENNA:", json.dumps(result["antenna_conductive_intrusions"], indent=2))
        if result["blocked_corridors"]:
            print("CORRIDORS:", json.dumps(result["blocked_corridors"], indent=2))
        if result["tail_sampled_collisions"]:
            print("TAIL:", json.dumps(result["tail_sampled_collisions"][:5], indent=2))
        if result["battery_downward_extraction_blockers"] or result["tray_module_downward_extraction_blockers"]:
            print("REMOVAL:", result["battery_downward_extraction_blockers"], result["tray_module_downward_extraction_blockers"])
        raise SystemExit(1)


if __name__ == "__main__":
    main()
