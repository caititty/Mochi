#!/usr/bin/env python3
"""Mochi P0: executable mechanical concept, mm. Never a production release.

Only config/design.json carries design dimensions. Sources and per-feature evidence
must be reviewed before replacing proxies with manufacturer geometry.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import math
import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("XDG_CACHE_HOME", str(ROOT / ".cache"))
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".cache/matplotlib"))
import cadquery as cq


@dataclass
class Part:
    name: str
    shape: cq.Shape
    color: str
    role: str
    note: str = ""
    bom: str | None = None


def box(size, center=(0, 0, 0)):
    return cq.Workplane("XY").box(*size).val().translate(tuple(center))


def rounded_xy(size, radius, center=(0, 0, 0)):
    x, y, z = size
    if not (0 < radius < min(x, y) / 2):
        raise ValueError(f"Invalid corner radius {radius} for {size}")
    return (cq.Workplane("XY").box(x, y, z).edges("|Z").fillet(radius)
            .val().translate(tuple(center)))


def rounded_xz(size, radius, center):
    x, y, z = size
    return (cq.Workplane("XY").box(x, y, z).edges("|Y").fillet(radius)
            .val().translate(tuple(center)))


def cylinder(radius, length, center, axis="Z"):
    v = {"X": (1, 0, 0), "Y": (0, 1, 0), "Z": (0, 0, 1)}[axis]
    origin = tuple(center[i] - v[i] * length / 2 for i in range(3))
    return cq.Solid.makeCylinder(radius, length, cq.Vector(*origin), cq.Vector(*v))


def ellipsoid(size, center):
    x, y, z = [t / 2 for t in size]
    # General affine scale intentionally produces a B-spline representation.
    tr = cq.Matrix([[x, 0, 0, 0], [0, y, 0, 0], [0, 0, z, 0], [0, 0, 0, 1]])
    return cq.Workplane("XY").sphere(1).val().transformGeometry(tr).translate(tuple(center))


def union(shapes):
    if not shapes:
        raise ValueError("No shapes")
    result = shapes[0]
    for shape in shapes[1:]:
        result = result.fuse(shape)
    return result.clean()


def color(h, alpha=1.0):
    return cq.Color(*(int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)), alpha)


def primitive(p):
    if p["type"] == "box":
        return box(p["size"], p["center"])
    if p["type"] == "cylinder":
        return cylinder(p["radius"], p["length"], p["center"], p["axis"])
    raise ValueError(p["type"])


def header(h):
    # Pins only; connector shell and mating volumes are explicit separate budgets.
    shapes = []
    step = "XYZ".index(h["step_axis"])
    row = "XYZ".index(h.get("row_axis", "X"))
    axis = "XYZ".index(h["pin_axis"])
    for r in range(h["rows"]):
        for i in range(h["count"]):
            pos = h["start"].copy()
            pos[step] += i * h["pitch"]
            pos[row] += r * h["pitch"]
            dims = [h["pin_width"]] * 3
            dims[axis] = h["pin_length"]
            shapes.append(box(dims, pos))
    return cq.Compound.makeCompound(shapes)


def build(cfg):
    parts: list[Part] = []
    details: list[Part] = []
    virtual: list[Part] = []
    m, b = cfg["mechanical"], cfg["body"]
    for comp in cfg["components"]:
        owned = []
        for f in comp["primitives"]:
            s = primitive(f).translate(tuple(comp["position"]))
            record = Part(comp["id"] + "__" + f["id"], s,
                          f.get("color", comp["color"]), "allocation" if f.get("virtual") else "electronic",
                          f["evidence"], comp["bom"])
            if f.get("virtual"):
                virtual.append(record)
            else:
                details.append(record)
                owned.append(s)
        for h in comp["headers"]:
            s = header(h).translate(tuple(comp["position"]))
            details.append(Part(comp["id"] + "__header_" + h["id"], s, "#ccac57", "electronic",
                                "pitch/pin envelope; positions are provisional", comp["bom"]))
            owned.append(s)
        shape = cq.Compound.makeCompound(owned)
        # None means unresolved holes. Never drill guessed manufacturer holes.
        if comp["holes"]:
            raise NotImplementedError("Add manufacturer hole mapping with provenance before use")
        parts.append(Part(comp["id"], shape, comp["color"], "electronic", comp["detail_status"], comp["bom"]))

    # Removable battery tray. Pouch remains a nominal candidate, with no clamping pressure implied.
    tray = rounded_xy(m["tray_outer"], m["tray_corner"], m["tray_center"])
    void_center = [*m["tray_center"][:2], m["tray_center"][2] + m["tray_wall"]]
    void = rounded_xy(m["tray_void"], m["tray_void_corner"], void_center)
    tray = tray.cut(void)
    port_cut = box(m["usb_aperture"], m["usb_aperture_center"])
    # Expanded internal port space, independently parameterized after layout review.
    if "usb_tray_cut" in m:
        tray = tray.cut(box(m["usb_tray_cut"], m["usb_tray_cut_center"]))
        tray = tray.fuse(box(m["usb_battery_divider"], m["usb_battery_divider_center"]))
    lead = next(k for k in cfg["wire_corridors"] if k["id"] == "battery_harness")
    tray = tray.cut(box(lead["size"], lead["center"]))
    parts.append(Part("battery_tray", tray.clean(), "#c9b1db", "printable", "2 mm assumed wall; no abuse/fire/thermal qualification"))

    lid = rounded_xy(m["lid_size"], m["lid_corner"], m["lid_center"])
    lid = lid.cut(box(lead["size"], lead["center"]))
    parts.append(Part("battery_lid", lid.clean(), "#dfcce8", "printable", "separates battery and electronics; retention not released"))

    base = rounded_xy(m["bottom_size"], m["bottom_corner"], m["bottom_center"]).cut(port_cut)
    for x, y in m["base_screw_xy"]:
        base = base.cut(cylinder(m["screw_clearance_diameter"] / 2, m["bottom_size"][2] + 2, [x, y, m["bottom_center"][2]]))
    parts.append(Part("bottom_cover", base.clean(), "#e2d7b7", "printable", m["fastener_note"]))

    deck = rounded_xy(m["frame_size"], m["frame_corner"], m["frame_center"])
    deck = deck.cut(box(m["frame_board_slot"], m["frame_board_slot_center"]))
    deck = deck.cut(box(lead["size"], lead["center"]))
    if "frame_harness_cut" in m:
        deck = deck.cut(box(m["frame_harness_cut"], m["frame_harness_cut_center"]))
    # Vent slots are geometric openings; no airflow rate is implied.
    for y in m["vent_slot_y"]:
        for x in m["vent_slot_x"]:
            deck = deck.cut(rounded_xy([*m["vent_slot_size"], m["frame_size"][2] + 2],
                                      m["vent_slot_size"][1] / 2 - 0.05, [x, y, m["frame_center"][2]]))
    z0, z1 = m["post_z_range"]
    for x, y in m["post_centers"]:
        deck = deck.fuse(cylinder(m["post_radius"], z1 - z0, [x, y, (z0 + z1) / 2]))
    parts.append(Part("frame", deck.clean(), "#d8d3bb", "printable", "concept deck and uprights; adjustable board retention still pending"))

    br = rounded_xz(m["screen_bracket_outer"], m["screen_bracket_corner"], m["screen_bracket_center"])
    br = br.cut(rounded_xz(m["screen_bracket_inner"], m["screen_bracket_inner_corner"], m["screen_bracket_center"]))
    parts.append(Part("screen_bracket", br.clean(), "#d8d3bb", "printable", m["screen_retention"]))

    cradle = box(m["servo_cradle_outer"], m["servo_cradle_center"])
    cradle = cradle.cut(box(m["servo_cradle_inner"], m["servo_cradle_center"]))
    # Actual servo tabs have unknown outlines: remove their whole reserved region from the cradle.
    servo = next(c for c in cfg["components"] if c["id"] == "servo")
    tabs = next(f for f in servo["primitives"] if f["id"] == "tabs")
    if "servo_tab_relief" in m:
        c = [servo["position"][i] + tabs["center"][i] for i in range(3)]
        cradle = cradle.cut(box(m["servo_tab_relief"], c))
    parts.append(Part("servo_cradle", cradle.clean(), "#c6c9ad", "printable", "clamp concept; tab fasteners, bottom attachment and reaction loads unresolved"))

    ring = cylinder(m["speaker_ring_outer_radius"], m["speaker_ring_depth"], m["speaker_ring_center"], "X")
    ring = ring.cut(cylinder(m["speaker_ring_inner_radius"], m["speaker_ring_depth"] + 2, m["speaker_ring_center"], "X"))
    parts.append(Part("speaker_retainer", ring.clean(), "#d8d3bb", "printable", "speaker rim retention concept, no acoustic enclosure qualification"))

    mask = rounded_xz(b["mask_size"], b["mask_corner"], b["mask_center"])
    mask = mask.cut(rounded_xz(b["window_size"], b["window_corner"], b["mask_center"]))
    parts.append(Part("mask_bezel", mask.clean(), "#17161d", "printable", "black surround only; optical cover, fixation and fur seam unresolved"))

    if "usb_bezel_outer" in m:
        usb_bezel = rounded_xy(m["usb_bezel_outer"], m["usb_bezel_corner"], m["usb_bezel_center"])
        usb_bezel = usb_bezel.cut(box(m["usb_bezel_cut"], m["usb_bezel_center"]))
        parts.append(Part("usb_bezel", usb_bezel.clean(), "#e2d7b7", "printable", "external bottom inlet collar; retention to soft cover and service lead unresolved"))

    # Dielectric and RF/wiring budgets are deliberately excluded from physical assembly STEP.
    cavity = ellipsoid([s - 2 * b["minimum_soft_layer"] for s in b["datum_size"]], b["center"])
    bay = rounded_xz(b["face_bay_size"], b["face_bay_corner"], b["face_bay_center"])
    cavity = cavity.fuse(bay).clean()
    virtual.append(Part("inner_cavity_with_face_bay", cavity, "#9cd6c4", "datum", b["note"]))
    virtual.append(Part("body_datum", ellipsoid(b["datum_size"], b["center"]), "#f3e8cc", "datum", b["note"]))
    virtual.append(Part("face_bay", bay, "#c8b3db", "allocation", "local filling cutout, appearance not approved"))
    virtual.append(Part("vent_channel", box(m["duct_size"], m["duct_center"]), "#67b8cd", "keepout", "continuous real inlet/outlet and mesh pressure drop still pending"))
    virtual.append(Part("usb_plug", box(m["usb_plug_keepout"], m["usb_plug_center"]), "#ce8150", "keepout", "plug shell and bend budget, actual cable unselected"))
    for k in cfg["wire_corridors"]:
        virtual.append(Part(k["id"], box(k["size"], k["center"]), "#67b8cd", "keepout", k["note"]))
    module = next(f for c in cfg["components"] if c["id"] == "mcu" for f in c["primitives"] if f["id"] == "wroom")
    mcu = next(c for c in cfg["components"] if c["id"] == "mcu")
    ant = cfg["antenna"]
    center = [mcu["position"][i] + module["center"][i] + ant["offset_from_module_center"][i] for i in range(3)]
    virtual.append(Part("antenna_clearance", box(ant["keepout_size"], center), "#e3bb52", "keepout", "S11 15 mm recommended all directions; own board excluded; RF testing remains mandatory"))
    return parts, details, virtual


def bbox(s):
    b = s.BoundingBox()
    return {"min": [b.xmin, b.ymin, b.zmin], "max": [b.xmax, b.ymax, b.zmax],
            "size": [b.xlen, b.ylen, b.zlen]}


def bbox_overlap(a, b):
    aa, bb = bbox(a), bbox(b)
    return all(aa["max"][i] > bb["min"][i] and bb["max"][i] > aa["min"][i] for i in range(3))


def intersection_volume(a, b):
    if not bbox_overlap(a, b):
        return 0.0
    return abs(a.intersect(b).Volume())


def tail_shape(cfg, angle):
    m = cfg["motion"]
    p = m["pivot"]
    a = math.radians(angle)
    # Rigid linkage is an assumed mechanical proposal. It is not SG90 vendor geometry.
    tip = [p[0] - m["lever_length"] * math.sin(a), m["link_rear_y"],
           p[2] - m["lever_length"] * math.cos(a)]
    rod = cylinder(m["lever_radius"], m["lever_length"],
                   [p[0], m["link_rear_y"], p[2] - m["lever_length"] / 2])
    rod = rod.rotate((p[0], m["link_rear_y"], p[2]), (p[0], m["link_rear_y"] + 1, p[2]), angle)
    puff = cq.Workplane("XY").sphere(cfg["body"]["tail_puff_radius"]).val().translate(tuple(tip))
    return rod.fuse(puff), tip


def checks(cfg, parts, virtual):
    tol = cfg["fit"]["overlap_volume_tolerance"]
    v = {p.name: p for p in virtual}
    physical = {p.name: p for p in parts}
    overlaps, near = [], []
    for i, a in enumerate(parts):
        for b in parts[i + 1:]:
            vol = intersection_volume(a.shape, b.shape)
            if vol > tol:
                overlaps.append({"a": a.name, "b": b.name, "volume_mm3": round(vol, 4)})
            else:
                d = a.shape.distance(b.shape)
                if d < cfg["fit"]["near_pair_threshold"]:
                    near.append({"a": a.name, "b": b.name, "distance_mm": round(d, 4)})
    outside = []
    for p in parts:
        if p.name in ("mask_bezel", "usb", "usb_bezel"):
            continue
        vol = abs(p.shape.cut(v["inner_cavity_with_face_bay"].shape).Volume())
        if vol > tol:
            outside.append({"part": p.name, "outside_volume_mm3": round(vol, 3)})
    forbidden = []
    for p in parts:
        if p.role == "electronic" and p.name != "mcu":
            vol = intersection_volume(p.shape, v["antenna_clearance"].shape)
            if vol > tol:
                forbidden.append({"part": p.name, "intersection_mm3": round(vol, 3)})
    ko = []
    for k in cfg["wire_corridors"]:
        for p in parts:
            if p.name in k["allowed"]:
                continue
            vol = intersection_volume(p.shape, v[k["id"]].shape)
            if vol > tol:
                ko.append({"corridor": k["id"], "part": p.name, "intersection_mm3": round(vol, 3)})
    for name in ["vent_channel", "usb_plug"]:
        for p in parts:
            if name == "usb_plug" and p.name == "usb":
                continue
            vol = intersection_volume(p.shape, v[name].shape)
            if vol > tol:
                ko.append({"corridor": name, "part": p.name, "intersection_mm3": round(vol, 3)})
    motion = []
    for a in range(cfg["motion"]["command_angle_deg"][0], cfg["motion"]["command_angle_deg"][1] + 1,
                   cfg["motion"]["sample_step_deg"]):
        moving, tip = tail_shape(cfg, a)
        for p in parts:
            if p.name == "servo":
                continue
            vol = intersection_volume(moving, p.shape)
            if vol > tol:
                motion.append({"angle_deg": a, "part": p.name, "intersection_mm3": round(vol, 3)})
    # Straight downward battery removal with lid/frame retained and bottom cover removed.
    # Check a continuous prism over the entire path, not just sampled end points.
    bat = physical["battery"].shape
    bb = bbox(bat)
    dist = cfg["mechanical"]["battery_extraction_distance"]
    swept = box([bb["size"][0], bb["size"][1], bb["size"][2] + dist],
                [(bb["min"][0]+bb["max"][0])/2, (bb["min"][1]+bb["max"][1])/2,
                 (bb["min"][2]+bb["max"][2]-dist)/2])
    removal = []
    for p in parts:
        if p.name in ("battery", "bottom_cover"):
            continue
        vol = intersection_volume(swept, p.shape)
        if vol > tol:
            removal.append({"part": p.name, "intersection_mm3": round(vol, 3)})
    # Corrected service concept: unplug the exterior service lead; lower tray + cell
    # as a module after removing the core cover. Leave its upper lid in place.
    tray_bb = bbox(physical["battery_tray"].shape)
    module_swept = box([tray_bb["size"][0],tray_bb["size"][1],tray_bb["size"][2]+dist],
                       [(tray_bb["min"][0]+tray_bb["max"][0])/2,
                        (tray_bb["min"][1]+tray_bb["max"][1])/2,
                        (tray_bb["min"][2]+tray_bb["max"][2]-dist)/2])
    tray_removal=[]
    for p in parts:
        if p.name in ("battery","battery_tray","bottom_cover","usb","usb_bezel"):
            continue
        vol=intersection_volume(module_swept,p.shape)
        if vol>tol:
            tray_removal.append({"part":p.name,"intersection_mm3":round(vol,3)})
    dims = cfg["body"]["initial_core_box"]
    inner_r = [(s-2*cfg["body"]["minimum_soft_layer"])/2 for s in cfg["body"]["datum_size"]]
    initial_q = sum((dims[i]/2/inner_r[i])**2 for i in range(3))
    sensitivity = []
    for t in cfg["body"]["soft_layer_sensitivity"]:
        inner = ellipsoid([s - 2*t for s in cfg["body"]["datum_size"]], cfg["body"]["center"])
        # The face bay locally displaces fill in all sensitivity cases.
        inner = inner.fuse(v["face_bay"].shape)
        failures = []
        for p in parts:
            if p.name in ("mask_bezel", "usb", "usb_bezel"):
                continue
            vol = abs(p.shape.cut(inner).Volume())
            if vol > tol:
                failures.append({"part": p.name, "outside_mm3": round(vol, 2)})
        sensitivity.append({"soft_layer_mm": t, "outside": failures})
    invalid = [p.name for p in parts if not p.shape.isValid()]
    core_parts=[p for p in parts if p.name not in ("usb","usb_bezel")]
    core_bbox=bbox(cq.Compound.makeCompound([p.shape for p in core_parts]))
    target=cfg["body"]["initial_core_box"]
    target_violations=[{"axis":"XYZ"[i],"actual_mm":round(core_bbox["size"][i],3),"target_mm":target[i]}
                       for i in range(3) if core_bbox["size"][i]>target[i]+0.001]
    return {"revision":cfg["revision"], "status":"CONCEPT_CHECK_ONLY", "units":"mm",
            "config_sha256": hashlib.sha256(json.dumps(cfg,sort_keys=True).encode()).hexdigest(),
            "invalid_shapes":invalid, "physical_part_count":len(parts),
            "part_solids":{p.name:len(p.shape.Solids()) for p in parts},
            "static_overlaps":overlaps, "near_pairs_under_1mm":near,
            "outside_inner_cavity":outside, "antenna_conductive_intrusions":forbidden,
            "blocked_corridors":ko, "tail_sampled_collisions":motion,
            "tail_angles_checked":list(range(cfg["motion"]["command_angle_deg"][0],cfg["motion"]["command_angle_deg"][1]+1,cfg["motion"]["sample_step_deg"])),
            "battery_downward_extraction_blockers":removal,
            "tray_module_downward_extraction_blockers":tray_removal,
            "usb_external_face_recess_mm":bbox(physical["usb"].shape)["min"][2],
            "mounting_completion":"OPEN: board clamps, bracket-to-frame attachment, servo reaction path, lid/base locking, external inlet carrier and harness retention are not complete",
            "initial_full_rectangular_core_corner_q":initial_q,
            "actual_core_bbox_excluding_external_usb":core_bbox,
            "initial_core_target_violations":target_violations,
            "initial_full_rectangular_core_fits_ellipsoid":initial_q<=1,
            "soft_layer_sensitivity":sensitivity,
            "limitations":["Proxy dimensions and incomplete mounting features prevent production validation.",
                "Near pairs are not tolerance stack checks. Header positions and cable dimensions remain assumptions.",
                "RF check is conductive-object geometry only; dielectrics, body loading and throughput untested.",
                "Tail test is a discrete 1-degree rigid-link check; shaft, horn, soft tail and harness not validated.",
                "Battery extraction prism excludes disconnected leads and flexible textiles; real sequence requires unplugging and freeing the tray.",
                "No thermal/CFD/FEA, impact, fatigue, pinch force, battery abuse or electrical certification was performed."]}


def write_report(r, path):
    def bullets(items):
        return "\n".join("- `" + json.dumps(x,ensure_ascii=False) + "`" for x in items) if items else "- 本轮简化几何未检出。"
    path.write_text(f"""# P0.1 几何检查（计算生成）

