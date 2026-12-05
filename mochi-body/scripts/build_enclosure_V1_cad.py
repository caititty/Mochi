#!/usr/bin/env python3
"""
Mochi Body 3D-Printable Mechanical Enclosure V1.0 (CadQuery 2.6.1 B-Rep Solid CAD)
Tailored 1-to-1 to the user's ordered Mochi_Carrier_V1 PCB (80 x 64 x 1.6 mm, 4x M2.5 @ 71 x 55 mm)
and exact Taobao desktop kit hardware:
  - DZQJ 2.4" SPI ILI9341 Red Screen (77 x 43 x 6.5 mm, active window 49 x 37 mm)
  - Mochi_Carrier_V1 PCB (80 x 64 mm, 4x M2.5 bosses at X=+-35.5, Z=56+-27.5)
  - DZQJ 2831 4ohm 3W Cavity Speaker (31 x 28 x 14.5 mm, bottom-firing acoustic grill)
  - DZQJ MG90S 180deg Metal-Gear Tail Servo (rear cradle + printable wagging tail knob)
  - 2x telesky TTP223 Capacitive Touch (head dome thin wall + chin pocket)
  - telesky INMP441 I2S Mic (front-lower acoustic pinhole)
  - Type-C 5V Breakout Board (rear-bottom service bay)

Exports:
  - 5 watertight 3D-printable STL files + consolidated ZIP (ready for JLCPCB 3D / Bambu Studio)
  - Full STEP engineering assembly & individual STEP parts
  - 0-collision clearance report JSON
  - High-res multi-angle engineering preview PNG + HTML review page
"""
from __future__ import annotations

import json
import math
import os
import zipfile
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Dict, List, Tuple

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl_mochi")

import cadquery as cq
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
plt.rcParams["font.sans-serif"] = ["PingFang SC", "Hiragino Sans GB", "Heiti TC", "STHeiti", "Arial Unicode MS", "DejaVu Sans"]
plt.rcParams["axes.unicode_minus"] = False
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "output/cad/enclosure_V1"
STL_DIR = OUT_DIR / "stl"
STEP_DIR = OUT_DIR / "step"
ARTIFACT_DIR = Path("/Users/kkie/.gemini/antigravity/brain/9e88f72b-a3c1-414f-ad6b-3ca638ef5338")

# Coordinate convention:
#   X = right (+), left (-)
#   Y = back (+), front (-)
#   Z = up (+), desk plane = 0.0
# Outer Mochi Daifuku Shell (plump circular-plan dome matching references/03_Exterior_and_Removable_Cover.png ~13x11cm):
RX = 65.0   # 130 mm diameter (exact circular top/bottom plan like original Mochi!)
RY = 65.0   # 130 mm diameter
RZ = 60.0   # 108 mm tall (Z = 0 .. 108)
CZ = 48.0   # Ellipsoid center Z (wider stable daifuku base!)
WALL = 2.6  # Sturdy 2.6 mm wall thickness for FDM PLA / SLA Resin

# Split planes:
Y_SPLIT = -18.0   # Front shell: Y <= -18, Rear shell: Y >= -18 (screen in front, PCB+servo in rear!)
Z_BASE = 8.0      # Bottom cover height: Z = 0 .. 8 mm (flat removable desk lid!)

# Exact Mochi_Carrier_V1 PCB mount (80 x 64 mm, 4x M2.5 at 71 x 55 mm!)
PCB_W = 80.0
PCB_H = 64.0
PCB_Y = -8.0      # PCB board center Y (solder side at -8.8, component side facing +Y back)
PCB_CZ = 52.0     # PCB Z center -> Z = 20 .. 84 mm
PCB_HOLE_DX = 35.5  # 71.0 / 2
PCB_HOLE_DZ = 27.5  # 55.0 / 2

# 2.4" DZQJ ILI9341 Screen (landscape, recessed behind curved black visor bezel)
SCR_Y = -33.0
SCR_CZ = 56.0
SCR_WIN_W = 50.0  # Active area 49.0 + 1.0 margin
SCR_WIN_H = 38.0  # Active area 36.7 + 1.3 margin
SCR_PCB_W = 78.0  # 77.0 + 1.0 clearance
SCR_PCB_H = 44.0  # 42.7 + 1.3 clearance

# MG90S Tail Servo
SERVO_Y = 30.0
SERVO_Z = 36.0


@dataclass
class ComponentBox:
    name: str
    cx: float
    cy: float
    cz: float
    dx: float
    dy: float
    dz: float
    color: str


def build_internal_envelope() -> List[ComponentBox]:
    """Exact bounding envelopes of all real hardware inside the shell for 0-collision verification."""
    return [
        ComponentBox("2.4寸红板屏 (ILI9341)", 0.0, SCR_Y, SCR_CZ, 77.0, 6.5, 42.7, "#d63838"),
        ComponentBox("Mochi_Carrier_V1 底板 (80x64)", 0.0, PCB_Y, PCB_CZ, PCB_W, 1.6, PCB_H, "#5b3a8c"),
        ComponentBox("ESP32-S3-N16R8 + 母排座", -4.5, PCB_Y + 8.5, PCB_CZ, 28.0, 15.0, 56.0, "#242a34"),
        ComponentBox("GY-521 MPU6050", 20.0, PCB_Y + 7.0, PCB_CZ + 13.0, 16.0, 12.0, 21.0, "#2b6cb0"),
        ComponentBox("MAX98357 功放", 21.0, PCB_Y + 8.0, PCB_CZ - 10.0, 19.0, 14.0, 18.0, "#805ad5"),
        ComponentBox("2831 腔体喇叭 (4Ω3W)", 0.0, -18.0, 10.5, 31.0, 28.0, 14.5, "#333942"),
        ComponentBox("MG90S 尾巴舵机", 0.0, SERVO_Y, SERVO_Z, 13.0, 23.0, 29.0, "#4a3f5c"),
        ComponentBox("TTP223 #1 摸头触摸", 0.0, -6.0, 99.0, 15.0, 11.0, 3.0, "#00a896"),
        ComponentBox("TTP223 #2 摸肚子触摸", 0.0, -38.0, 24.0, 15.0, 4.0, 11.0, "#00a896"),
        ComponentBox("INMP441 麦克风", 22.0, -35.0, 24.0, 14.0, 4.0, 14.0, "#e07a5f"),
        ComponentBox("Type-C 5V 取电小板", 0.0, 30.0, 9.0, 12.0, 11.0, 5.0, "#d4a017"),
    ]


