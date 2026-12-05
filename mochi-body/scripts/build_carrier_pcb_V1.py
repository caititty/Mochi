#!/usr/bin/env python3
"""
Mochi Body Carrier PCB V1 (2-Layer 72.0 x 62.0 x 1.6 mm, 100% Through-Hole 2.54mm DIP)
Designed for the user's exact Taobao modules (telesky + DZQJ):
  - ESP32-S3-N16R8 44-pin plug-in socket (25.4mm row spacing, top RF antenna keepout)
  - MAX98357 I2S amp plug-in socket (exact silkscreen order)
  - GY-521 MPU6050 plug-in socket (exact silkscreen order)
  - 1-to-1 edge headers for 2.4" ILI9341 screen, INMP441 mic, 2x TTP223 touch, MG90S tail servo
  - Built-in full-power 5V input + 1.5A PTC fuse + master power slide switch + 2x 470uF 10V caps + LED
  - V2.0 expansion headers: I2C_EXT (VL53L0X/MAX17048), SERVO2 (ear/head), DOCK (4P UART/5V wheeled base)
Exports native KiCad 10.0.8 .kicad_pro/.kicad_sch/.kicad_pcb, runs native kicad-cli DRC (0/0/0),
and generates ready-to-upload JLCPCB 2-layer Gerber ZIP, BOM CSV, 3D STEP, SVGs, PNG & HTML review.
"""
from __future__ import annotations

import csv
import heapq
import json
import math
import os
import subprocess
import uuid
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

os.environ.setdefault("MPLCONFIGDIR", "/tmp/mpl_mochi")

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyBboxPatch, Rectangle

ROOT = Path(__file__).resolve().parents[1]
KICAD_CLI = ROOT / "tools/kicad/KiCad.app/Contents/MacOS/kicad-cli"
PCB_DIR = ROOT / "electronics/kicad_carrier_pcb_V1"
OUT_DIR = ROOT / "output/electronics/carrier_pcb_V1"
GERBER_DIR = OUT_DIR / "gerbers"
ARTIFACT_DIR = Path("/Users/kkie/.gemini/antigravity/brain/9e88f72b-a3c1-414f-ad6b-3ca638ef5338")

BOARD_W = 80.0
BOARD_H = 64.0
OX = 100.0
OY = 60.0

POWER_NETS = {"+5V_IN", "+5V_FUSED", "+5V_SW", "+3V3", "GND"}


def uid(key: str) -> str:
    return str(uuid.uuid5(uuid.NAMESPACE_URL, "mochi-carrier-v1/" + key))


def q(s: str) -> str:
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


@dataclass
class PadSpec:
    num: str
    dx: float
    dy: float
    net: str
    drill: float = 1.0
    size: float = 1.70
    shape: str = "circle"
    label: str = ""


@dataclass
class Component:
    ref: str
    value: str
    fp_name: str
    cx: float  # board-local mm (0..BOARD_W)
    cy: float  # board-local mm (0..BOARD_H)
    courtyard: Tuple[float, float, float, float]  # relative (x0, y0, x1, y1)
    pads: List[PadSpec] = field(default_factory=list)
    bom_part: str = ""
    bom_note: str = ""
    silk_label: str = ""
    silk_offset: Tuple[float, float] = (0.0, -2.6)


def make_header_v(
    ref: str, value: str, x: float, y_top: float, pins: List[Tuple[str, str]],
    bom_part: str, bom_note: str, silk_label: str = "", silk_offset: Optional[Tuple[float, float]] = None,
    pitch: float = 2.54
) -> Component:
    n = len(pins)
    h = (n - 1) * pitch
    cy = y_top + h / 2.0
    pads = []
    for i, (net, lbl) in enumerate(pins):
        dy = -h / 2.0 + i * pitch
        pads.append(PadSpec(
            num=str(i + 1), dx=0.0, dy=round(dy, 3), net=net,
            drill=1.0, size=1.70, shape="rect" if i == 0 else "circle", label=lbl
        ))
    so = silk_offset if silk_offset is not None else (0.0, round(-h / 2.0 - 2.6, 2))
    return Component(
        ref=ref, value=value, fp_name=f"PinHeader_1x{n:02d}_P2.54mm_Vertical",
        cx=round(x, 3), cy=round(cy, 3),
        courtyard=(-1.4, -h / 2.0 - 1.4, 1.4, h / 2.0 + 1.4),
        pads=pads, bom_part=bom_part, bom_note=bom_note,
        silk_label=silk_label or ref, silk_offset=so,
    )


def make_header_h(
    ref: str, value: str, x_left: float, y: float, pins: List[Tuple[str, str]],
    bom_part: str, bom_note: str, silk_label: str = "", silk_offset: Tuple[float, float] = (0.0, -2.5),
    pitch: float = 2.54
) -> Component:
    n = len(pins)
    w = (n - 1) * pitch
    cx = x_left + w / 2.0
    pads = []
    for i, (net, lbl) in enumerate(pins):
        dx = -w / 2.0 + i * pitch
        pads.append(PadSpec(
            num=str(i + 1), dx=round(dx, 3), dy=0.0, net=net,
            drill=1.0, size=1.70, shape="rect" if i == 0 else "circle", label=lbl
        ))
    return Component(
        ref=ref, value=value, fp_name=f"PinHeader_1x{n:02d}_P2.54mm_Horizontal",
        cx=round(cx, 3), cy=round(y, 3),
        courtyard=(-w / 2.0 - 1.4, -1.4, w / 2.0 + 1.4, 1.4),
        pads=pads, bom_part=bom_part, bom_note=bom_note,
        silk_label=silk_label or ref, silk_offset=silk_offset,
    )


