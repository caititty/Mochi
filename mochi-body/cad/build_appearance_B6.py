#!/usr/bin/env python3
"""B6-AP1: Editable parametric Mochi plush appearance model aligned with B3-MD1 internal core,
rendering all 7 mandated views (front, side, rear, top, bottom, cutaway, exploded) + STEP."""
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
import matplotlib
matplotlib.use("Agg")
from matplotlib.colors import to_rgb
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import numpy as np
from PIL import Image, ImageDraw
import build as base_cad


def collect_tris(shape, hex_color, offset=(0, 0, 0), alpha=1.0, emissive=False, tol=(0.35, 0.14)):
    verts, tris = shape.tessellate(tol[0], tol[1])
    if not tris:
        return None, None
    pts = np.array([(v.x + offset[0], v.y + offset[1], v.z + offset[2]) for v in verts])
    t = np.array(tris)
    polys = pts[t]
    base = np.array(to_rgb(hex_color))
    if emissive:
        cols = np.column_stack([np.tile(base, (len(polys), 1)), np.full(len(polys), alpha)])
    else:
        n = np.cross(polys[:, 1] - polys[:, 0], polys[:, 2] - polys[:, 0])
        nl = np.linalg.norm(n, axis=1, keepdims=True)
        n = np.divide(n, np.where(nl > 1e-9, nl, 1.0))
        l1 = np.array([-0.25, -0.65, 0.72])
        l1 /= np.linalg.norm(l1)
        l2 = np.array([0.40, 0.35, 0.45])
        l2 /= np.linalg.norm(l2)
        shade = np.clip(0.76 + 0.20 * np.maximum(0.0, n @ l1) + 0.08 * np.maximum(0.0, n @ l2), 0.68, 1.0)
        cols = np.column_stack([np.clip(base * shade[:, None], 0.0, 1.0), np.full(len(polys), alpha)])
    return polys, cols


def render_scene(ax, poly_batches, col_batches):
    if not poly_batches:
        return
    all_polys = np.concatenate(poly_batches, axis=0)
    all_cols = np.concatenate(col_batches, axis=0)
    coll = Poly3DCollection(all_polys, facecolors=all_cols, edgecolors="none", antialiased=False, zsort="average")
    ax.add_collection3d(coll)