def check_collisions(boxes: List[ComponentBox]) -> dict:
    """Verify 0 part-to-part collisions and 100% containment inside inner shell cavity."""
    collisions = []
    for i in range(len(boxes)):
        for j in range(i + 1, len(boxes)):
            a, b = boxes[i], boxes[j]
            # Skip intentionally plugged-in modules on Carrier PCB
            if "Mochi_Carrier_V1" in a.name and any(k in b.name for k in ("ESP32", "MPU6050", "MAX98357")):
                continue
            ox = (a.dx + b.dx) / 2.0 - abs(a.cx - b.cx)
            oy = (a.dy + b.dy) / 2.0 - abs(a.cy - b.cy)
            oz = (a.dz + b.dz) / 2.0 - abs(a.cz - b.cz)
            if ox > 0.1 and oy > 0.1 and oz > 0.1:
                collisions.append({"a": a.name, "b": b.name, "overlap_mm": [round(ox, 2), round(oy, 2), round(oz, 2)]})

    protrusions = []
    rx_in, ry_in, rz_in = RX - WALL, RY - WALL, RZ - WALL
    for b in boxes:
        max_r = 0.0
        for sx in (-0.5, 0.5):
            for sy in (-0.5, 0.5):
                for sz in (-0.5, 0.5):
                    px = b.cx + sx * b.dx
                    py = b.cy + sy * b.dy
                    pz = b.cz + sz * b.dz
                    if pz < 2.2:
                        protrusions.append({"part": b.name, "reason": f"below base Z={pz:.1f}"})
                    val = (px / rx_in) ** 2 + (py / ry_in) ** 2 + ((pz - CZ) / rz_in) ** 2
                    max_r = max(max_r, val)
        if max_r > 1.03:
            protrusions.append({"part": b.name, "ellipsoid_ratio": round(max_r, 3)})

    return {
        "outer_shell_mm": [RX * 2, RY * 2, CZ + RZ],
        "wall_mm": WALL,
        "pcb_mount_pitch_mm": [PCB_HOLE_DX * 2, PCB_HOLE_DZ * 2],
        "part_collisions": collisions,
        "shell_protrusions": protrusions,
        "status": "PASS" if (not collisions and not protrusions) else "CHECK",
    }


def make_ellipsoid(rx: float, ry: float, rz: float, cz: float) -> cq.Workplane:
    """Create a 100% analytic B-Rep oblate spheroid (circular plan rx==ry) by revolving a 2D ellipse arc."""
    ellip = (
        cq.Workplane("XZ")
        .ellipseArc(rx, rz, -90, 90, sense=1, startAtCurrent=False)
        .close()
        .revolve(360, (0, 0, 0), (0, 1, 0))
        .translate((0, 0, cz))
    )
    # Trim flat desk bottom at Z = 0
    cut_below = cq.Workplane("XY").box(rx * 3, ry * 3, 120.0).translate((0, 0, -60.0))
    return ellip.cut(cut_below)


def make_hollow_body() -> cq.Workplane:
    outer = make_ellipsoid(RX, RY, RZ, CZ)
    inner = make_ellipsoid(RX - WALL, RY - WALL, RZ - WALL, CZ)
    # Keep solid 2.6mm base floor by lifting inner cavity above Z = WALL
    inner_trim = cq.Workplane("XY").box(RX * 3, RY * 3, 20.0).translate((0, 0, -10.0 + WALL))
    inner = inner.cut(inner_trim)
    return outer.cut(inner)