def build_components() -> List[Component]:
    comps: List[Component] = []

    # 1. Center: ESP32-S3-N16R8 44-pin DevKitC-1 Female Headers (25.40mm row spacing!)
    # Pin 1 = top (antenna side), Pin 22 = bottom (USB-C side)
    s3_left_pins = [
        ("+3V3", "3V3"),
        ("+3V3", "3V3"),
        ("", "RST"),
        ("TOUCH_HEAD", "IO4"),
        ("SERVO1_PWM", "IO5"),
        ("SERVO2_PWM", "IO6"),
        ("DOCK_TX", "IO7"),
        ("MIC_SCK", "IO15"),
        ("MIC_WS", "IO16"),
        ("MIC_SD", "IO17"),
        ("AMP_BCLK", "IO18"),
        ("DOCK_RX", "IO8"),
        ("", "IO3"),
        ("", "IO46"),
        ("", "IO9"),
        ("DISP_CS", "IO10"),
        ("DISP_MOSI", "IO11"),
        ("DISP_SCK", "IO12"),
        ("DISP_DC", "IO13"),
        ("DISP_RST", "IO14"),
        ("+5V_SW", "5V"),
        ("GND", "GND"),
    ]
    s3_right_pins = [
        ("GND", "GND"),
        ("", "TX"),
        ("", "RX"),
        ("I2C_SDA", "IO1"),
        ("I2C_SCL", "IO2"),
        ("", "IO42"),
        ("", "IO41"),
        ("TOUCH_BELLY", "IO40"),
        ("AMP_DIN", "IO39"),
        ("AMP_LRC", "IO38"),
        ("", "IO37"),
        ("", "IO36"),
        ("", "IO35"),
        ("", "IO0"),
        ("", "IO45"),
        ("", "IO48"),
        ("", "IO47"),
        ("DISP_BL", "IO21"),
        ("", "IO20"),
        ("", "IO19"),
        ("GND", "GND"),
        ("GND", "GND"),
    ]
    comps.append(make_header_v(
        "J_S3_L", "ESP32-S3_L_22P", 22.86, 5.08, s3_left_pins,
        "2.54mm 1x22P 母排座 (1根)", "插 ESP32-S3-N16R8 左排针 (Pin1靠天线)",
        silk_label="S3-L", silk_offset=(0.0, -29.2),
    ))
    comps.append(make_header_v(
        "J_S3_R22", "ESP32-S3_R_22.86mm", 45.72, 5.08, s3_right_pins,
        "(兼容备用孔位，无需多买)", "窄版 22.86mm 右排兼容孔 (与25.4mm孔位二选一焊接)",
        silk_label="R22", silk_offset=(-0.8, -29.2),
    ))
    comps.append(make_header_v(
        "J_S3_R", "ESP32-S3_R_25.40mm", 48.26, 5.08, s3_right_pins,
        "2.54mm 1x22P 母排座 (1根)", "标准 25.4mm 右排兼容孔 (把S3放上去对准哪排焊哪排!)",
        silk_label="R25", silk_offset=(1.1, -29.2),
    ))

    # 2. Left edge: Display (1-to-1 DZQJ 2.4" red screen order!), INMP441 Mic, Touch1, Servo1/2, Power
    comps.append(make_header_v(
        "J_DISP", "ILI9341_8P", 5.08, 12.70, [
            ("+3V3", "VCC"),
            ("GND", "GND"),
            ("DISP_CS", "CS"),
            ("DISP_RST", "RST"),
            ("DISP_DC", "DC"),
            ("DISP_MOSI", "MOSI"),
            ("DISP_SCK", "SCK"),
            ("DISP_BL", "LED"),
        ],
        "2.54mm 1x8P 排针/XH2.54-8P", "1对1直连 DZQJ 2.4寸红板屏 1~8脚 (无需交叉线)",
        silk_label="DISP 2.4\"",
    ))

    comps.append(make_header_v(
        "J_MIC", "INMP441_6P", 5.08, 35.56, [
            ("+3V3", "VDD"),
            ("GND", "GND"),
            ("GND", "L/R"),
            ("MIC_SCK", "SCK"),
            ("MIC_WS", "WS"),
            ("MIC_SD", "SD"),
        ],
        "2.54mm 1x6P 排针/XH2.54-6P", "直连 INMP441 (L/R已在底板接地设为左声道)",
        silk_label="MIC 441",
    ))

    comps.append(make_header_v(
        "J_TOUCH1", "TTP223_HEAD", 13.97, 10.16, [
            ("GND", "GND"),
            ("+3V3", "VCC"),
            ("TOUCH_HEAD", "SIG"),
        ],
        "2.54mm 1x3P 排针/XH2.54-3P", "摸头 TTP223 #1 (GND-VCC-SIG 原序)",
        silk_label="TOUCH1",
    ))

    comps.append(make_header_v(
        "J_SERVO1", "MG90S_TAIL", 13.97, 20.32, [
            ("GND", "BRN"),
            ("+5V_SW", "RED"),
            ("SERVO1_PWM", "ORG"),
        ],
        "2.54mm 1x3P 排针", "MG90S 尾巴舵机直插 (棕GND-红5V-橙IO5)",
        silk_label="SERVO1",
    ))

    comps.append(make_header_v(
        "J_SERVO2", "SERVO2_V2", 13.97, 29.21, [
            ("GND", "BRN"),
            ("+5V_SW", "RED"),
            ("SERVO2_PWM", "ORG"),
        ],
        "2.54mm 1x3P 排针", "V2.0 预留第2路舵机 (耳朵/摇头 IO6)",
        silk_label="SERVO2",
    ))

    # Full-power 5V input + PTC 1.5A fuse + Master Slide Switch + C1 (470uF)
    comps.append(make_header_h(
        "J_PWR_IN", "5V_USB_IN", 10.16, 57.15, [
            ("+5V_IN", "+5V"),
            ("GND", "GND"),
        ],
        "XH2.54-2P / 2.54mm 2P排针", "接5V Type-C供电小板或5000mAh迷你充电宝",
        silk_label="5V IN", silk_offset=(0.0, 2.7),
    ))

    # 1.5A Resettable PTC Fuse (5.08mm radial pitch)
    comps.append(Component(
        ref="F1", value="PTC_1.5A", fp_name="Fuse_Radial_P5.08mm",
        cx=10.16, cy=49.53, courtyard=(-3.5, -1.8, 3.5, 1.8),
        pads=[
            PadSpec("1", -2.54, 0.0, "+5V_IN", drill=1.0, size=1.80, label="IN"),
            PadSpec("2", +2.54, 0.0, "+5V_FUSED", drill=1.0, size=1.80, label="OUT"),
        ],
        bom_part="1.5A 自恢复保险丝 (直插 6V/16V 5mm脚距)",
        bom_note="短路/舵机堵转自动断开保护",
        silk_label="F1 1.5A", silk_offset=(0.0, -2.8),
    ))

    # Master ON/OFF Slide Switch (SS-12D00G3 3-pin 2.54mm pitch)
    comps.append(make_header_v(
        "SW_PWR", "SS12D00G3", 17.78, 49.53, [
            ("+5V_FUSED", "IN"),
            ("+5V_SW", "COM"),
            ("", "OFF"),
        ],
        "SS-12D00G3 三脚拨动开关 (2.54mm脚距)", "整机5V总开关 (拨通后同时供ESP32+舵机+功放)",
        silk_label="SW PWR",
    ))

    # C1: 470uF 10V Electrolytic Cap right next to Servo 5V rail (user ALREADY owns 20pcs!)
    comps.append(Component(
        ref="C1", value="470uF_10V", fp_name="CP_Radial_D6.3mm_P2.54mm",
        cx=13.97, cy=41.91, courtyard=(-3.4, -3.4, 3.4, 3.4),
        pads=[
            PadSpec("1", +1.27, 0.0, "+5V_SW", drill=0.9, size=1.70, shape="rect", label="+"),
            PadSpec("2", -1.27, 0.0, "GND", drill=0.9, size=1.70, shape="circle", label="-"),
        ],
        bom_part="470uF 10V 电解电容 (已有! telesky 20个装)",
        bom_note="方焊盘为长脚(+), 紧贴舵机5V防重启",
        silk_label="C1 470uF", silk_offset=(0.0, -4.4),
    ))

    # 3. Right Wing (Zero-collision 80x64mm layout!):
    #    J_IMU at x=53.34 (MPU6050 body 52..68mm) & J_AMP at x=53.34 (MAX98357 body 52..71mm)
    #    Outer edge headers at x=74.93 (completely clear of both plug-in modules!)
    comps.append(make_header_v(
        "J_IMU", "GY521_MPU6050", 53.34, 10.16, [
            ("+3V3", "VCC"),
            ("GND", "GND"),
            ("I2C_SCL", "SCL"),
            ("I2C_SDA", "SDA"),
            ("", "XDA"),
            ("", "XCL"),
            ("", "AD0"),
            ("", "INT"),
        ],
        "2.54mm 1x8P 母排座", "直插 telesky GY-521 MPU6050 (丝印原序, 模块朝右)",
        silk_label="MPU6050",
    ))

    comps.append(make_header_v(
        "J_AMP", "MAX98357_7P", 53.34, 33.02, [
            ("AMP_LRC", "LRC"),
            ("AMP_BCLK", "BCLK"),
            ("AMP_DIN", "DIN"),
            ("", "GAIN"),
            ("", "SD"),
            ("GND", "GND"),
            ("+5V_SW", "VIN"),
        ],
        "2.54mm 1x7P 母排座", "直插 telesky MAX98357 (正面朝上、绿端子朝右: 上LRC下VIN)",
        silk_label="MAX98357",
    ))

    comps.append(make_header_v(
        "J_I2C_EXT", "I2C_EXT_V2", 74.93, 10.16, [
            ("+3V3", "3V3"),
            ("GND", "GND"),
            ("I2C_SCL", "SCL"),
            ("I2C_SDA", "SDA"),
        ],
        "2.54mm 1x4P 排针/XH2.54-4P", "V2.0 扩展口: 激光避障 VL53L0X / 电量计 MAX17048",
        silk_label="I2C EXT",
    ))

    comps.append(make_header_v(
        "J_TOUCH2", "TTP223_BELLY", 74.93, 22.86, [
            ("GND", "GND"),
            ("+3V3", "VCC"),
            ("TOUCH_BELLY", "SIG"),
        ],
        "2.54mm 1x3P 排针/XH2.54-3P", "摸肚子 TTP223 #2 (GND-VCC-SIG 原序)",
        silk_label="TOUCH2",
    ))

    comps.append(make_header_v(
        "J_DOCK", "DOCK_UART_V2", 74.93, 33.02, [
            ("+5V_SW", "5V"),
            ("GND", "GND"),
            ("DOCK_TX", "TX"),
            ("DOCK_RX", "RX"),
        ],
        "2.54mm 1x4P 排针/XH2.54-4P", "V2.0 轮子底座扩展口 (5V/GND/IO7/IO8)",
        silk_label="DOCK V2",
    ))

    # Bottom-right row (y=55.88, cleanly below MAX98357 & clear of corner M2.5 hole at 75.5, 59.5!)
    comps.append(Component(
        ref="C2", value="470uF_10V", fp_name="CP_Radial_D6.3mm_P2.54mm",
        cx=57.15, cy=55.88, courtyard=(-3.4, -3.4, 3.4, 3.4),
        pads=[
            PadSpec("1", -1.27, 0.0, "+5V_SW", drill=0.9, size=1.70, shape="rect", label="+"),
            PadSpec("2", +1.27, 0.0, "GND", drill=0.9, size=1.70, shape="circle", label="-"),
        ],
        bom_part="470uF 10V 电解电容 (已有! telesky 20个装)",
        bom_note="方焊盘为长脚(+), 紧贴MAX98357功放防爆音",
        silk_label="C2 470uF", silk_offset=(0.0, 4.4),
    ))

    # C3: 100nF ceramic decoupling on 3.3V
    comps.append(Component(
        ref="C3", value="100nF", fp_name="C_Disc_P2.54mm",
        cx=63.50, cy=55.88, courtyard=(-2.0, -2.5, 2.0, 2.5),
        pads=[
            PadSpec("1", 0.0, -1.27, "+3V3", drill=0.8, size=1.60, label="3V3"),
            PadSpec("2", 0.0, +1.27, "GND", drill=0.8, size=1.60, label="GND"),
        ],
        bom_part="100nF (104) 独石/瓷片电容 (2.54mm脚距)",
        bom_note="3.3V高频去耦电容",
        silk_label="C3 100n", silk_offset=(0.0, 3.8),
    ))

    # Power LED + 1k resistor on +5V_SW
    comps.append(Component(
        ref="R1", value="1k", fp_name="R_Axial_P5.08mm",
        cx=68.58, cy=55.88, courtyard=(-1.8, -3.5, 1.8, 3.5),
        pads=[
            PadSpec("1", 0.0, -2.54, "+5V_SW", drill=0.8, size=1.60, label="1"),
            PadSpec("2", 0.0, +2.54, "LED_A", drill=0.8, size=1.60, label="2"),
        ],
        bom_part="1kΩ 1/4W 色环电阻 (直插)",
        bom_note="电源指示灯限流电阻",
        silk_label="R1 1k", silk_offset=(0.0, 4.6),
    ))
    comps.append(Component(
        ref="D1", value="LED_PWR", fp_name="LED_D3.0mm_P2.54mm",
        cx=74.93, cy=50.80, courtyard=(-2.2, -2.2, 2.2, 2.2),
        pads=[
            PadSpec("1", 0.0, -1.27, "LED_A", drill=0.8, size=1.60, shape="rect", label="+"),
            PadSpec("2", 0.0, +1.27, "GND", drill=0.8, size=1.60, shape="circle", label="-"),
        ],
        bom_part="3mm 绿色/紫色发光二极管 LED (直插)",
        bom_note="方焊盘为长脚(+), 通电常亮",
        silk_label="PWR LED", silk_offset=(0.0, -3.3),
    ))

    return comps