def build_appearance(acfg, b3cfg):
    g = acfg["geometry"]
    pal = acfg["palette"]
    b = b3cfg["body"]
    aparts = []

    # 1. Plump cream mochi body (150x136x150mm) with slight flat sitting base & visor recess
    body = base_cad.ellipsoid(g["body_datum_mm"], g["body_center_mm"])
    flat_cut = base_cad.box([200, 200, 30], [0, 0, g["bottom_flat_cut_z_mm"] - 15.0])
    body = body.cut(flat_cut)
    visor_cut = base_cad.rounded_xz([b["mask_size"][0] + 0.4, 30.0, b["mask_size"][2] + 0.4], b["mask_corner"] + 0.2, [0, -65.0, 88])
    body = body.cut(visor_cut)
    aparts.append(base_cad.Part("plush_body", body.clean(), pal["body_cream"], "appearance"))

    # 2. Droopy caramel ears (rotated gently outward to hug the cream cheeks)
    er = g["ears"]
    for idx, (cx, cy, cz) in enumerate(er["centers_mm"]):
        ear = base_cad.ellipsoid(er["size_mm"], (0, 0, 0))
        ang = er["tilt_deg"] if idx == 0 else -er["tilt_deg"]
        ear = ear.rotate((0, 0, 0), (0, 1, 0), ang).translate((cx, cy, cz))
        aparts.append(base_cad.Part(f"ear_{'L' if idx == 0 else 'R'}", ear, pal["ear_caramel"], "appearance"))

    # 3. Mint-green top bow (two tilted pinched lobes + central knot)
    bw = g["bow"]
    for idx, (cx, cy, cz) in enumerate(bw["lobe_centers_mm"]):
        lobe = base_cad.ellipsoid(bw["lobe_size_mm"], (0, 0, 0))
        ang = -15.0 if idx == 0 else 15.0
        lobe = lobe.rotate((0, 0, 0), (0, 1, 0), ang).translate((cx, cy, cz))
        aparts.append(base_cad.Part(f"bow_lobe_{'L' if idx == 0 else 'R'}", lobe, pal["bow_mint"], "appearance"))
    knot = base_cad.ellipsoid(bw["knot_size_mm"], bw["knot_center_mm"])
    aparts.append(base_cad.Part("bow_knot", knot, pal["bow_knot"], "appearance"))

    # 4. Rounded glossy black visor following the curved mochi cheek contour with a flat central display face (Y >= -65.2)
    visor_raw = base_cad.rounded_xz([b["mask_size"][0], 24.0, b["mask_size"][2]], b["mask_corner"], [0, -58.0, 88])
    visor_dome = base_cad.ellipsoid([151.6, 138.0, 151.6], g["body_center_mm"])
    visor_front_clip = base_cad.box([200, 100, 200], [0, -15.2, 88])  # keeps Y >= -65.2
    visor = visor_raw.intersect(visor_dome).intersect(visor_front_clip)
    aparts.append(base_cad.Part("visor_panel", visor.clean(), pal["visor_black"], "appearance"))

    # Eyes (outer purple iris, inner lavender glow, crisp white highlights) & coral happy mouth cleanly proud of Y = -65.2
    for side, ex in [("L", -17.5), ("R", 17.5)]:
        outer = base_cad.ellipsoid([19.5, 1.4, 22.5], [ex, -65.8, 89.5])
        inner = base_cad.ellipsoid([11.0, 1.2, 13.0], [ex, -66.5, 89.5])
        spark1 = base_cad.ellipsoid([4.4, 1.0, 4.4], [ex - 3.5, -67.1, 94.0])
        spark2 = base_cad.ellipsoid([2.4, 1.0, 2.4], [ex + 3.2, -67.1, 85.5])
        aparts.append(base_cad.Part(f"eye_outer_{side}", outer, pal["eye_purple_outer"], "emissive"))
        aparts.append(base_cad.Part(f"eye_inner_{side}", inner, pal["eye_purple_inner"], "emissive"))
        aparts.append(base_cad.Part(f"eye_spark1_{side}", spark1, pal["eye_sparkle"], "emissive"))
        aparts.append(base_cad.Part(f"eye_spark2_{side}", spark2, pal["eye_sparkle"], "emissive"))
    mouth = base_cad.ellipsoid([10.5, 1.4, 7.5], [0.0, -65.9, 75.5])
    aparts.append(base_cad.Part("mouth_happy", mouth, pal["mouth_coral"], "emissive"))

    # 5. Four cream paws + bottom pink paw pads (pads sit slightly proud at Z=2.0..3.6 so clearly visible from bottom)
    for idx, c in enumerate(g["front_paws"]["centers_mm"]):
        paw = base_cad.ellipsoid(g["front_paws"]["size_mm"], c)
        aparts.append(base_cad.Part(f"front_paw_{idx}", paw, pal["body_shade"], "appearance"))
        pad = base_cad.ellipsoid([12.0, 10.0, 2.4], [c[0], c[1], 1.6])
        aparts.append(base_cad.Part(f"front_pad_{idx}", pad, pal["paw_pad_pink"], "emissive"))
    for idx, c in enumerate(g["rear_paws"]["centers_mm"]):
        paw = base_cad.ellipsoid(g["rear_paws"]["size_mm"], c)
        aparts.append(base_cad.Part(f"rear_paw_{idx}", paw, pal["body_shade"], "appearance"))
        pad = base_cad.ellipsoid([11.0, 9.5, 2.4], [c[0], c[1], 1.6])
        aparts.append(base_cad.Part(f"rear_pad_{idx}", pad, pal["paw_pad_pink"], "emissive"))

    # 6. Recessed cream bottom panel with USB-C slot & power slide switch indicator
    bp = g["bottom_panel"]
    panel = base_cad.rounded_xy(bp["size_mm"], 8.0, bp["center_mm"])
    aparts.append(base_cad.Part("bottom_panel", panel, pal["bottom_panel_cream"], "appearance"))
    usb_slot = base_cad.rounded_xy([10.0, 4.0, 2.0], 1.6, [-8.0, -2.0, 3.3])
    sw_cap = base_cad.rounded_xy([11.0, 6.0, 2.0], 2.2, [9.0, -2.0, 3.3])
    aparts.append(base_cad.Part("bottom_usb_slot", usb_slot, "#28262e", "appearance"))
    aparts.append(base_cad.Part("bottom_switch_cap", sw_cap, "#d4c0a3", "appearance"))

    # 7. Caramel puff tail
    tp = g["tail_puff"]
    tail = cq.Workplane("XY").sphere(tp["radius_mm"]).val().translate(tuple(tp["center_mm"]))
    aparts.append(base_cad.Part("tail_puff", tail, pal["tail_caramel"], "appearance"))
    return aparts