def build_parts() -> Dict[str, cq.Workplane]:
    body = make_hollow_body()

    # Common split boxes
    front_half_box = cq.Workplane("XY").box(200, 100, 160).translate((0, Y_SPLIT - 50.0, 80.0))
    rear_half_box = cq.Workplane("XY").box(200, 120, 160).translate((0, Y_SPLIT + 60.0, 80.0))
    above_base_box = cq.Workplane("XY").box(200, 200, 150).translate((0, 0, Z_BASE + 75.0))
    base_slice_box = cq.Workplane("XY").box(200, 200, Z_BASE).translate((0, 0, Z_BASE / 2.0))

    # ------------------------------------------------------------------
    # 1. FRONT SHELL (01_mochi_front_shell)
    # ------------------------------------------------------------------
    front = body.intersect(front_half_box).intersect(above_base_box)

    # Cut front visor & 2.4" screen display window (rounded rectangle through front wall)
    visor_cut = (
        cq.Workplane("XZ")
        .center(0, SCR_CZ)
        .slot2D(SCR_WIN_W + 16.0, SCR_WIN_H + 8.0, 0)
        .extrude(40.0, both=True)
        .translate((0, -52.0, 0))
    )
    front = front.cut(visor_cut)

    # Cut INMP441 microphone acoustic pinhole (Ø 3.2 mm at front-lower right)
    mic_hole = (
        cq.Workplane("XZ")
        .center(22.0, 24.0)
        .circle(1.6)
        .extrude(40.0, both=True)
        .translate((0, -52.0, 0))
    )
    front = front.cut(mic_hole)

    # V1.1: Outer-surface recessed TTP223 #2 (Chin/Belly) pocket + 4mm wire pass-through hole
    chin_wire = (
        cq.Workplane("XZ")
        .center(0.0, 24.0)
        .circle(2.2)
        .extrude(40.0, both=True)
        .translate((0, -52.0, 0))
    )
    chin_recess = (
        cq.Workplane("XZ")
        .center(0.0, 24.0)
        .rect(16.0, 12.0)
        .extrude(2.2)
        .translate((0, -58.5, 0))
    )
    front = front.cut(chin_wire).cut(chin_recess)

    # V1.1: Front-shell plush-retention perimeter lip groove around visor opening (2.2 mm step)
    visor_groove = (
        cq.Workplane("XZ")
        .center(0, SCR_CZ)
        .slot2D(SCR_WIN_W + 21.5, SCR_WIN_H + 13.5, 0)
        .extrude(1.8)
        .translate((0, -59.0, 0))
    )
    front = front.cut(visor_groove)

    # Internal 2.4" screen side retention cradle rails (left & right vertical slots holding 77mm red PCB at Y=SCR_Y)
    for sx in (-1, 1):
        rail = (
            cq.Workplane("XY")
            .box(4.5, 10.0, SCR_PCB_H + 6.0)
            .translate((sx * (SCR_PCB_W / 2.0 + 2.2), SCR_Y, SCR_CZ))
        )
        # Keep strictly inside outer ellipsoid
        rail = rail.intersect(make_ellipsoid(RX - 0.8, RY - 0.8, RZ - 0.8, CZ))
        front = front.union(rail)

    # Bottom screen support ledge
    ledge = (
        cq.Workplane("XY")
        .box(56.0, 10.0, 3.2)
        .translate((0, SCR_Y - 2.0, SCR_CZ - SCR_PCB_H / 2.0 - 1.6))
        .intersect(make_ellipsoid(RX - 0.8, RY - 0.8, RZ - 0.8, CZ))
    )
    front = front.union(ledge)

    # 4x Front-to-Rear M2.5 mating screw flanges along split plane Y = Y_SPLIT
    mate_coords = [(-51.0, 32.0), (51.0, 32.0), (-44.0, 78.0), (44.0, 78.0)]
    for mx, mz in mate_coords:
        boss = (
            cq.Workplane("XZ")
            .center(mx, mz)
            .circle(4.2)
            .extrude(10.0)
            .translate((0, Y_SPLIT, 0))
            .intersect(make_ellipsoid(RX - 0.6, RY - 0.6, RZ - 0.6, CZ))
        )
        hole = (
            cq.Workplane("XZ")
            .center(mx, mz)
            .circle(1.35)  # M2.5 clearance/self-tap
            .extrude(12.0, both=True)
            .translate((0, Y_SPLIT - 5.0, 0))
        )
        front = front.union(boss).cut(hole)

    # ------------------------------------------------------------------
    # 2. REAR SHELL (02_mochi_rear_shell) with EXACT 71 x 55 mm M2.5 PCB Bosses!
    # ------------------------------------------------------------------
    rear = body.intersect(rear_half_box).intersect(above_base_box)

    # 4x Built-in M2.5 PCB Mounting Standoff Ribs bridging from rear shell wall forward to Y = PCB_Y + 0.8
    # Exact Mochi_Carrier_V1 hole centers: X = +-35.5 mm, Z = 56 +- 27.5 mm = {28.5, 83.5} mm!
    for sx in (-1, 1):
        for sz in (-1, 1):
            px = sx * PCB_HOLE_DX
            pz = PCB_CZ + sz * PCB_HOLE_DZ
            # Cylindrical standoff extending from Y = PCB_Y + 0.8 all the way back into the rear shell wall
            post = (
                cq.Workplane("XZ")
                .center(px, pz)
                .circle(3.8)
                .extrude(-55.0)  # extrude along +Y in XZ workplane? Verify sign: XZ normal is -Y, so -55 goes +Y!
                .translate((0, PCB_Y + 0.8, 0))
                .intersect(make_ellipsoid(RX - 0.8, RY - 0.8, RZ - 0.8, CZ))
            )
            bore = (
                cq.Workplane("XZ")
                .center(px, pz)
                .circle(1.20)  # M2.5 self-tapping pilot hole (2.4 mm dia for M2.5 screw/nylon standoff!)
                .extrude(18.0, both=True)
                .translate((0, PCB_Y + 6.0, 0))
            )
            rear = rear.union(post).cut(bore)

    # MG90S Tail Servo Cradle on rear inner wall (centered X=0, Y=SERVO_Y, Z=SERVO_Z)
    # Servo body 12.2 wide (X) x 22.8 deep (Y) x 28.5 tall (Z), shaft exits back (+Y) at Z = SERVO_Z + 5
    servo_wall_l = (
        cq.Workplane("XY")
        .box(3.5, 22.0, 26.0)
        .translate((-8.5, SERVO_Y + 6.0, SERVO_Z))
        .intersect(make_ellipsoid(RX - 0.8, RY - 0.8, RZ - 0.8, CZ))
    )
    servo_wall_r = (
        cq.Workplane("XY")
        .box(3.5, 22.0, 26.0)
        .translate((8.5, SERVO_Y + 6.0, SERVO_Z))
        .intersect(make_ellipsoid(RX - 0.8, RY - 0.8, RZ - 0.8, CZ))
    )
    servo_shelf = (
        cq.Workplane("XY")
        .box(22.0, 22.0, 3.5)
        .translate((0.0, SERVO_Y + 6.0, SERVO_Z - 14.5))
        .intersect(make_ellipsoid(RX - 0.8, RY - 0.8, RZ - 0.8, CZ))
    )
    rear = rear.union(servo_wall_l).union(servo_wall_r).union(servo_shelf)

    # Tail servo output shaft hole through rear outer wall (Ø 10 mm clearance for MG90S shaft hub)
    tail_hole = (
        cq.Workplane("XZ")
        .center(0.0, SERVO_Z + 4.0)
        .circle(5.5)
        .extrude(40.0, both=True)
        .translate((0, 50.0, 0))
    )
    rear = rear.cut(tail_hole)

    # Rear-bottom Type-C 5V cable entry slot (12 mm wide x 7 mm tall at Z = 8..15 mm)
    usbc_slot = (
        cq.Workplane("XZ")
        .center(0.0, 11.5)
        .slot2D(12.0, 6.5, 0)
        .extrude(40.0, both=True)
        .translate((0, 44.0, 0))
    )
    rear = rear.cut(usbc_slot)

    # V1.1: Outer-surface recessed TTP223 #1 (Top Head Dome) pocket + wire pass-through hole
    head_wire = (
        cq.Workplane("XY")
        .center(0.0, -4.0)
        .circle(2.2)
        .extrude(30.0)
        .translate((0, 0, 92.0))
    )
    head_recess = (
        cq.Workplane("XY")
        .center(0.0, -4.0)
        .rect(16.0, 12.0)
        .extrude(1.6)
        .translate((0, 0, 106.4))
    )
    rear = rear.cut(head_wire).cut(head_recess)

    # V1.1: 6 hidden top-rear chimney exhaust louver slots (tucked invisibly under the mint-green bow!)
    for ix in (-14.0, -7.0, 0.0, 7.0, 14.0):
        vent = (
            cq.Workplane("XY")
            .center(ix, 20.0)
            .slot2D(12.0, 2.2, 90)
            .extrude(30.0)
            .translate((0, 0, 88.0))
        )
        rear = rear.cut(vent)

    # V1.1: Left & right internal cable-routing tie posts (keep 8 wire harnesses out of chimney & servo arc!)
    for sx in (-1, 1):
        for tz in (36.0, 68.0):
            tie_post = (
                cq.Workplane("XY")
                .box(4.0, 8.0, 4.0)
                .translate((sx * 48.0, 10.0, tz))
                .intersect(make_ellipsoid(RX - 0.8, RY - 0.8, RZ - 0.8, CZ))
            )
            rear = rear.union(tie_post)

    # Matching 4x M2.5 mating flanges on rear shell along Y = Y_SPLIT
    for mx, mz in mate_coords:
        boss = (
            cq.Workplane("XZ")
            .center(mx, mz)
            .circle(4.2)
            .extrude(-10.0)
            .translate((0, Y_SPLIT, 0))
            .intersect(make_ellipsoid(RX - 0.6, RY - 0.6, RZ - 0.6, CZ))
        )
        hole = (
            cq.Workplane("XZ")
            .center(mx, mz)
            .circle(1.20)
            .extrude(12.0, both=True)
            .translate((0, Y_SPLIT + 5.0, 0))
        )
        rear = rear.union(boss).cut(hole)

    # ------------------------------------------------------------------
    # 3. BOTTOM COVER (03_mochi_bottom_cover) with Speaker Grill & Type-C Bay
    # ------------------------------------------------------------------
    base = body.intersect(base_slice_box)

    # Inner alignment lip rising 3.0 mm up into main shell
    lip_outer = make_ellipsoid(RX - WALL - 0.35, RY - WALL - 0.35, RZ - WALL - 0.35, CZ)
    lip_inner = make_ellipsoid(RX - WALL - 2.35, RY - WALL - 2.35, RZ - WALL - 2.35, CZ)
    lip_slice = cq.Workplane("XY").box(200, 200, 4.0).translate((0, 0, Z_BASE + 1.5))
    lip = lip_outer.cut(lip_inner).intersect(lip_slice)
    base = base.union(lip)

    # Circular acoustic grill holes right under 2831 4ohm 3W speaker (centered X=0, Y=-18)
    grill_pts = [(0.0, -18.0)]
    for rad, cnt in ((5.5, 6), (10.5, 12)):
        for k in range(cnt):
            ang = 2 * math.pi * k / cnt
            grill_pts.append((rad * math.cos(ang), -18.0 + rad * math.sin(ang)))
    grill_cut = (
        cq.Workplane("XY")
        .pushPoints(grill_pts)
        .circle(1.4)
        .extrude(12.0, both=True)
    )
    base = base.cut(grill_cut)

    # 2831 speaker side retainer walls on top of bottom floor (31.6 x 28.6 mm inner pocket)
    spk_outer = cq.Workplane("XY").box(36.0, 33.0, 7.0).translate((0, -18.0, WALL + 3.5))
    spk_inner = cq.Workplane("XY").box(31.8, 28.8, 9.0).translate((0, -18.0, WALL + 4.0))
    base = base.union(spk_outer.cut(spk_inner))

    # Type-C 5V breakout board cradle near rear-bottom (X=0, Y=+30)
    usbc_cradle_out = cq.Workplane("XY").box(16.0, 14.0, 6.0).translate((0, 30.0, WALL + 3.0))
    usbc_cradle_in = cq.Workplane("XY").box(12.4, 15.0, 7.0).translate((0, 30.0, WALL + 3.5))
    base = base.union(usbc_cradle_out.cut(usbc_cradle_in))

    # V1.1: External SS-12D00 Power Slide Switch cradle & bottom toggle slot right beside Type-C (X=+18, Y=+26)
    sw_cradle_out = cq.Workplane("XY").box(13.0, 9.0, 6.5).translate((18.0, 26.0, WALL + 3.25))
    sw_cradle_in = cq.Workplane("XY").box(9.2, 5.2, 8.0).translate((18.0, 26.0, WALL + 4.0))
    sw_toggle_slot = cq.Workplane("XY").center(18.0, 26.0).slot2D(7.5, 3.0, 0).extrude(12.0, both=True)
    base = base.union(sw_cradle_out.cut(sw_cradle_in)).cut(sw_toggle_slot)

    # V1.1: 8 rear-half passive chimney intake air vents on bottom cover (isolated from front speaker grill!)
    for ang_deg in range(25, 160, 22):
        rad_a = math.radians(ang_deg)
        vx = 26.0 * math.cos(rad_a)
        vy = 10.0 + 18.0 * math.sin(rad_a)
        # Keep clear of Type-C (0, 30) and Switch (18, 26)
        if abs(vx) < 9.5 and vy > 20.0:
            continue
        if abs(vx - 18.0) < 8.5 and abs(vy - 26.0) < 7.0:
            continue
        intake = cq.Workplane("XY").center(vx, vy).slot2D(9.0, 2.2, ang_deg - 90).extrude(12.0, both=True)
        base = base.cut(intake)

    # V1.1: 4x 3.5mm raised rounded desk feet (lifts base 3.5mm for speaker bounce + cool air intake!)
    for fx, fy in ((-26.0, -24.0), (26.0, -24.0), (-26.0, 20.0), (26.0, 20.0)):
        foot = cq.Workplane("XY").center(fx, fy).circle(5.5).extrude(-3.5)
        base = base.union(foot)

    # V1.1: 2.0mm perimeter tuck groove around bottom cover edge for removable plush drawstring hem
    hem_ring = (
        cq.Workplane("XY")
        .circle(RX - 0.1)
        .circle(RX - 2.2)
        .extrude(2.2)
        .translate((0, 0, Z_BASE - 2.2))
    )
    base = base.cut(hem_ring)

    # 4x M2.5 base-to-shell mounting screw holes
    base_screw_pts = [(-32.0, -30.0), (32.0, -30.0), (-32.0, 26.0), (32.0, 26.0)]
    base_holes = (
        cq.Workplane("XY")
        .pushPoints(base_screw_pts)
        .circle(1.45)
        .extrude(12.0, both=True)
    )
    base = base.cut(base_holes)

    # ------------------------------------------------------------------
    # 4. PRINTABLE CUTE WAGGING TAIL KNOB (04_mochi_tail_knob)
    # ------------------------------------------------------------------
    # Plump sphere-egg pom-pom tail (Ø 28 mm) with flat rear horn pocket for MG90S single-arm horn
    tail = cq.Workplane("XY").sphere(14.0)
    # Slightly flatten the base where it meets the servo shaft and cut horn recess
    tail_flat = cq.Workplane("XY").box(40, 20, 40).translate((0, -18.0, 0))
    tail = tail.cut(tail_flat)
    horn_slot = (
        cq.Workplane("XZ")
        .center(0, 0)
        .slot2D(16.0, 4.8, 90)
        .extrude(6.0)
        .translate((0, -8.0, 0))
    )
    shaft_hole = cq.Workplane("XZ").center(0, 0).circle(2.6).extrude(12.0).translate((0, -8.0, 0))
    tail = tail.cut(horn_slot).cut(shaft_hole)
    # Position at rear of Mochi for assembly view
    tail_assembled = tail.translate((0.0, 64.0, SERVO_Z + 4.0))

    # ------------------------------------------------------------------
    # 5. SEPARATE BLACK VISOR BEZEL (05_mochi_visor_bezel) — Print in Black!
    # ------------------------------------------------------------------
    visor_outer = (
        cq.Workplane("XZ")
        .center(0, SCR_CZ)
        .slot2D(SCR_WIN_W + 20.0, SCR_WIN_H + 12.0, 0)
        .extrude(26.0)
        .translate((0, SCR_Y - 2.0, 0))
    )
    visor_window = (
        cq.Workplane("XZ")
        .center(0, SCR_CZ)
        .slot2D(SCR_WIN_W, SCR_WIN_H, 0)
        .extrude(40.0, both=True)
        .translate((0, SCR_Y - 12.0, 0))
    )
    visor = visor_outer.cut(visor_window).intersect(make_ellipsoid(RX + 1.0, RY + 1.0, RZ + 1.0, CZ))

    # ------------------------------------------------------------------
    # 6. DETACHABLE MAGNETIC WHEEL DOCK (06_mochi_wheel_dock) — V2.0 Desk Rover Base!
    #    - Outer diameter 134 mm, height 28 mm (sits at Z = -28 .. 0 below Mochi!)
    #    - Top cradling recess (Ø 124 mm x 4 mm) + 4x Ø 10x2 mm neodymium magnet pockets
    #    - 2x FS90R / MG90S 360deg continuous servo bays (X = +-34 mm) + wheel arches (Ø 32 mm silicone wheels)
    #    - Front & rear ball-caster pockets (Y = +-44 mm) + 2x front downward VL53L0X cliff-sensor windows
    #    - Center 4P pogo-pin / J_DOCK pass-through slot
    # ------------------------------------------------------------------
    dock_h = 28.0
    dock_r = 67.0
    dock = cq.Workplane("XY").circle(dock_r).extrude(dock_h)
    # Hollow underside cavity (leave 3.0 mm top deck & 3.5 mm outer rim)
    dock_cav = cq.Workplane("XY").circle(dock_r - 3.5).extrude(dock_h - 3.5)
    dock = dock.cut(dock_cav)
    # Top shallow bowl rim (Ø 124 mm x 3.5 mm deep) to cradle Mochi's circular base cleanly
    cradle_ring = (
        cq.Workplane("XY")
        .circle(dock_r)
        .circle(62.5)
        .extrude(4.5)
        .translate((0, 0, dock_h))
    )
    dock = dock.union(cradle_ring)
    # 4x Ø 10.2 x 2.2 mm magnet pockets on top deck for automatic snap-alignment
    mag_pts = [(-30.0, -30.0), (30.0, -30.0), (-30.0, 30.0), (30.0, 30.0)]
    dock = dock.cut(
        cq.Workplane("XY").pushPoints(mag_pts).circle(5.1).extrude(2.2).translate((0, 0, dock_h - 2.2))
    )
    # Left & right wheel well cutouts (Ø 34 mm clearance for Ø 32 mm silicone wheels at X = +-55 mm)
    for sx in (-1, 1):
        w_cut = cq.Workplane("XY").box(16.0, 38.0, 26.0).translate((sx * 58.0, 0.0, 12.0))
        dock = dock.cut(w_cut)
        # Internal servo mounting ribs for FS90R / MG90S 360deg continuous servo
        s_rib = cq.Workplane("XY").box(24.0, 16.0, 14.0).translate((sx * 36.0, 0.0, dock_h - 10.5))
        s_bay = cq.Workplane("XY").box(23.2, 12.4, 15.0).translate((sx * 36.0, 0.0, dock_h - 11.5))
        dock = dock.union(s_rib.cut(s_bay))
    # Front & rear mini ball-caster mounting bosses (Y = +-46 mm)
    for sy in (-1, 1):
        c_boss = cq.Workplane("XY").center(0.0, sy * 46.0).circle(9.0).extrude(14.0).translate((0, 0, dock_h - 17.5))
        c_hole = cq.Workplane("XY").center(0.0, sy * 46.0).circle(5.5).extrude(16.0).translate((0, 0, dock_h - 18.5))
        dock = dock.union(c_boss).cut(c_hole)
    # 2x Front cliff-sensor (VL53L0X) downward windows (X = +-26, Y = -46) + center 4P J_DOCK cable/pogo slot
    dock = dock.cut(
        cq.Workplane("XY").pushPoints([(-26.0, -46.0), (26.0, -46.0)]).rect(11.0, 8.0).extrude(40.0, both=True)
    )
    dock = dock.cut(
        cq.Workplane("XY").center(0.0, 0.0).slot2D(22.0, 12.0, 0).extrude(40.0, both=True)
    )
    dock_assembled = dock.translate((0, 0, -dock_h - 2.0))

    return {
        "01_mochi_front_shell": front,
        "02_mochi_rear_shell": rear,
        "03_mochi_bottom_cover": base,
        "04_mochi_tail_knob": tail,
        "04_mochi_tail_assembled": tail_assembled,
        "05_mochi_visor_bezel": visor,
        "06_mochi_wheel_dock": dock,
        "06_mochi_wheel_dock_assembled": dock_assembled,
    }