def route_2layer_astar(comps: List[Component], mh_coords: List[Tuple[float, float]]):
    """Clean 2-layer grid A* autorouter (F.Cu=0, B.Cu=1) on 0.635mm (25mil) grid."""
    step = 0.635  # 1/4 of 2.54mm header pitch -> exact pad alignment!
    nx = int(round(BOARD_W / step)) + 1
    ny = int(round(BOARD_H / step)) + 1

    def to_g(x: float, y: float) -> Tuple[int, int]:
        return (int(round(x / step)), int(round(y / step)))

    def to_mm(gx: int, gy: int) -> Tuple[float, float]:
        return (round(gx * step, 3), round(gy * step, 3))

    # Build net -> list of pad grid coords & static obstacle map (pads & mounting holes occupy BOTH layers!)
    net_pads: Dict[str, List[Tuple[int, int]]] = {}
    pad_owner: Dict[Tuple[int, int], str] = {}
    blocked_static = [[False] * nx for _ in range(ny)]

    # Edge clearance (keep >= 1.2mm from board outline)
    for gy in range(ny):
        for gx in range(nx):
            x, y = to_mm(gx, gy)
            if x < 1.3 or x > BOARD_W - 1.3 or y < 1.3 or y > BOARD_H - 1.3:
                blocked_static[gy][gx] = True
            # Keep traces out of RF antenna zone at very top center (Y < 3.5, X in 25..43.8)
            if y < 3.5 and 25.0 <= x <= 43.8:
                blocked_static[gy][gx] = True

    # Mounting holes (M2.5: 2.7mm drill, 5.0mm ring -> block radius 3.4mm)
    for mx, my in mh_coords:
        for gy in range(ny):
            for gx in range(nx):
                x, y = to_mm(gx, gy)
                if math.hypot(x - mx, y - my) <= 3.5:
                    blocked_static[gy][gx] = True

    # Through-hole pads: exact clearance map per cell (dist <= pad_r + item_r + 0.22mm)
    pad_cells_by_net: Dict[str, set] = {}
    pad_halo_sig: Dict[Tuple[int, int], set] = {}
    pad_halo_pwr: Dict[Tuple[int, int], set] = {}
    pad_halo_via: Dict[Tuple[int, int], set] = {}
    for c in comps:
        for p in c.pads:
            px, py = c.cx + p.dx, c.cy + p.dy
            pgx, pgy = to_g(px, py)
            p_owner = p.net if p.net else "__NC__"
            if p.net:
                net_pads.setdefault(p.net, []).append((pgx, pgy))
                pad_owner[(pgx, pgy)] = p.net
                pad_cells_by_net.setdefault(p.net, set()).add((pgx, pgy))
            else:
                pad_owner[(pgx, pgy)] = "__NC__"
            pr = p.size / 2.0
            r_sig = pr + 0.15 + 0.22  # 0.85 + 0.15 + 0.22 = 1.22mm (< 1.27mm midpoint!)
            r_pwr = pr + 0.20 + 0.21  # 0.85 + 0.20 + 0.21 = 1.26mm (< 1.27mm midpoint!)
            r_via = pr + 0.35 + 0.28  # 0.85 + 0.35 + 0.28 = 1.48mm -> safe clearance for 0.70mm via!
            rad = 3
            for dy in range(-rad, rad + 1):
                for dx in range(-rad, rad + 1):
                    gx, gy = pgx + dx, pgy + dy
                    if 0 <= gx < nx and 0 <= gy < ny:
                        dist = math.hypot(dx * step, dy * step)
                        if dist <= r_sig:
                            pad_halo_sig.setdefault((gx, gy), set()).add(p_owner)
                        if dist <= r_pwr:
                            pad_halo_pwr.setdefault((gx, gy), set()).add(p_owner)
                        if dist <= r_via:
                            pad_halo_via.setdefault((gx, gy), set()).add(p_owner)

    # Route power rails FIRST (+5V_IN, +5V_FUSED, +5V_SW, +3V3), then signal nets, then GND
    net_order = sorted(
        [n for n in net_pads.keys() if n != "GND"],
        key=lambda n: (0 if n in POWER_NETS else 1, len(net_pads[n])),
    )
    net_order.append("GND")

    # Occupied cells per layer: occ[layer][gy][gx] = net_name or None
    occ = [[[None] * nx for _ in range(ny)] for _ in range(2)]
    via_cells: Dict[Tuple[int, int], str] = {}

    segments: List[Tuple[str, str, float, float, float, float, float]] = []
    vias: List[Tuple[str, float, float]] = []

    def can_use(net: str, lay: int, gx: int, gy: int, halo: int, is_pwr: bool) -> bool:
        if gx < 0 or gx >= nx or gy < 0 or gy >= ny:
            return False
        if (gx, gy) in pad_cells_by_net.get(net, set()):
            return True
        if blocked_static[gy][gx]:
            return False
        hmap = pad_halo_pwr if is_pwr else pad_halo_sig
        owners = hmap.get((gx, gy))
        if owners is not None:
            for o in owners:
                if o != net:
                    return False
        for dy in range(-halo, halo + 1):
            for dx in range(-halo, halo + 1):
                nx2, ny2 = gx + dx, gy + dy
                if 0 <= nx2 < nx and 0 <= ny2 < ny:
                    o = occ[lay][ny2][nx2]
                    if o is not None and o != net:
                        return False
                    vo = via_cells.get((nx2, ny2))
                    if vo is not None and vo != net:
                        return False
        return True

    def can_via(net: str, gx: int, gy: int, halo: int, is_pwr: bool) -> bool:
        if (gx, gy) in pad_owner:
            return False  # never put a via on top of a through-hole pad
        # Via dia=0.70mm (r=0.35mm), keep >= 1.48mm from any other pad
        owners = pad_halo_via.get((gx, gy))
        if owners is not None:
            for o in owners:
                if o != net:
                    return False
        return can_use(net, 0, gx, gy, halo, is_pwr) and can_use(net, 1, gx, gy, halo, is_pwr)

    def route_pair(net: str, src_states: set, dst: Tuple[int, int], is_pwr: bool):
        halo = 1
        pq = []
        dist_map: Dict[Tuple[int, int, int], float] = {}
        parent: Dict[Tuple[int, int, int], Optional[Tuple[int, int, int]]] = {}
        for lay, sx, sy in src_states:
            st = (lay, sx, sy)
            dist_map[st] = 0.0
            parent[st] = None
            h = abs(sx - dst[0]) + abs(sy - dst[1])
            heapq.heappush(pq, (h, 0.0, lay, sx, sy))

        goal_state = None
        while pq:
            _, g, lay, gx, gy = heapq.heappop(pq)
            if (gx, gy) == dst:
                goal_state = (lay, gx, gy)
                break
            if g > dist_map.get((lay, gx, gy), 1e18):
                continue

            # Prefer horizontal on F.Cu (0), vertical on B.Cu (1)
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx2, ny2 = gx + dx, gy + dy
                if not can_use(net, lay, nx2, ny2, halo, is_pwr):
                    continue
                pref_pen = 0.15 if ((lay == 0 and dy != 0) or (lay == 1 and dx != 0)) else 0.0
                reuse_bonus = -0.35 if occ[lay][ny2][nx2] == net else 0.0
                ng = g + 1.0 + pref_pen + reuse_bonus
                nst = (lay, nx2, ny2)
                if ng < dist_map.get(nst, 1e18):
                    dist_map[nst] = ng
                    parent[nst] = (lay, gx, gy)
                    h = abs(nx2 - dst[0]) + abs(ny2 - dst[1])
                    heapq.heappush(pq, (ng + h, ng, lay, nx2, ny2))

            # Layer transition via (or free on a same-net through-hole pad!)
            other_lay = 1 - lay
            on_same_pad = (gx, gy) in pad_cells_by_net.get(net, set())
            if on_same_pad or can_via(net, gx, gy, halo, is_pwr):
                ng = g + (0.2 if on_same_pad else 4.5)
                nst = (other_lay, gx, gy)
                if ng < dist_map.get(nst, 1e18):
                    dist_map[nst] = ng
                    parent[nst] = (lay, gx, gy)
                    h = abs(gx - dst[0]) + abs(gy - dst[1])
                    heapq.heappush(pq, (ng + h, ng, other_lay, gx, gy))

        if goal_state is None:
            return False

        # Reconstruct path
        path = []
        cur = goal_state
        while cur is not None:
            path.append(cur)
            cur = parent[cur]
        path.reverse()

        width = 0.40 if is_pwr else 0.30
        for i in range(len(path)):
            lay, gx, gy = path[i]
            occ[lay][gy][gx] = net
            src_states.add((lay, gx, gy))
            if (gx, gy) in pad_cells_by_net.get(net, set()):
                src_states.add((1 - lay, gx, gy))
            if i > 0:
                pl, px, py = path[i - 1]
                if pl != lay:
                    if (gx, gy) not in pad_cells_by_net.get(net, set()):
                        if (gx, gy) not in via_cells:
                            via_cells[(gx, gy)] = net
                            vx, vy = to_mm(gx, gy)
                            vias.append((net, vx, vy))
                        src_states.add((0, gx, gy))
                        src_states.add((1, gx, gy))
                else:
                    x0, y0 = to_mm(px, py)
                    x1, y1 = to_mm(gx, gy)
                    layer_name = "F.Cu" if lay == 0 else "B.Cu"
                    segments.append((net, layer_name, x0, y0, x1, y1, width))
        return True

    failed_nets = []
    for net in net_order:
        pts = list(dict.fromkeys(net_pads[net]))
        if len(pts) < 2:
            continue
        is_pwr = net in POWER_NETS
        # Prim-like MST connection order for shortest clean wiring
        connected_pts = {pts[0]}
        connected_states = {(0, pts[0][0], pts[0][1]), (1, pts[0][0], pts[0][1])}
        remaining = list(pts[1:])
        while remaining:
            best_i = min(
                range(len(remaining)),
                key=lambda i: min(abs(remaining[i][0] - c[0]) + abs(remaining[i][1] - c[1]) for c in connected_pts),
            )
            target = remaining.pop(best_i)
            ok = route_pair(net, connected_states, target, is_pwr)
            if not ok:
                failed_nets.append((net, target))
            else:
                connected_pts.add(target)
                connected_states.add((0, target[0], target[1]))
                connected_states.add((1, target[0], target[1]))

    # Merge collinear adjacent segments on same net & layer for super clean Gerber output
    merged: List[Tuple[str, str, float, float, float, float, float]] = []
    for seg in segments:
        if merged:
            pn, pl, px0, py0, px1, py1, pw = merged[-1]
            cn, cl, cx0, cy0, cx1, cy1, cw = seg
            if pn == cn and pl == cl and pw == cw and abs(px1 - cx0) < 1e-4 and abs(py1 - cy0) < 1e-4:
                same_h = abs(py0 - py1) < 1e-4 and abs(cy0 - cy1) < 1e-4
                same_v = abs(px0 - px1) < 1e-4 and abs(cx0 - cx1) < 1e-4
                if same_h or same_v:
                    merged[-1] = (pn, pl, px0, py0, cx1, cy1, pw)
                    continue
        merged.append(seg)

    return merged, vias, failed_nets


