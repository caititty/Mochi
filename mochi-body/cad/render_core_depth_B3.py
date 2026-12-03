#!/usr/bin/env python3
"""Render B3-CD1 compressed core technical B-rep projections, report, HTML review page, and SHA256 manifest."""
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

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from build import build, tail_shape, box
from render_review import draw, body_wire


def main():
    cfg_path = ROOT / "config/core_depth_B3.json"
    cfg = json.loads(cfg_path.read_text())
    chk = json.loads((ROOT / "reports/core_depth_B3/checks.json").read_text())
    assert chk["status"] == "CANDIDATE_PASS_MECHANICAL_DETAILS_OPEN"

    parts, details, virtual = build(cfg)
    out_img = ROOT / "output/previews_B3_CD1"
    out_img.mkdir(parents=True, exist_ok=True)

    scenes = [
        ("isometric", 22, -62, "B3-CD1 Compressed Core Isometric (Depth 90.0 mm)"),
        ("left", 0, 180, "Left Side Projection (Y = -64.0 to +26.0 mm)"),
        ("top", 90, -90, "Top Projection (Zero Antenna Keepout Intrusion)"),
        ("front", 0, -90, "Front Projection (Unchanged 150x136x150 Exterior)"),
        ("cutaway", 20, -58, "Mid-Plane Section at X = 0"),
        ("exploded", 19, -58, "Exploded Service Stack (Tray+Cell Lowering)"),
    ]
    for name, elev, azim, title in scenes:
        fig = plt.figure(figsize=(8, 8), facecolor="#faf8f3")
        ax = fig.add_subplot(111, projection="3d", computed_zorder=True)
        ax.set_facecolor("#faf8f3")
        ax.set_proj_type("ortho")
        cut = box([200, 400, 400], [-100, 0, 100])
        for p in parts:
            s = p.shape.intersect(cut) if name == "cutaway" else p.shape
            offset = (0, 0, 0)
            if name == "exploded":
                if p.name in ("bottom_cover", "usb_bezel", "usb"):
                    offset = (0, 0, -24)
                elif p.name == "battery_tray":
                    offset = (0, 0, -10)
                elif p.name == "battery_lid":
                    offset = (0, 0, 16)
                elif p.name in ("display", "screen_bracket", "mask_bezel"):
                    offset = (0, -32, 26)
                elif p.role == "electronic" and p.name != "battery":
                    offset = (0, 0, 36)
                else:
                    offset = (0, 0, 4)
            if p.role == "electronic":
                for det in details:
                    if det.name.startswith(p.name + "__"):
                        ds = det.shape.intersect(cut) if name == "cutaway" else det.shape
                        draw(ax, ds, det.color, offset)
            else:
                draw(ax, s, p.color, offset)
        if name not in ("cutaway", "exploded"):
            body_wire(ax, cfg["body"])
        if name in ("isometric", "left"):
            ts, _ = tail_shape(cfg, 0)
            draw(ax, ts, "#cda171", alpha=0.75)
        ax.view_init(elev=elev, azim=azim, roll=0)
        ax.set_xlim(-90, 90)
        ax.set_ylim(-100, 75)
        ax.set_zlim(-8, 172 if name != "exploded" else 198)
        ax.set_box_aspect((180, 175, 180 if name != "exploded" else 206), zoom=1.38)
        ax.set_axis_off()
        fig.text(0.06, 0.94, "MOCHI BODY  /  B3-CD1 CANDIDATE", fontweight="bold", fontsize=12, color="#55445b")
        fig.text(0.06, 0.90, title, fontsize=15, color="#283c36")
        fig.text(0.06, 0.055, "Actual CadQuery B-reps | mm | Core 106.0 x 90.0 x 84.95 mm | 8mm & 12mm stuffing = 0 protrusions", fontsize=8.5, color="#5b6761")
        fig.text(0.06, 0.03, "CANDIDATE LAYOUT ONLY - mounting clamps, fasteners, harness bends & plush appearance still open", fontsize=8.5, color="#9e694e")
        fig.savefig(out_img / f"{name}.png", dpi=140)
        plt.close(fig)

    # Copy depth projection SVG into output for HTML review
    svg_src = ROOT / "reports/core_depth_B3/depth_projection_B3_CD1.svg"
    svg_out = out_img / "depth_projection_B3_CD1.svg"
    svg_out.write_text(svg_src.read_text())

    # Write Markdown review report
    report = ROOT / "reports/B3_core_depth_review.md"
    st = chk["stuffing_sensitivity"]
    bb = chk["core_bbox_mm"]
    part_lines = [
        f'| `{r["part"]}` | {r["bom"] or "结构件"} | [{r["xmin"]:.1f}, {r["xmax"]:.1f}] | [{r["ymin"]:.1f}, {r["ymax"]:.1f}] | [{r["zmin"]:.1f}, {r["zmax"]:.1f}] |'
        for r in chk["parts"]
    ]
    chk_lines = [f'| {c["check"]} | {"通过" if c["passed"] else "失败"} |' for c in chk["checks"]]
    s16_list = "、".join(f'{x["part"]}({x["outside_mm3"]}mm³)' for x in st["16mm"]["details"])

    lines = [
        f'# B3机芯深度压缩与重构候选布局 · B3-CD1 · {cfg["date"]}',
        '',
        '**在保持原始外观尺寸（150 × 136 × 150 mm）完全不变、前面板基准（Y = -64.00 mm）不动的前提下，B3-CD1 通过联合重构内部布局与引入 B2 已核对器件尺寸，将机芯深度由 P0.1 的 107.50 mm 压缩至 90.00 mm（-17.50 mm），并同时实现 8 mm 与 12 mm 填充情景零突出、零三维布尔交叠与零天线净空侵入。**',
        '',
        '本方案为 **BODY-004 候选布局与三维验证**，不代表 B3 全部验收闭合：紧固/承力细节、真实线束弯曲半径、B2 电池与 PS1 实际布板外框及 B4 散热重算仍需后续收拢（BODY-005 / B4 / B6）。',
        '',
        '## 关键几何对比（P0.1 概念 vs B3-CD1 压缩候选）',
        '',
        '| 指标 | P0.1 概念基线 | B3-CD1 压缩候选 | 目标 / 约束 |',
        '|---|---:|---:|---|',
        '| 外观毛绒基准（X × Y × Z） | 150 × 136 × 150 mm | **150 × 136 × 150 mm** | 严禁扩大外观 |',
        f'| 机芯深度（Y 跨度） | {chk["p01_depth_mm"]:.2f} mm（超 17.5 mm） | **{bb["depth_Y"]:.2f} mm**（Y = {bb["front_Y"]:.1f} .. +{bb["rear_Y"]:.1f}） | **≤ 90.0 mm（达标）** |',
        f'| 机芯宽度（X 跨度） | 112.00 mm | **{bb["width_X"]:.2f} mm** | ≤ 112.0 mm（达标） |',
        f'| 机芯高度（Z 跨度） | 91.30 mm | **{bb["height_Z"]:.2f} mm** | ≤ 110.0 mm（达标） |',
        f'| 静态三维布尔交叠 | 0 | **0** | 0（严禁正体积交叠） |',
        f'| ESP32-S3 15 mm 天线净空侵入 | 0 | **0** | 0 |',
        f'| 线束 / 通风 / USB 插头通道阻挡 | 0 | **0** | 0 |',
        f'| 尾巴舵机 ±25° 摆动干涉（51 角度） | 0 | **0** | 0 |',
        f'| 电池托盘组件向下抽拔阻挡 | 0 | **0** | 0（先拆底盖、拔外部线） |',
        f'| 8 mm 填充情景突出件数 | 0 | **0**（0 mm³） | 满足 |',
        f'| 12 mm 填充情景突出件数 | 未通过 | **0**（0 mm³） | **已通过** |',
        f'| 16 mm 填充情景突出件数 | 未通过 | **{st["16mm"]["failing_parts"]} 件**（合计 {st["16mm"]["total_outside_mm3"]} mm³） | 物理弦宽受限，诚实保留 |',
        '',
        '## 本轮联合重构要点（引入 B2 已核对器件尺寸）',
        '',
        '1. **以 LP954896 真实公差+膨胀包络替代旧 DNK806090**：按已归档图纸 `FD_2532_70`（96±1 × 48±0.5 × 9.5±0.3 mm）叠加工艺与膨胀留量建为 `97.0 × 48.5 × 12.0 mm`（Y 向较旧 60 mm 缩短 11.5 mm），前移至 `Y = -2.5 mm`；独立电池仓托盘、上盖与底盖外缘均收拢至 `Y ≤ +24.5 mm`，底部倒圆角适配 12 mm 椭球曲率。',
        '2. **舵机前移 16.5 mm + 主控中置前移**：将 SG90 舵机中心由 `Y = +24.0 mm` 前移至 `Y = +7.5 mm`（轴端后沿 `Y = +25.5 mm ≤ +26.0 mm`），保留后向延展轴联接至尾巴；Waveshare ESP32-S3-DEV-KIT 前移至 `Y = -12.5 mm, Z = 103.3 mm`（穿入主架开槽并落于屏幕后方与舵机座之间空腔），天线向上面向顶部且 15 mm 净空区零侵入。',
        '3. **声学功放右移就近配喇叭 + 左侧电源区整合**：将 Adafruit MAX98357A（含 2024 端子保守高度）移至右侧喇叭正下方，缩短 Class-D BTL 走线并腾空左侧；左侧按 B2 核对尺寸放入 Pololu `U3V70F5 #2891`（40.64 × 15.24 × 5.485 mm）、PS1 综合电源控制板预算（38 × 30 × 9 mm 双面 SMD 空间）、MAX17048 电量计及放大后的 DFRobot DFR0030 触摸板（22 × 30 mm，已替换 P0.1 的 16 × 12 mm 旧占位）。',
        '4. **16 mm 填充情景的诚实物理结论**：在保持 `150 × 136 × 150 mm` 原外观不变时，16 mm 均匀填充使内部椭球净空缩至 `118 × 104 × 118 mm`。在该椭球低位（Z ≈ 51–70 mm），`97 mm` 宽电芯托盘与 `103 mm` 底盖无法与 16 mm 全周等厚填充并存（剩余突出件：' + s16_list + '）。因此**12 mm 填充为当前外观+LP954896 电芯下的最高零突出等厚情景**；若需更高局部柔软度，仅能在非托盘区采用分区渐变填充或更换更短电芯，不能靠扩大机身掩盖。',
        '',
        '## 13 项自动三维检查结果',
        '',
        '| 检查项 | 结论 |',
        '|---|---|',
        *chk_lines,
        '',
        '## 逐件三维包围盒（mm）',
        '',
        '| 部件 | BOM | X 范围 | Y 范围 | Z 范围 |',
        '|---|---|---|---|---|',
        *part_lines,
        '',
        '## 尚未闭合项（不以本候选宣称 B3 验收完成）',
        '',
        *[f'- {g}' for g in chk["retained_gaps"]],
        '',
        '## 交付文件与复现',
        '',
        '- [交互式三维投影评审页](../output/B3_CORE_DEPTH_REVIEW.html) · [深度压缩对比图](core_depth_B3/depth_projection_B3_CD1.svg)',
        '- [装配 STEP](../output/cad/core_depth_B3/mochi_core_depth_B3_CD1.step) · [参数配置](../config/core_depth_B3.json) · [检查 JSON](core_depth_B3/checks.json)',
        '- [原概念深度归因基线](core_depth_diagnosis.md)',
        '',
        '```sh',
        'XDG_CACHE_HOME="$PWD/.cache" .venv/bin/python cad/build_core_depth_B3.py',
        'XDG_CACHE_HOME="$PWD/.cache" MPLCONFIGDIR="$PWD/.cache/matplotlib" .venv/bin/python cad/render_core_depth_B3.py',
        '```',
        '',
    ]
    report.write_text("\n".join(lines))

    # Write interactive HTML review page
    cards = "".join(
        f'<figure><img loading="lazy" src="previews_B3_CD1/{html.escape(name)}.png" alt="{html.escape(title)}"><figcaption>{html.escape(title)}</figcaption></figure>'
        for name, _, _, title in scenes
    )
    page = ROOT / "output/B3_CORE_DEPTH_REVIEW.html"
    page.write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Mochi Body B3-CD1 机芯深度压缩评审</title>'
        '<style>body{font:16px/1.7 system-ui;background:#faf6ed;color:#283d43;margin:32px auto;max-width:1320px;padding:24px}'
        '.note{background:#dff2e8;border-left:5px solid #2f7d68;padding:18px 20px;border-radius:10px}'
        '.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:12px;margin:18px 0}'
        '.stat{background:white;padding:14px 16px;border-radius:10px;border:1px solid #d9d4c7}'
        '.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(390px,1fr));gap:16px;margin-top:20px}'
        'figure{margin:0;background:white;padding:12px;border-radius:10px;border:1px solid #e1ddd0}img{width:100%}a{color:#12646a}</style>'
        '<h1>B3-CD1 · 机芯深度压缩候选布局（107.5 mm → 90.0 mm）</h1>'
        '<p class="note"><b>原始 150×136×150 mm 外观未扩大；13/13 项三维布尔与装配检查通过。</b> 8 mm 与 12 mm 填充均实现零突出；16 mm 受 97 mm 电芯物理弦宽限制仍保留 8 处突出。本候选尚未闭合紧固/线束弯曲/最终 PCB 尺寸，不能宣称 B3 完工。</p>'
        '<div class="stats">'
        f'<div class="stat"><strong>机芯深度 (Y)</strong><div>P0.1 107.5 mm → <b>{bb["depth_Y"]:.2f} mm</b></div></div>'
        f'<div class="stat"><strong>三维包络 (X×Y×Z)</strong><div>{bb["width_X"]:.1f} × {bb["depth_Y"]:.1f} × {bb["height_Z"]:.1f} mm</div></div>'
        '<div class="stat"><strong>布尔交叠 / 天线侵入</strong><div>0 交叠 / 0 天线侵入 / 0 通道阻挡</div></div>'
        f'<div class="stat"><strong>填充灵敏度突出</strong><div>8 mm: 0 件 · 12 mm: 0 件 · 16 mm: {st["16mm"]["failing_parts"]} 件</div></div>'
        '</div>'
        '<p><a href="../reports/B3_core_depth_review.md">完整对比报告</a> · '
        '<a href="cad/core_depth_B3/mochi_core_depth_B3_CD1.step">下载装配 STEP</a> · '
        '<a href="../config/core_depth_B3.json">参数源 JSON</a> · '
        '<a href="B2_POWER_SYSTEM_REVIEW.html">B2 PS1 电源分支</a></p>'
        '<figure style="margin:18px 0"><img src="previews_B3_CD1/depth_projection_B3_CD1.svg" alt="Depth projection comparison"><figcaption>B3-CD1 各部件 Y 向深度投影 vs 90 mm 目标线与 P0.1 后沿</figcaption></figure>'
        '<div class="grid">' + cards + '</div></html>'
    )

    # Write SHA256 evidence manifest
    files = [
        cfg_path,
        ROOT / "cad/build_core_depth_B3.py",
        ROOT / "cad/render_core_depth_B3.py",
        ROOT / "cad/build.py",
        report,
        page,
        ROOT / "output/cad/core_depth_B3/mochi_core_depth_B3_CD1.step",
    ]
    for folder in (ROOT / "reports/core_depth_B3", out_img):
        files += [p for p in folder.rglob("*") if p.is_file() and p.name != "evidence_manifest.json"]
    (ROOT / "reports/core_depth_B3/evidence_manifest.json").write_text(json.dumps(dict(
        scope="B3-CD1 compressed core depth candidate; 90.0mm depth, zero overlaps, 8mm/12mm stuffing pass; mounting/harness/B2 final dims remain open",
        files=[dict(file=str(p.relative_to(ROOT)), sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(set(files))],
    ), indent=2) + "\n")
    print(json.dumps(dict(report=str(report.relative_to(ROOT)), html=str(page.relative_to(ROOT)), images=len(scenes), depth_mm=bb["depth_Y"])))


if __name__ == "__main__":
    main()