def render_preview_png(boxes: List[ComponentBox], report: dict, out_png: Path):
    """Render clean 4-view engineering cutaway & exploded diagram showing exact PCB + real parts fit."""
    fig = plt.figure(figsize=(15.5, 9.2), dpi=160, facecolor="#f7f2ea")
    fig.suptitle(
        f"Mochi 3D打印分体外壳架构 V1.0（{RX*2:.0f}×{RY*2:.0f}×{CZ+RZ:.0f} mm · 精确适配 80×64 mm 底板 & 全部实件 · 碰撞: {len(report['part_collisions'])}）",
        fontsize=13.5, fontweight="bold", color="#2d1f47", y=0.97,
    )

    views = [
        ("主视图 (前视透视 · 2.4寸屏/麦克风/下巴触摸)", 10, -90, False),
        ("右视剖面 (清晰看到 80×64 底板 / 舵机 / 喇叭分层)", 8, 0, False),
        ("后视45° (M2.5底板柱 / MG90S尾巴 / Type-C供电口)", 22, 50, False),
        ("3D 分体爆炸装配图 (5件套全免胶 M2.5 螺丝锁紧)", 20, -55, True),
    ]

    # Ellipsoid shell wireframe mesh
    u = np.linspace(0, 2 * np.pi, 36)
    v = np.linspace(0, np.pi, 20)
    ex = RX * np.outer(np.cos(u), np.sin(v))
    ey = RY * np.outer(np.sin(u), np.sin(v))
    ez = np.maximum(0.0, CZ + RZ * np.outer(np.ones_like(u), np.cos(v)))

    def draw_box(ax, cx, cy, cz, dx, dy, dz, color, alpha=0.88):
        x0, x1 = cx - dx / 2, cx + dx / 2
        y0, y1 = cy - dy / 2, cy + dy / 2
        z0, z1 = cz - dz / 2, cz + dz / 2
        verts = [
            [(x0, y0, z0), (x1, y0, z0), (x1, y1, z0), (x0, y1, z0)],
            [(x0, y0, z1), (x1, y0, z1), (x1, y1, z1), (x0, y1, z1)],
            [(x0, y0, z0), (x1, y0, z0), (x1, y0, z1), (x0, y0, z1)],
            [(x0, y1, z0), (x1, y1, z0), (x1, y1, z1), (x0, y1, z1)],
            [(x0, y0, z0), (x0, y1, z0), (x0, y1, z1), (x0, y0, z1)],
            [(x1, y0, z0), (x1, y1, z0), (x1, y1, z1), (x1, y0, z1)],
        ]
        ax.add_collection3d(Poly3DCollection(verts, facecolors=color, edgecolors="#1c1528", linewidths=0.45, alpha=alpha))

    for idx, (title, elev, azim, explode) in enumerate(views, 1):
        ax = fig.add_subplot(2, 2, idx, projection="3d", facecolor="#fbf8f2")
        ax.set_title(title, fontsize=10.5, color="#3a285c", pad=6)

        if not explode:
            ax.plot_surface(ex, ey, ez, color="#efe4d4", alpha=0.22, edgecolor="#cbb9a1", linewidth=0.25)
        else:
            # Show front shell shifted -Y, rear shell shifted +Y, bottom shifted -Z
            mask_f = ey <= Y_SPLIT
            ex_f = np.where(mask_f, ex, np.nan)
            ey_f = np.where(mask_f, ey - 28.0, np.nan)
            ax.plot_surface(ex_f, ey_f, ez, color="#f2e6d5", alpha=0.32, edgecolor="#c4b29a", linewidth=0.3)
            mask_r = ey >= Y_SPLIT
            ex_r = np.where(mask_r, ex, np.nan)
            ey_r = np.where(mask_r, ey + 28.0, np.nan)
            ax.plot_surface(ex_r, ey_r, ez, color="#e8dccb", alpha=0.32, edgecolor="#b8a58e", linewidth=0.3)

        # Draw internal real components
        for b in boxes:
            dy_off = 0.0
            dz_off = 0.0
            if explode:
                if b.cy < -30:
                    dy_off = -18.0
                elif b.cy > 20:
                    dy_off = 18.0
                elif b.cz < 18:
                    dz_off = -18.0
            draw_box(ax, b.cx, b.cy + dy_off, b.cz + dz_off, b.dx, b.dy, b.dz, b.color, alpha=0.90)

        # Draw tail pom-pom
        ty_off = 28.0 if explode else 0.0
        tu = np.linspace(0, 2 * np.pi, 18)
        tv = np.linspace(0, np.pi, 10)
        tx = 14.0 * np.outer(np.cos(tu), np.sin(tv))
        ty = (64.0 + ty_off) + 14.0 * np.outer(np.sin(tu), np.sin(tv))
        tz = (SERVO_Z + 4.0) + 14.0 * np.outer(np.ones_like(tu), np.cos(tv))
        ax.plot_surface(tx, ty, tz, color="#d8b896", alpha=0.85, edgecolor="none")

        # Draw 4x M2.5 PCB standoff lines (71 x 55 mm)
        for sx in (-1, 1):
            for sz in (-1, 1):
                ax.plot([sx * PCB_HOLE_DX, sx * PCB_HOLE_DX],
                        [PCB_Y, 44.0 + (24.0 if explode else 0.0)],
                        [PCB_CZ + sz * PCB_HOLE_DZ, PCB_CZ + sz * PCB_HOLE_DZ],
                        color="#ff9800", linewidth=1.6, linestyle="--")

        lim = 95 if explode else 76
        ax.set_xlim(-lim, lim)
        ax.set_ylim(-lim, lim)
        ax.set_zlim(-20 if explode else 0, 125)
        ax.view_init(elev=elev, azim=azim)
        ax.set_xlabel("X (左右 mm)", fontsize=8)
        ax.set_ylabel("Y (前后 mm)", fontsize=8)
        ax.set_zlabel("Z (高度 mm)", fontsize=8)
        ax.tick_params(labelsize=7)

    plt.tight_layout(rect=[0, 0, 1, 0.94])
    fig.savefig(out_png, dpi=160, facecolor="#f7f2ea")
    plt.close(fig)