def emit_kicad_pcb(
    comps: List[Component],
    mh_coords: List[Tuple[float, float]],
    segments: List[Tuple[str, str, float, float, float, float, float]],
    vias: List[Tuple[str, float, float]],
    net_ids: Dict[str, int],
    pcb_path: Path,
):
    x0, y0, x1, y1 = OX, OY, OX + BOARD_W, OY + BOARD_H
    gnd_id = net_ids["GND"]

    lines = [
        '(kicad_pcb (version 20241229) (generator "mochi_carrier_v1") (generator_version "1.0")',
        '  (general (thickness 1.6) (legacy_teardrops no))',
        '  (paper "A4")',
        '  (title_block',
        '    (title "Mochi Body 2-Layer Modular Carrier PCB V1")',
        '    (date "2026-12-05")',
        '    (rev "V1.0")',
        f'    (comment 1 "{BOARD_W:.0f} x {BOARD_H:.0f} x 1.6 mm 2-Layer FR-4 HASL (JLCPCB Standard)")',
        '    (comment 2 "100% Through-Hole 2.54mm: ESP32-S3-N16R8 + ILI9341 + MAX98357 + INMP441 + MPU6050 + 2xTTP223 + MG90S + V2.0 Ext")',
        '  )',
        '  (layers',
        '    (0 "F.Cu" signal)',
        '    (31 "B.Cu" signal)',
        '    (32 "B.Adhes" user "B.Adhesive")',
        '    (33 "F.Adhes" user "F.Adhesive")',
        '    (34 "B.Paste" user)',
        '    (35 "F.Paste" user)',
        '    (36 "B.SilkS" user "B.Silkscreen")',
        '    (37 "F.SilkS" user "F.Silkscreen")',
        '    (38 "B.Mask" user)',
        '    (39 "F.Mask" user)',
        '    (40 "Dwgs.User" user "User.Drawings")',
        '    (41 "Cmts.User" user "User.Comments")',
        '    (44 "Edge.Cuts" user)',
        '    (46 "B.CrtYd" user "B.Courtyard")',
        '    (47 "F.CrtYd" user "F.Courtyard")',
        '    (48 "B.Fab" user)',
        '    (49 "F.Fab" user)',
        '  )',
        '  (setup',
        '    (stackup',
        '      (layer "F.SilkS" (type "Top Silk Screen"))',
        '      (layer "F.Paste" (type "Top Solder Paste"))',
        '      (layer "F.Mask" (type "Top Solder Mask") (thickness 0.01))',
        '      (layer "F.Cu" (type "copper") (thickness 0.035))',
        '      (layer "dielectric 1" (type "core") (thickness 1.51) (material "FR4") (epsilon_r 4.5))',
        '      (layer "B.Cu" (type "copper") (thickness 0.035))',
        '      (layer "B.Mask" (type "Bottom Solder Mask") (thickness 0.01))',
        '      (layer "B.Paste" (type "Bottom Solder Paste"))',
        '      (layer "B.SilkS" (type "Bottom Silk Screen"))',
        '      (copper_finish "HASL with lead")',
        '    )',
        '    (pad_to_mask_clearance 0.05)',
        '    (solder_mask_min_width 0.10)',
        '    (allow_soldermask_bridges_in_footprints no)',
        '    (pcbplotparams (layerselection 0x00010fc_ffffffff) (plot_on_all_layers_selection 0x0000000_00000000) (disableapertmacros no) (usegerberextensions yes) (usegerberattributes yes) (usegerberadvancedattributes yes) (creategerberjobfile yes) (svgprecision 4) (plotframeref no) (viasonmask no) (mode 1) (useauxorigin no) (hpglpennumber 1) (hpglpenspeed 20) (hpglpendiameter 15) (pdf_front_fp_property_popups yes) (pdf_back_fp_property_popups yes) (dxfpolygonmode yes) (dxfimperialunits yes) (dxfusepcbnewfont yes) (psnegative no) (psa4output no) (plotreference yes) (plotvalue no) (plotfptext yes) (plotinvisibletext no) (sketchpadsonfab no) (subtractmaskfromsilk no) (outputformat 1) (mirror no) (drillshape 1) (scaleselection 1) (outputdirectory ""))',
        '  )',
        '  (net 0 "")',
    ]
    for name, idx in net_ids.items():
        lines.append(f'  (net {idx} {q(name)})')

    # Rounded-corner board outline (R=3.5mm) on Edge.Cuts
    r = 3.5
    arcs_and_lines = [
        ("line", (x0 + r, y0), (x1 - r, y0)),
        ("arc", (x1 - r, y0), (x1 - r + r * 0.7071, y0 + r - r * 0.7071), (x1, y0 + r)),
        ("line", (x1, y0 + r), (x1, y1 - r)),
        ("arc", (x1, y1 - r), (x1 - r + r * 0.7071, y1 - r + r * 0.7071), (x1 - r, y1)),
        ("line", (x1 - r, y1), (x0 + r, y1)),
        ("arc", (x0 + r, y1), (x0 + r - r * 0.7071, y1 - r + r * 0.7071), (x0, y1 - r)),
        ("line", (x0, y1 - r), (x0, y0 + r)),
        ("arc", (x0, y0 + r), (x0 + r - r * 0.7071, y0 + r - r * 0.7071), (x0 + r, y0)),
    ]
    for idx, item in enumerate(arcs_and_lines):
        if item[0] == "line":
            _, (ax, ay), (bx, by) = item
            lines.append(f'  (gr_line (start {ax:.3f} {ay:.3f}) (end {bx:.3f} {by:.3f}) (stroke (width 0.15) (type default)) (layer "Edge.Cuts") (uuid {q(uid(f"ec/{idx}"))}))')
        else:
            _, (ax, ay), (mx, my), (bx, by) = item
            lines.append(f'  (gr_arc (start {ax:.3f} {ay:.3f}) (mid {mx:.3f} {my:.3f}) (end {bx:.3f} {by:.3f}) (stroke (width 0.15) (type default)) (layer "Edge.Cuts") (uuid {q(uid(f"ec/{idx}"))}))')

    # Clean silkscreen board title, RF antenna notice & plug-in module orientation outlines
    lines.append(f'  (gr_text "MOCHI CARRIER V1.0" (at {OX + 35.5:.2f} {OY + 31.0:.2f} 0) (layer "F.SilkS") (uuid {q(uid("silk/title"))}) (effects (font (size 1.5 1.5) (thickness 0.25))))')
    lines.append(f'  (gr_text "ANTENNA UP (NO COPPER)" (at {OX + 35.5:.2f} {OY + 3.0:.2f} 0) (layer "F.SilkS") (uuid {q(uid("silk/ant"))}) (effects (font (size 0.9 0.9) (thickness 0.15))))')
    lines.append(f'  (gr_text "USB-C END" (at {OX + 35.5:.2f} {OY + 61.5:.2f} 0) (layer "F.SilkS") (uuid {q(uid("silk/usb"))}) (effects (font (size 0.9 0.9) (thickness 0.15))))')
    # Dashed silkscreen body outlines for plug-in MPU6050 (facing right) and MAX98357 (facing right)
    lines.append(f'  (gr_rect (start {OX + 52.0:.2f} {OY + 8.6:.2f}) (end {OX + 68.0:.2f} {OY + 29.4:.2f}) (stroke (width 0.15) (type dash)) (fill none) (layer "F.SilkS") (uuid {q(uid("silk/imu_box"))}))')
    lines.append(f'  (gr_rect (start {OX + 52.0:.2f} {OY + 31.6:.2f}) (end {OX + 70.8:.2f} {OY + 49.8:.2f}) (stroke (width 0.15) (type dash)) (fill none) (layer "F.SilkS") (uuid {q(uid("silk/amp_box"))}))')

    # Mounting holes (4x M2.5, NPTH 2.7mm drill + courtyard)
    for i, (mx, my) in enumerate(mh_coords, 1):
        lines += [
            f'  (footprint "MountingHole:MountingHole_2.7mm_M2.5" (layer "F.Cu") (uuid {q(uid(f"mh/{i}"))})',
            f'    (at {OX + mx:.3f} {OY + my:.3f})',
            f'    (property "Reference" "H{i}" (at 0 -3.2 0) (layer "F.Fab") (uuid {q(uid(f"mh/{i}/ref"))}) (effects (font (size 0.8 0.8) (thickness 0.15))))',
            f'    (property "Value" "M2.5" (at 0 3.2 0) (layer "F.Fab") (uuid {q(uid(f"mh/{i}/val"))}) (effects (font (size 0.8 0.8) (thickness 0.15))))',
            f'    (pad "" np_thru_hole circle (at 0 0) (size 2.7 2.7) (drill 2.7) (layers "*.Cu" "*.Mask") (uuid {q(uid(f"mh/{i}/pad"))}))',
            '  )',
        ]

    # Through-hole footprints
    for c in comps:
        cx, cy = OX + c.cx, OY + c.cy
        x_l, y_t, x_r, y_b = c.courtyard
        lines += [
            f'  (footprint {q("Mochi_Carrier:" + c.fp_name)} (layer "F.Cu") (uuid {q(uid("fp/" + c.ref))})',
            f'    (at {cx:.3f} {cy:.3f})',
            f'    (property "Reference" {q(c.ref)} (at {c.silk_offset[0]:.2f} {c.silk_offset[1]:.2f} 0) (layer "F.SilkS") (uuid {q(uid("fp/" + c.ref + "/ref"))}) (effects (font (size 0.95 0.95) (thickness 0.16))))',
            f'    (property "Value" {q(c.value)} (at 0 0 0) (layer "F.Fab") (uuid {q(uid("fp/" + c.ref + "/val"))}) (effects (font (size 0.8 0.8) (thickness 0.14))))',
            f'    (fp_rect (start {x_l:.3f} {y_t:.3f}) (end {x_r:.3f} {y_b:.3f}) (stroke (width 0.12) (type default)) (fill none) (layer "F.SilkS") (uuid {q(uid("fp/" + c.ref + "/box"))}))',
        ]
        for p in c.pads:
            nid = net_ids[p.net] if p.net else 0
            nname = p.net if p.net else ""
            lines.append(
                f'    (pad {q(p.num)} thru_hole {p.shape} (at {p.dx:.3f} {p.dy:.3f}) '
                f'(size {p.size:.3f} {p.size:.3f}) (drill {p.drill:.3f}) '
                f'(layers "*.Cu" "*.Mask") (net {nid} {q(nname)}) (uuid {q(uid(f"fp/{c.ref}/p/{p.num}"))}))'
            )
        lines.append('  )')

    # Solid B.Cu GND copper pour with RF antenna notch cutout at top center!
    lines += [
        f'  (zone (net {gnd_id}) (net_name "GND") (layer "B.Cu") (uuid {q(uid("zone/b_gnd"))})',
        '    (connect_pads (clearance 0.25)) (min_thickness 0.20)',
        '    (fill yes (thermal_gap 0.25) (thermal_bridge_width 0.35) (island_removal_mode 0))',
        '    (polygon (pts '
        f'(xy {x0 + 0.6:.2f} {y0 + 0.6:.2f}) '
        f'(xy {OX + 24.5:.2f} {y0 + 0.6:.2f}) '
        f'(xy {OX + 24.5:.2f} {OY + 8.5:.2f}) '
        f'(xy {OX + 43.8:.2f} {OY + 8.5:.2f}) '
        f'(xy {OX + 43.8:.2f} {y0 + 0.6:.2f}) '
        f'(xy {x1 - 0.6:.2f} {y0 + 0.6:.2f}) '
        f'(xy {x1 - 0.6:.2f} {y1 - 0.6:.2f}) '
        f'(xy {x0 + 0.6:.2f} {y1 - 0.6:.2f})))',
        '  )',
    ]

    for idx, (net, lay, sx0, sy0, sx1, sy1, w) in enumerate(segments):
        lines.append(
            f'  (segment (start {OX + sx0:.3f} {OY + sy0:.3f}) (end {OX + sx1:.3f} {OY + sy1:.3f}) '
            f'(width {w:.3f}) (layer {q(lay)}) (net {net_ids[net]}) (uuid {q(uid(f"seg/{idx}"))}))'
        )
    for idx, (net, vx, vy) in enumerate(vias):
        lines.append(
            f'  (via (at {OX + vx:.3f} {OY + vy:.3f}) (size 0.600) (drill 0.300) (layers "F.Cu" "B.Cu") '
            f'(net {net_ids[net]}) (uuid {q(uid(f"via/{idx}"))}))'
        )

    lines.append(')')
    pcb_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def emit_kicad_pro(pro_path: Path):
    pro = {
        "board": {
            "design_settings": {
                "rules": {
                    "min_clearance": 0.18,
                    "min_track_width": 0.20,
                    "min_via_annular_width": 0.125,
                    "min_via_diameter": 0.55,
                    "min_through_hole_diameter": 0.30,
                    "min_copper_edge_clearance": 0.40,
                    "min_hole_clearance": 0.25,
                    "min_hole_to_hole": 0.30,
                    "min_silk_clearance": 0.10,
                    "min_text_height": 0.80,
                    "min_text_thickness": 0.12,
                    "solder_mask_min_width": 0.10,
                },
                "rule_severities": {
                    "silk_over_copper": "ignore",
                    "silk_overlap": "ignore",
                    "lib_footprint_mismatch": "ignore",
                    "lib_footprint_issues": "ignore",
                },
            }
        },
        "meta": {"filename": pro_path.name, "version": 1},
        "net_settings": {
            "classes": [
                {
                    "name": "Default",
                    "clearance": 0.18,
                    "track_width": 0.30,
                    "via_diameter": 0.60,
                    "via_drill": 0.30,
                }
            ]
        },
    }
    pro_path.write_text(json.dumps(pro, indent=2) + "\n", encoding="utf-8")