状态：仅概念模型检查；不构成装配、RF、散热、电池或制造安全验证。

配置 SHA-256：`{r['config_sha256']}`。物理部件 {r['physical_part_count']} 组；无效形状 {len(r['invalid_shapes'])} 组。

## 静态实体交叠

{bullets(r['static_overlaps'])}

## 小于 1 mm 的接触/间隙

{bullets(r['near_pairs_under_1mm'])}

这些接触可能是设计配合，也可能缺少公差；没有自动豁免任何正体积交叠。

## 曲面内腔检查

{bullets(r['outside_inner_cavity'])}

原始 112×90×110 矩形包络放入当前椭球内腔，最小化最大角点归一化平方和 q={r['initial_full_rectangular_core_corner_q']:.3f}>1，不能把整个长方体当作可用空间。本轮改用圆角托盘、分散部件及局部屏幕空腔；不是对原图真实曲面的逆向测量。

含屏幕及面罩、排除独立外部USB入口的当前刚性机芯包围盒尺寸为 `{[round(x,3) for x in r['actual_core_bbox_excluding_external_usb']['size']]}` mm。相对初始最大包络的偏差：

{bullets(r['initial_core_target_violations'])}

因此即使本轮实体无交叠，也不能称为满足原始全部包络目标。后续应压缩屏幕/排针层叠或重新安排机芯深度；本轮没有擅自把初始目标改大后宣称通过。