def write_html_review(stl_info: List[dict], report: dict, out_html: Path):
    rows = "\n".join(
        f"<tr><td><code>{r['file']}</code></td><td>{r['desc']}</td><td>{r['color']}</td><td>{r['size_kb']} KB</td></tr>"
        for r in stl_info
    )
    html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"/>
<title>Mochi 3D 打印外壳架构 V1.0 — 嘉立创三维猴/拓竹切片包</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "PingFang SC", sans-serif; background:#faf5ec; color:#2b2338; max-width:1100px; margin:24px auto; padding:0 18px; }}
  h1 {{ color:#452c73; }}
  .badge {{ display:inline-block; background:#2e8b57; color:#fff; padding:4px 10px; border-radius:999px; font-size:13px; font-weight:600; }}
  .card {{ background:#fff; border:1px solid #e6dac8; border-radius:12px; padding:16px 20px; margin:16px 0; }}
  img {{ width:100%; border-radius:8px; border:1px solid #e0d4c2; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ border-bottom:1px solid #eee5d8; padding:7px 8px; text-align:left; }}
  th {{ background:#f5eee3; color:#3d2966; }}
</style></head><body>
<h1>Mochi 3D 打印分体外壳架构 V1.0（{RX*2:.0f} × {RY*2:.0f} × {CZ+RZ:.0f} mm）</h1>
<p><span class="badge">空间碰撞检测: {report['status']}（{len(report['part_collisions'])} 碰撞 / {len(report['shell_protrusions'])} 穿模）</span></p>
<div class="card">
  <h2>四视图透视 &amp; 爆炸结构图</h2>
  <img src="cad/enclosure_V1/mochi_enclosure_V1_preview.png" alt="Mochi Enclosure V1 Preview"/>
</div>
<div class="card">
  <h2>5 件套可打印 STL 清单（全免胶，直接用 M2.5 尼龙柱/螺丝锁紧）</h2>
  <table><thead><tr><th>STL 文件</th><th>功能说明</th><th>推荐颜色/材质</th><th>文件大小</th></tr></thead><tbody>
  {rows}
  </tbody></table>
  <p><b>嘉立创三维猴 3D 打印建议</b>：前壳/后壳/底盖/小尾巴选 <b>9600 哑光白树脂</b> 或 <b>PLA 奶白</b>，面罩框选 <b>黑色树脂/PLA</b>，全套 5 件约 ¥35–¥55！</p>
</div>
</body></html>"""
    out_html.write_text(html, encoding="utf-8")


def main():
    STL_DIR.mkdir(parents=True, exist_ok=True)
    STEP_DIR.mkdir(parents=True, exist_ok=True)

    boxes = build_internal_envelope()
    report = check_collisions(boxes)
    (OUT_DIR / "enclosure_V1_clearance.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Clearance Report:", json.dumps(report, ensure_ascii=False))

    parts = build_parts()
    printable_meta = [
        ("01_mochi_front_shell", "前壳：2.4寸红板屏滑槽、INMP441拾音孔、头顶/下巴触摸区、4×M2.5合壳柱", "奶白 / 9600白树脂"),
        ("02_mochi_rear_shell", "后壳：4×M2.5底板柱(71×55mm精准对孔)、MG90S舵机托架、Type-C后出口", "奶白 / 9600白树脂"),
        ("03_mochi_bottom_cover", "底盖：2831喇叭环形出音孔、喇叭限位框、Type-C取电板卡槽", "奶白 / 9600白树脂"),
        ("04_mochi_tail_knob", "萌系小尾巴：内嵌MG90S单臂舵盘槽，拧螺丝即可摇尾巴", "奶白 / 浅棕"),
        ("05_mochi_visor_bezel", "前脸黑面罩框：独立分色件，完美还原麻薯原版黑面罩紫眼", "哑光黑"),
        ("06_mochi_wheel_dock", "V2.0可拆磁吸滚轮底座：2×360°舵机轮拱+4×Ø10mm磁铁位+防跌落窗", "奶白 / 浅灰"),
    ]

    stl_info = []
    for key, desc, col in printable_meta:
        wp = parts[key]
        stl_p = STL_DIR / f"{key}.stl"
        step_p = STEP_DIR / f"{key}.step"
        cq.exporters.export(wp, str(stl_p), tolerance=0.05, angularTolerance=0.1)
        cq.exporters.export(wp, str(step_p))
        stl_info.append({
            "file": stl_p.name,
            "desc": desc,
            "color": col,
            "size_kb": round(stl_p.stat().st_size / 1024.0, 1),
        })
        print(f"Exported {stl_p.name} ({stl_p.stat().st_size} bytes)")

    # Export consolidated 3D-print ZIP (all 5 STLs ready to upload to JLCPCB 3D / 三维猴!)
    zip_path = OUT_DIR / "Mochi_Enclosure_V1_5Parts_STL.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for key, _, _ in printable_meta:
            p = STL_DIR / f"{key}.stl"
            zf.write(p, p.name)

    # Export combined assembly STEP
    assy = cq.Assembly(name="Mochi_Enclosure_V1")
    assy.add(parts["01_mochi_front_shell"], name="front_shell", color=cq.Color(0.95, 0.91, 0.85, 1.0))
    assy.add(parts["02_mochi_rear_shell"], name="rear_shell", color=cq.Color(0.92, 0.88, 0.82, 1.0))
    assy.add(parts["03_mochi_bottom_cover"], name="bottom_cover", color=cq.Color(0.90, 0.85, 0.78, 1.0))
    assy.add(parts["04_mochi_tail_assembled"], name="tail_knob", color=cq.Color(0.86, 0.75, 0.62, 1.0))
    assy.add(parts["05_mochi_visor_bezel"], name="visor_bezel", color=cq.Color(0.12, 0.10, 0.16, 1.0))
    assy.add(parts["06_mochi_wheel_dock_assembled"], name="wheel_dock", color=cq.Color(0.84, 0.80, 0.75, 1.0))
    assy_step = OUT_DIR / "Mochi_Enclosure_V1_Assembly.step"
    assy.save(str(assy_step))

    png_path = OUT_DIR / "mochi_enclosure_V1_preview.png"
    render_preview_png(boxes, report, png_path)
    (ARTIFACT_DIR / "mochi_enclosure_V1_preview.png").write_bytes(png_path.read_bytes())

    html_path = ROOT / "output/MOCHI_ENCLOSURE_V1_REVIEW.html"
    write_html_review(stl_info, report, html_path)
    print(f"STL ZIP: {zip_path} ({zip_path.stat().st_size} bytes)")
    print(f"Assembly STEP: {assy_step} ({assy_step.stat().st_size} bytes)")
    print(f"Review HTML: {html_path}")


if __name__ == "__main__":
    main()