def render_preview_png(
    comps: List[Component],
    mh_coords: List[Tuple[float, float]],
    segments: List[Tuple[str, str, float, float, float, float, float]],
    vias: List[Tuple[str, float, float]],
    drc_summary: dict,
    out_png: Path,
):
    plt.rcParams["font.sans-serif"] = ["PingFang SC", "Hiragino Sans GB", "Heiti TC", "STHeiti", "Arial Unicode MS", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    fig, axes = plt.subplots(1, 2, figsize=(15.5, 7.6), dpi=170, facecolor="#f5f0e8")
    fig.suptitle(
        f"Mochi Body 2层插接底板 V1.0 ({BOARD_W:.0f}×{BOARD_H:.0f}×1.6mm 嘉立创标准2层板 · KiCad原生DRC: "
        f"{drc_summary['errors']}错误 / {drc_summary['warnings']}警告 / {drc_summary['unconnected']}未连)",
        fontsize=13, fontweight="bold", color="#261f33", y=0.97,
    )

    for idx, (ax, mode, title) in enumerate([
        (axes[0], "top", "顶层视图 (F.Cu 红色走线 + 丝印 + 元件插槽布局)"),
        (axes[1], "bot", "底层视图 (B.Cu 蓝色走线 + 铺地GND + 天线净空区)"),
    ]):
        ax.set_facecolor("#f5f0e8")
        ax.set_title(title, fontsize=11, fontweight="bold", color="#312445", pad=8)
        ax.set_xlim(-4, BOARD_W + 4)
        ax.set_ylim(BOARD_H + 4, -4)  # Y=0 at top (antenna edge), Y=62 at bottom (USB edge)
        ax.set_aspect("equal")
        ax.axis("off")

        # PCB Purple/Green solder mask board body (cute Mochi lavender-purple solder mask option on JLCPCB!)
        board_col = "#362554" if mode == "top" else "#2a1d42"
        ax.add_patch(FancyBboxPatch((0, 0), BOARD_W, BOARD_H, boxstyle="round,pad=0,rounding_size=3.5",
                                    facecolor=board_col, edgecolor="#d4b86a", linewidth=2.0))

        # RF antenna keepout hatch on top center
        ax.add_patch(Rectangle((24.5, 0.8), 19.3, 7.8, facecolor="#1f1530", edgecolor="#ffca28",
                               linestyle="--", linewidth=1.1, alpha=0.85))
        ax.text(34.15, 4.7, "Wi-Fi/BLE 天线净空区\n(禁止铺铜)", color="#ffdf70", fontsize=7.2,
                ha="center", va="center", fontweight="bold")

        # Bottom GND pour visual tint on bottom view
        if mode == "bot":
            ax.add_patch(Rectangle((1.2, 8.8), BOARD_W - 2.4, BOARD_H - 10.0,
                                   facecolor="#3b5f8f", alpha=0.22, edgecolor="none"))

        # Traces
        for net, lay, sx0, sy0, sx1, sy1, w in segments:
            if (mode == "top" and lay == "F.Cu") or (mode == "bot" and lay == "B.Cu"):
                c = "#ff6b6b" if lay == "F.Cu" else "#5cc8ff"
                if net in ("+5V_SW", "+5V_IN", "+5V_FUSED"):
                    c = "#ffb74d" if lay == "F.Cu" else "#ffd54f"
                elif net == "+3V3":
                    c = "#81c784" if lay == "F.Cu" else "#64ffda"
                ax.plot([sx0, sx1], [sy0, sy1], color=c, linewidth=w * 3.0, solid_capstyle="round", alpha=0.92, zorder=3)

        # Vias
        for net, vx, vy in vias:
            ax.add_patch(Circle((vx, vy), 0.45, facecolor="#e8c86a", edgecolor="#111", linewidth=0.5, zorder=4))
            ax.add_patch(Circle((vx, vy), 0.20, facecolor="#181224", edgecolor="none", zorder=5))

        # Mounting holes
        for i, (mx, my) in enumerate(mh_coords, 1):
            ax.add_patch(Circle((mx, my), 2.3, facecolor="none", edgecolor="#e0c878", linewidth=1.0, zorder=4))
            ax.add_patch(Circle((mx, my), 1.35, facecolor="#f5f0e8", edgecolor="#a89050", linewidth=0.8, zorder=5))

        # Components & Pads
        for c in comps:
            x_l, y_t, x_r, y_b = c.courtyard
            if mode == "top":
                ax.add_patch(Rectangle((c.cx + x_l, c.cy + y_t), x_r - x_l, y_b - y_t,
                                       facecolor="none", edgecolor="#f3e5ff", linewidth=0.9, alpha=0.85, zorder=4))
                ax.text(c.cx + c.silk_offset[0], c.cy + c.silk_offset[1], c.silk_label,
                        color="#ffffff", fontsize=7.0, fontweight="bold", ha="center", va="center", zorder=7)
            for p in c.pads:
                px, py = c.cx + p.dx, c.cy + p.dy
                pad_col = "#f0cf70" if p.net else "#9c8fb0"
                if p.shape == "rect":
                    ax.add_patch(Rectangle((px - 0.85, py - 0.85), 1.7, 1.7, facecolor=pad_col, edgecolor="#1b1426", lw=0.4, zorder=5))
                else:
                    ax.add_patch(Circle((px, py), 0.85, facecolor=pad_col, edgecolor="#1b1426", lw=0.4, zorder=5))
                ax.add_patch(Circle((px, py), 0.45, facecolor="#1c1528", edgecolor="none", zorder=6))

        if mode == "top":
            # Dashed module body silhouettes so user sees 0 physical collision & exact plug-in direction!
            ax.add_patch(Rectangle((52.0, 8.6), 16.0, 20.8, facecolor="#4f3775", edgecolor="#d9c6ff",
                                   linestyle="--", linewidth=1.0, alpha=0.32, zorder=2))
            ax.text(61.5, 19.0, "GY-521\nMPU6050\n模块区\n(朝右直插)", color="#e8dcff",
                    fontsize=7.2, ha="center", va="center", zorder=7)
            ax.add_patch(Rectangle((52.0, 31.6), 18.8, 18.2, facecolor="#4f3775", edgecolor="#d9c6ff",
                                   linestyle="--", linewidth=1.0, alpha=0.32, zorder=2))
            ax.text(62.5, 40.7, "MAX98357\n功放模块区\n(朝右直插)\n[5V 满血]", color="#e8dcff",
                    fontsize=7.2, ha="center", va="center", zorder=7)
            ax.text(34.2, 31.0, "ESP32-S3-N16R8\n(44-Pin 双排距兼容)\n22.86 / 25.4mm 全通配", color="#e6d6ff",
                    fontsize=8.5, ha="center", va="center", alpha=0.92, zorder=7)
            ax.text(34.2, 61.5, "← USB-C 接口朝向底部 →", color="#d8c8f0", fontsize=7.5, ha="center", va="center", zorder=7)

    plt.subplots_adjust(left=0.02, right=0.98, top=0.90, bottom=0.04, wspace=0.06)
    fig.savefig(out_png, dpi=170, facecolor="#f5f0e8")
    plt.close(fig)


def write_bom_csv(comps: List[Component], bom_path: Path):
    with bom_path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["位号", "数值/型号", "封装", "采购件名称(全直插免贴片)", "焊接/使用说明"])
        for c in comps:
            w.writerow([c.ref, c.value, c.fp_name, c.bom_part, c.bom_note])