def main():
    acfg_path = ROOT / "config/appearance_B6.json"
    acfg = json.loads(acfg_path.read_text())
    b3cfg = json.loads((ROOT / "config/core_depth_B3.json").read_text())

    aparts = build_appearance(acfg, b3cfg)
    core_parts, core_details, _ = base_cad.build(b3cfg)

    # Export editable appearance STEP & verify dimensions against README_设计说明.txt!
    out_cad = ROOT / "output/cad/appearance_B6"
    out_cad.mkdir(parents=True, exist_ok=True)
    assy = cq.Assembly(name="mochi_appearance_B6_AP1")
    for p in aparts:
        assy.add(p.shape, name=p.name, color=base_cad.color(p.color))
    step_path = out_cad / "mochi_appearance_B6_AP1.step"
    assy.export(str(step_path))
    re_step = cq.importers.importStep(str(step_path))
    re_solids = len(re_step.solids().vals())

    # Measure key exterior dimensions
    body_bb = next(p for p in aparts if p.name == "plush_body").shape.BoundingBox()
    full_bb = cq.Compound.makeCompound([p.shape for p in aparts]).BoundingBox()
    no_tail_bb = cq.Compound.makeCompound([p.shape for p in aparts if p.name != "tail_puff"]).BoundingBox()

    dims = dict(
        body_width_mm=round(body_bb.xlen, 2),
        width_with_ears_mm=round(full_bb.xlen, 2),
        height_with_bow_mm=round(full_bb.zlen, 2),
        depth_without_tail_mm=round(no_tail_bb.ylen, 2),
        depth_with_tail_mm=round(full_bb.ylen, 2),
    )

    # Render all 7 mandated views
    out_img = ROOT / "output/appearance_B6"
    out_img.mkdir(parents=True, exist_ok=True)
    views = [
        ("01_front", 6, -90, "Front View · Cream Body, Caramel Ears, Mint Bow & Purple Eyes"),
        ("02_side_left", 6, 180, "Left Side View · Droopy Ear, Visor & Tail Profile"),
        ("03_rear", 8, 90, "Rear View · Cream Back, Mint Bow & Caramel Puff Tail"),
        ("04_top", 88, -90, "Top View · Mint Bow & Droopy Ears"),
        ("05_bottom", -88, -90, "Bottom View · 4 Paws with Pink Pads & Recessed USB-C / Switch"),
        ("06_cutaway_with_B3_MD1", 18, -56, "Cutaway at X=0 · Exterior Plush Aligned with B3-MD1 Internal Core"),
        ("07_exploded_with_B3_MD1", 18, -58, "Exploded Assembly · Exterior Shell + B3-MD1 Core Stack"),
    ]

    cut_pos_x = base_cad.box([200, 400, 400], [100, 0, 100])  # keep X >= 0 shell half in cutaway
    for fname, elev, azim, title in views:
        fig = plt.figure(figsize=(7.5, 7.5), facecolor="#fbf5ec")
        ax = fig.add_subplot(111, projection="3d", computed_zorder=True)
        ax.set_facecolor("#fbf5ec")
        ax.set_proj_type("ortho")

        pb, cb = [], []
        def add(shape, color, offset=(0, 0, 0), alpha=1.0, emissive=False, tol=(0.35, 0.14)):
            p_, c_ = collect_tris(shape, color, offset, alpha, emissive, tol)
            if p_ is not None:
                pb.append(p_)
                cb.append(c_)

        if fname == "06_cutaway_with_B3_MD1":
            for p in aparts:
                if p.name in ("plush_body", "visor_panel", "bottom_panel"):
                    sh = p.shape.intersect(cut_pos_x)
                    add(sh, p.color, (0, 0, 0), alpha=0.52 if p.name == "plush_body" else 0.92)
                elif p.name in ("ear_R", "bow_lobe_R", "bow_knot", "tail_puff", "front_paw_1", "rear_paw_1"):
                    add(p.shape, p.color, (0, 0, 0), alpha=0.88)
                elif p.role == "emissive" and (p.name.endswith("_R") or p.name == "mouth_happy"):
                    add(p.shape, p.color, (0, 0, 0), alpha=1.0, emissive=True, tol=(0.25, 0.14))
            for p in core_parts:
                if p.role == "electronic":
                    for det in core_details:
                        if det.name.startswith(p.name + "__"):
                            add(det.shape, det.color, (0, 0, 0), alpha=1.0, tol=(0.55, 0.22))
                else:
                    add(p.shape, p.color, (0, 0, 0), alpha=0.95, tol=(0.55, 0.22))
        elif fname == "07_exploded_with_B3_MD1":
            for p in aparts:
                if p.name == "plush_body":
                    add(p.shape, p.color, (0, 52, 48), alpha=0.45)
                elif p.name.startswith("bow"):
                    add(p.shape, p.color, (0, 52, 66), alpha=0.95)
                elif p.name.startswith("ear"):
                    add(p.shape, p.color, (0, 52, 48), alpha=0.88)
                elif p.name == "tail_puff":
                    add(p.shape, p.color, (0, 75, 20), alpha=0.95)
                elif p.name.startswith(("visor", "eye", "mouth")):
                    add(p.shape, p.color, (0, -45, 0), alpha=1.0, emissive=(p.role == "emissive"), tol=(0.28, 0.14))
            for p in core_parts:
                off = (0, 0, 0)
                if p.name in ("bottom_cover", "usb_bezel", "usb"):
                    off = (0, 0, -28)
                elif p.name == "battery_tray":
                    off = (0, 0, -14)
                elif p.name in ("display", "screen_bracket", "mask_bezel"):
                    off = (0, -24, 0)
                if p.role == "electronic":
                    for det in core_details:
                        if det.name.startswith(p.name + "__"):
                            add(det.shape, det.color, off, alpha=1.0, tol=(0.55, 0.22))
                else:
                    add(p.shape, p.color, off, alpha=0.92, tol=(0.55, 0.22))
        else:
            for p in aparts:
                add(p.shape, p.color, (0, 0, 0), alpha=1.0, emissive=(p.role == "emissive"), tol=(0.28, 0.14) if p.role == "emissive" else (0.35, 0.14))
        render_scene(ax, pb, cb)

        ax.view_init(elev=elev, azim=azim, roll=0)
        if fname == "07_exploded_with_B3_MD1":
            ax.set_xlim(-110, 110); ax.set_ylim(-130, 140); ax.set_zlim(-25, 225)
            ax.set_box_aspect((220, 270, 250), zoom=1.22)
        else:
            ax.set_xlim(-98, 98); ax.set_ylim(-95, 95); ax.set_zlim(-8, 178)
            ax.set_box_aspect((196, 190, 186), zoom=1.36)
        ax.set_axis_off()
        fig.text(0.05, 0.94, "MOCHI BODY  /  B6-AP1 APPEARANCE MODEL", fontweight="bold", fontsize=11.5, color="#5a435f")
        fig.text(0.05, 0.90, title, fontsize=13, color="#283d43")
        fig.text(0.05, 0.045, f"Parametric CadQuery B-rep | Body {dims['body_width_mm']}mm, w/ Ears {dims['width_with_ears_mm']}mm, H {dims['height_with_bow_mm']}mm | Aligned with B3-MD1 (89.6mm core)", fontsize=8.2, color="#635c55")
        fig.text(0.05, 0.022, "VIRTUAL APPEARANCE CONCEPT - matches references 01/02 palette & silhouette; fur texture & sewing pattern remain B7", fontsize=8.0, color="#9e694e")
        fig.savefig(out_img / f"{fname}.png", dpi=140)
        plt.close(fig)

    # Composite 7-view contact sheet (4x2 grid)
    sheet = Image.new("RGB", (2000, 1060), "#fbf5ec")
    for idx, (fname, *_) in enumerate(views):
        im = Image.open(out_img / f"{fname}.png").convert("RGB").resize((500, 500))
        sheet.paste(im, ((idx % 4) * 500, (idx // 4) * 500 + 40))
    dr = ImageDraw.Draw(sheet)
    dr.text((30, 12), "Mochi Body B6-AP1 · 7-View Appearance & B3-MD1 Internal Core Alignment", fill="#283d43")
    dr.text((1530, 740), "ORIGINAL REFERENCES 01/02\nREMAIN EXTERIOR AUTHORITY\nCore Depth: 89.64 mm\n12mm Stuffing: 0 Protrusions", fill="#5a435f")
    sheet.save(out_img / "contact_sheet_7views.png")

    checks = [
        dict(check="body width within 145-150mm constraint", passed=145.0 <= dims["body_width_mm"] <= 150.5),
        dict(check="width with droopy ears within 160-170mm constraint", passed=160.0 <= dims["width_with_ears_mm"] <= 170.5),
        dict(check="depth without tail within 135-150mm constraint", passed=135.0 <= dims["depth_without_tail_mm"] <= 150.5),
        dict(check="editable appearance STEP re-imports cleanly", passed=re_solids >= len(aparts)),
        dict(check="all 7 mandated views + composite sheet rendered",
             passed=all((out_img / f"{v[0]}.png").is_file() for v in views) and (out_img / "contact_sheet_7views.png").is_file()),
    ]
    out_rep = ROOT / "reports/appearance_B6"
    out_rep.mkdir(parents=True, exist_ok=True)
    summary = dict(
        revision="B6-AP1", date=acfg["date"],
        status="CANDIDATE_PASS_PHYSICAL_TEXTILE_OPEN" if all(c["passed"] for c in checks) else "FAIL",
        dimensions_mm=dims, checks=checks,
        step_export=dict(file=str(step_path.relative_to(ROOT)), bytes=step_path.stat().st_size,
                         sha256=hashlib.sha256(step_path.read_bytes()).hexdigest(), solids=re_solids),
        views=[f"output/appearance_B6/{v[0]}.png" for v in views],
        limitations=acfg["limitations"],
    )
    (out_rep / "checks.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    assert summary["status"] == "CANDIDATE_PASS_PHYSICAL_TEXTILE_OPEN", checks
    print(json.dumps(dict(status=summary["status"], dims=dims, views=len(views), solids=re_solids)))


if __name__ == "__main__":
    main()