## 天线导电物净空

{bullets(r['antenna_conductive_intrusions'])}

## 线材、通道及插头预留被占用

{bullets(r['blocked_corridors'])}

## 尾巴活动检查

按配置检查 {len(r['tail_angles_checked'])} 个角度；下列为离散碰撞，不是连续扫掠证明。

{bullets(r['tail_sampled_collisions'])}

## 电池向下抽出路径

仅移除底盖的连续矩形扫掠：

{bullets(r['battery_downward_extraction_blockers'])}

托盘底面会阻挡单独电池向下穿出，这是结构事实。调整后的候选步骤是断开外接入口的服务线、移除外部USB入口组件及机芯底盖，再将托盘和电池作为一组向下退出。该连续保守包络检查结果：

{bullets(r['tray_module_downward_extraction_blockers'])}

毛绒开口、接头脱离、托盘锁固和工具路径仍需设计，不能宣称完整可维护性已通过。外部 USB 占位件插合面相对身体底面凹入 {r['usb_external_face_recess_mm']:.2f} mm；底盖上的另一开孔是内部线束通孔，两者通过待设计的服务线连接。

## 固定与约束完整性

{r['mounting_completion']}

## 填充厚度敏感性

{bullets(r['soft_layer_sensitivity'])}

## 检查边界