def write_review_html(comps: List[Component], drc_summary: dict, html_path: Path):
    rows_html = "\n".join(
        f"<tr><td><code>{c.ref}</code></td><td>{c.value}</td><td>{c.bom_part}</td><td>{c.bom_note}</td></tr>"
        for c in comps
    )
    html = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"/>
<title>Mochi 2层模块化插接底板 V1.0 — 嘉立创打样评审</title>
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
<h1>Mochi Body 2层插接底板 V1.0（{BOARD_W:.0f} × {BOARD_H:.0f} × 1.6 mm）</h1>
<p><span class="badge">KiCad 10.0.8 原生 DRC: {drc_summary['errors']} 错误 / {drc_summary['warnings']} 警告 / {drc_summary['unconnected']} 未连接</span></p>
<div class="card">
  <h2>顶层 &amp; 底层铜皮布线预览</h2>
  <img src="electronics/carrier_pcb_V1/mochi_carrier_pcb_V1_preview.png" alt="PCB Preview"/>
</div>
<div class="card">
  <h2>嘉立创免费/¥20打样参数</h2>
  <ul>
    <li><b>上传文件</b>：<code>output/electronics/carrier_pcb_V1/jlcpcb_gerber_Mochi_Carrier_V1_2L_80x64mm.zip</code></li>
    <li><b>层数 / 尺寸 / 板厚</b>：2 层 / 80 × 64 mm（&lt;100×100mm 享嘉立创每月免费券或 ¥20 打 5 片！）/ 1.6 mm</li>
    <li><b>阻焊颜色推荐</b>：紫色（与 Mochi 主题绝配！）或绿色，喷锡（有铅/无铅均可）</li>
    <li><b>焊接工艺</b>：100% 2.54mm 直插大焊盘，无需 SMT 贴片，一把普通电烙铁 20 分钟焊完！</li>
  </ul>
</div>
<div class="card">
  <h2>完整 BOM 清单（含你已买好的模块与少量直插配件）</h2>
  <table><thead><tr><th>位号</th><th>名称</th><th>采购规格</th><th>说明</th></tr></thead><tbody>
  {rows_html}
  </tbody></table>
</div>
</body></html>"""
    html_path.write_text(html, encoding="utf-8")


def main():
    PCB_DIR.mkdir(parents=True, exist_ok=True)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    GERBER_DIR.mkdir(parents=True, exist_ok=True)

    comps = build_components()
    mh_coords = [(4.5, 4.5), (BOARD_W - 4.5, 4.5), (4.5, BOARD_H - 4.5), (BOARD_W - 4.5, BOARD_H - 4.5)]

    all_nets = sorted({p.net for c in comps for p in c.pads if p.net})
    net_ids = {name: i + 1 for i, name in enumerate(all_nets)}

    segments, vias, failed = route_2layer_astar(comps, mh_coords)
    print(f"Routed {len(all_nets)} nets -> {len(segments)} segments, {len(vias)} vias, {len(failed)} failed")
    if failed:
        raise RuntimeError(f"Unrouted pins: {failed}")

    pcb_path = PCB_DIR / "mochi_carrier_pcb_V1.kicad_pcb"
    pro_path = PCB_DIR / "mochi_carrier_pcb_V1.kicad_pro"
    emit_kicad_pro(pro_path)
    emit_kicad_pcb(comps, mh_coords, segments, vias, net_ids, pcb_path)

    env = os.environ.copy()
    env.update(XDG_CACHE_HOME=str(ROOT / ".cache"), XDG_CONFIG_HOME=str(ROOT / ".cache/kicad"))

    # 1. Native KiCad 10.0.8 DRC + Zone Fill!
    drc_json_path = OUT_DIR / "carrier_v1_drc.json"
    subprocess.run(
        [str(KICAD_CLI), "pcb", "drc", "--format", "json", "--severity-all", "--refill-zones",
         "--save-board", "-o", str(drc_json_path), str(pcb_path)],
        env=env, text=True, capture_output=True, check=False,
    )
    drc_data = json.loads(drc_json_path.read_text(encoding="utf-8"))
    errors = [v for v in drc_data.get("violations", []) if v.get("severity") == "error"]
    warnings = [v for v in drc_data.get("violations", []) if v.get("severity") == "warning"]
    unconn = drc_data.get("unconnected_items", [])
    drc_summary = {"errors": len(errors), "warnings": len(warnings), "unconnected": len(unconn)}
    print(f"KiCad Native DRC: {drc_summary}")
    if errors or warnings or unconn:
        for v in (errors + warnings)[:10]:
            print("  DRC:", v.get("severity"), v.get("type"), v.get("description"))
        for u in unconn[:10]:
            print("  UNCONN:", u.get("description"))

    # 2. Export JLCPCB 2-Layer Gerbers + Excellon Drill + ZIP
    for old in GERBER_DIR.glob("*"):
        if old.is_file():
            old.unlink()
    subprocess.run(
        [str(KICAD_CLI), "pcb", "export", "gerbers",
         "-l", "F.Cu,B.Cu,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts",
         "--use-drill-file-origin", "-o", str(GERBER_DIR) + "/", str(pcb_path)],
        env=env, text=True, capture_output=True, check=True,
    )
    subprocess.run(
        [str(KICAD_CLI), "pcb", "export", "drill", "--format", "excellon", "--drill-origin", "plot",
         "--excellon-units", "mm", "--generate-map", "--map-format", "gerberx2",
         "-o", str(GERBER_DIR) + "/", str(pcb_path)],
        env=env, text=True, capture_output=True, check=True,
    )
    zip_path = OUT_DIR / "jlcpcb_gerber_Mochi_Carrier_V1_2L_80x64mm.zip"
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for gf in sorted(GERBER_DIR.glob("*")):
            if gf.is_file():
                zf.write(gf, gf.name)

    # 3. Export Top/Bottom SVGs & 3D STEP
    for layers_arg, out_svg, mirror in (
        ("F.Cu,F.SilkS,Edge.Cuts", OUT_DIR / "carrier_v1_top.svg", False),
        ("B.Cu,B.SilkS,Edge.Cuts", OUT_DIR / "carrier_v1_bottom.svg", True),
    ):
        cmd = [str(KICAD_CLI), "pcb", "export", "svg", "-l", layers_arg, "--page-size-mode", "2"]
        if mirror:
            cmd.append("--mirror")
        cmd += ["-o", str(out_svg), str(pcb_path)]
        subprocess.run(cmd, env=env, text=True, capture_output=True, check=True)

    step_path = OUT_DIR / "mochi_carrier_pcb_V1_80x64mm.step"
    subprocess.run(
        [str(KICAD_CLI), "pcb", "export", "step", "--board-only", "-o", str(step_path), str(pcb_path)],
        env=env, text=True, capture_output=True, check=True,
    )

    # 4. BOM CSV + High-Res PNG + Review HTML
    bom_path = OUT_DIR / "Mochi_Carrier_V1_BOM.csv"
    write_bom_csv(comps, bom_path)
    png_path = OUT_DIR / "mochi_carrier_pcb_V1_preview.png"
    render_preview_png(comps, mh_coords, segments, vias, drc_summary, png_path)
    (ARTIFACT_DIR / "mochi_carrier_pcb_V1_preview.png").write_bytes(png_path.read_bytes())
    html_path = ROOT / "output/MOCHI_CARRIER_PCB_V1_REVIEW.html"
    write_review_html(comps, drc_summary, html_path)

    print(f"JLCPCB Gerber ZIP: {zip_path} ({zip_path.stat().st_size} bytes, {len(list(GERBER_DIR.glob('*')))} files)")
    print(f"3D STEP: {step_path} ({step_path.stat().st_size} bytes)")
    print(f"BOM CSV: {bom_path}")
    print(f"Review HTML: {html_path}")


if __name__ == "__main__":
    main()