{bullets(r['limitations'])}
""", encoding="utf-8")


def export(cfg, parts, details, virtual, out):
    out.mkdir(parents=True,exist_ok=True)
    (out/"parts_step").mkdir(exist_ok=True)
    (out/"print_concepts_stl").mkdir(exist_ok=True)
    assembly = cq.Assembly(name="Mochi_P01_CONCEPT_NOT_FOR_PRODUCTION")
    for p in parts:
        assembly.add(p.shape,name=p.name,color=color(p.color))
        cq.exporters.export(p.shape,str(out/"parts_step"/(p.name+".step")))
        if p.role=="printable":
            cq.exporters.export(p.shape,str(out/"print_concepts_stl"/(p.name+".stl")),
                                tolerance=cfg["fit"]["mesh_linear_tolerance"],angularTolerance=cfg["fit"]["mesh_angular_tolerance"])
    assembly.save(str(out/"mochi_assembly_P01.step"))
    # Review-only file includes translucent planning volumes, outside production BOM.
    review = cq.Assembly(name="Mochi_P01_REVIEW_VOLUMES")
    for p in parts:
        review.add(p.shape,name=p.name,color=color(p.color))
    for p in virtual:
        if p.name not in ("inner_cavity_with_face_bay",):
            review.add(p.shape,name=p.name,color=color(p.color,0.16))
    review.save(str(out/"mochi_review_volumes_P01.step"))
    meta = {"revision":cfg["revision"],"units":"mm","not_for_production":True,
            "components":[{"name":p.name,"role":p.role,"bom":p.bom,"color":p.color,"note":p.note,**bbox(p.shape)} for p in parts],
            "virtual_volumes":[{"name":p.name,"role":p.role,"note":p.note,**bbox(p.shape)} for p in virtual]}
    (out/"model_manifest.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2)+"\n")
    return assembly


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config",type=Path,default=ROOT/"config/design.json")
    parser.add_argument("--out",type=Path,default=ROOT/"output/cad")
    parser.add_argument("--report",type=Path,default=ROOT/"reports/geometry_check")
    parser.add_argument("--checks-only",action="store_true")
    args=parser.parse_args()
    cfg=json.loads(args.config.read_text())
    parts,details,virtual=build(cfg)
    report=checks(cfg,parts,virtual)
    args.report.parent.mkdir(parents=True,exist_ok=True)
    args.report.with_suffix(".json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n")
    write_report(report,args.report.with_suffix(".md"))
    if not args.checks_only:
        export(cfg,parts,details,virtual,args.out)
    print(json.dumps({"revision":cfg["revision"],"invalid":report["invalid_shapes"],
          "overlaps":len(report["static_overlaps"]),"outside_cavity":len(report["outside_inner_cavity"]),
          "blocked_corridors":len(report["blocked_corridors"]),"rf_intrusions":len(report["antenna_conductive_intrusions"])},ensure_ascii=False))
    if report["invalid_shapes"]:
        raise SystemExit(2)


if __name__=="__main__":
    main()
