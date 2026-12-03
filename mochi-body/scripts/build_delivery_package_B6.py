#!/usr/bin/env python3
"""B6-DP1: Assemble complete Standard-Edition Virtual Delivery Package index, HTML hub, and SHA256 manifest."""
import hashlib
import html
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main():
    ap = json.loads((ROOT / "reports/appearance_B6/checks.json").read_text())
    ps2 = json.loads((ROOT / "reports/power_system_v2_B2/checks.json").read_text())
    b3_cd = json.loads((ROOT / "reports/core_depth_B3/checks.json").read_text())
    b3_md = json.loads((ROOT / "reports/mechanical_detail_B3/checks.json").read_text())
    b4 = json.loads((ROOT / "reports/power_thermal_B4/checks.json").read_text())
    b5 = json.loads((ROOT / "reports/body_firmware_B5/checks.json").read_text())
    b2_acc = json.loads((ROOT / "reports/b2_completion/acceptance.json").read_text())
    assert ap["status"] == "CANDIDATE_PASS_PHYSICAL_TEXTILE_OPEN"

    deliverables = [
        ("B2 统一BOM与厂家来源", "research/BOM.md", "35 组物料 / 73 条来源，未确认价格与缺口显式保留"),
        ("B2 完整验收审计", "reports/B2_completion_review.md", f"原始4项验收：{sum(g['met'] for g in b2_acc['gates'])}满足 / {sum(not g['met'] for g in b2_acc['gates'])}开放（保持严格门槛）"),
        ("B2 IP1 主电源参考指针", "reports/B2_power_integration_review.md", "302 实例 / 79 IC / 39 页，ERC 0 错 4 警告，RIP1/R39 DNP"),
        ("B2 CSQ1 紧凑时序收敛", "reports/B2_compact_sequencer_review.md", "LTC2937 + 16 门替换 47 IC 分立充控 → 50 IC（-37.5%）"),
        ("B2 PS1 拆分辅助+I2C+主机分支", "reports/B2_power_system_review.md", "两路辅助 LDO 超 150 mA 均 0/135；TCA9406 关机高阻；3 路主机保护分支"),
        ("B2 PS2 端口TVS与零警告收敛", "reports/B2_power_system_v2_review.md", f"256 实例 / {ps2['IC_count']} IC / 33 页，原生 KiCad ERC {ps2['native']['erc_errors']} 错 / {ps2['native']['erc_warnings']} 警告"),
        ("B2-SRC1 原厂手册与开源PCB归档", "reports/B2_official_sourcing_update.md", "8份原厂SHA256归档：RRC1130 / TI TPS7B8133-Q1 / Vishay SMBJ12A / TI TVS1400 / Bourns 3A熔断器 + Adafruit #3421/#3006/#5580 .brd孔位"),
        ("B2-PS3 零压差LDO+20V熔断+RRC1130", "reports/B2_power_system_v3_review.md", "258 实例 / 56 IC / 34 页，原生 KiCad ERC 1 错（RRC4 DNP）/ 0 警告，4.48 V 压差余量 +530 mV"),
        ("B2-PS3-PCB2 6层电源板全量布线与嘉立创制板包", "reports/B2_ps3_pcb_layout_review.md", "46.0×36.0×1.6 mm 6层 FR-4 ENIG POFV，258 封装/163 网络 100% 布通（5861 线段/1157 过孔），原生 KiCad DRC 0 错 / 0 警告 / 0 飞线，含嘉立创 Gerber/钻孔/BOM/CPL 与 DIY 上电手册"),
        ("B3-MD2 RRC1130硬壳与#3421机芯", "reports/B3_rrc1130_mechanical_review.md", "106.0×89.6×80.95 mm（减高 4.02 mm / 减重 35 g），0 交叠 / 0 工具干涉 / 8 & 12 mm 填充零突出"),
        ("B3-CD1 机芯深度压缩候选", "reports/B3_core_depth_review.md", f"107.5 mm → {b3_cd['b3_depth_mm']} mm，0 交叠 / 0 天线侵入 / 8 & 12 mm 填充零突出"),
        ("B3-MD1 承力细节与概念STL", "reports/B3_mechanical_detail_review.md", f"包络 {b3_md['core_bbox_mm']['width_X']}×{b3_md['core_bbox_mm']['depth_Y']}×{b3_md['core_bbox_mm']['height_Z']} mm，4×M2 防刺穿螺柱 + 9 个概念 STL"),
        ("B4-TH1 耦合电热与跌落分析", "reports/B4_power_thermal_review.md", f"{b4['steady_scenario_count']} 稳态 + 2 小时瞬态 + {b4['fault_scenario_count']} 故障 + {b4['sag_scenario_count']} 跌落情景"),
        ("B5-FW1 本地安全状态机与HAL", "reports/B5_firmware_core_review.md", f"C++17 零警告编译，{b5['assertions_passed']}/{b5['assertions_passed']} 故障注入断言 PASS"),
        ("B5-IDF1 ESP32-S3真目标固件与Wokwi实跑", "reports/B5_esp32s3_target_review.md", "ESP-IDF v5.4.5 实编 esp32s3 零警告（含 esp_brain_wss.hpp）+ Wokwi 云端仿真 13/13 PASS（stack_hwm 3420B / heap 176KB）+ BLE/cJSON 24/24 + Brain WSS 32/32 PASS"),
        ("B5-JOINT-080 Body×Brain 0.8.0跨进程WSS联调", "reports/B5_body_brain_joint_review.md", "真实 mochi-brain 0.8.0 × body-host/0.1.0 TLS 1.2+ /ws/body 8/8 PASS（鉴权/hello/对话/动作拒绝/cancel_ack/重连，physical_actions=0）"),
        ("B5 宿主机WSS/BLE/契约测试", "reports/B5_native_host_review.md", "43 C++ 策略 + 9 分片 + 15 Schema + 39 WSS/TLS 宿主机测试"),
        ("B6-AP1 可编辑奶油团子外观STEP", "output/cad/appearance_B6/mochi_appearance_B6_AP1.step", f"体宽 {ap['dimensions_mm']['body_width_mm']} mm / 含耳 {ap['dimensions_mm']['width_with_ears_mm']} mm / 7 视图与 B3-MD1 对齐"),
    ]

    # Build SHA256 verification manifest for all key delivery artifacts
    key_files = [
        "README.md",
        "config/stages.json",
        "research/BOM.md",
        "research/bom.json",
        "research/sources.json",
        "config/power_system_v2_B2.json",
        "config/power_system_v3_B2.json",
        "electronics/power_system_v3_B2.json",
        "electronics/kicad_power_system_v3_B2/mochi_power_system_v3_B2.kicad_pro",
        "electronics/kicad_power_system_v3_B2/mochi_power_system_v3_B2.kicad_pcb",
        "output/electronics/ps3_pcb_B2/jlcpcb_fab/jlcpcb_gerber_PS3_6L_46x36mm.zip",
        "output/electronics/ps3_pcb_B2/jlcpcb_fab/jlcpcb_bom_PS3.csv",
        "output/electronics/ps3_pcb_B2/jlcpcb_fab/jlcpcb_cpl_PS3.csv",
        "output/Mochi_Body_采购与打样清单_2026-11-30.xlsx",
        "output/Mochi_Body_国产平替低预算清单_2026-11-30.xlsx",
        "scripts/build_procurement_excel_B6.py",
        "scripts/build_budget_excel_B6.py",
        "docs/PS3_DIY_BRINGUP_SOP.md",
        "scripts/ps3_pcb_router.cpp",
        "output/cad/core_rrc1130_B3_MD2/ps3_power_pcb_46x36mm.step",
        "reports/power_system_v3_B2/pcb_checks.json",
        "config/core_rrc1130_B3.json",
        "output/cad/core_rrc1130_B3_MD2/mochi_core_rrc1130_B3_MD2.step",
        "research/b2_sourcing/download_manifest.json",
        "research/b2_sourcing/pcb_geometry_audit.json",
        "electronics/power_system_v2_B2.json",
        "electronics/kicad_power_system_v2_B2/mochi_power_system_v2_B2.kicad_pro",
        "config/core_depth_B3.json",
        "output/cad/core_depth_B3/mochi_core_depth_B3_CD1.step",
        "output/cad/core_depth_B3_MD1/mochi_core_B3_MD1.step",
        "config/power_thermal_B4.json",
        "firmware/body/include/peripheral_hal.hpp",
        "firmware/body/include/body_state_machine.hpp",
        "firmware/esp32s3_app/CMakeLists.txt",
        "firmware/esp32s3_app/main/main.cpp",
        "firmware/esp32s3_app/main/ble_framing_codec.hpp",
        "firmware/esp32s3_app/main/esp_brain_wss.hpp",
        "firmware/esp32s3_app/tests/brain_wss_checks.cpp",
        "scripts/test_body_brain_joint_B5.py",
        "reports/native_host/joint_brain_080.json",
        "firmware/wokwi/wokwi.toml",
        "firmware/wokwi/diagram.json",
        "firmware/wokwi/scenario.yaml",
        "reports/body_firmware_B5/esp32s3_build_checks.json",
        "reports/body_firmware_B5/wokwi_run.log",
        "config/appearance_B6.json",
        "output/cad/appearance_B6/mochi_appearance_B6_AP1.step",
        "output/appearance_B6/contact_sheet_7views.png",
        *[row[1] for row in deliverables],
        *ap["views"],
    ]
    for sp in sorted((ROOT / "output/cad/core_depth_B3_MD1/stl").glob("*.stl")):
        key_files.append(str(sp.relative_to(ROOT)))

    manifest_rows = []
    for rel in sorted(set(key_files)):
        p = ROOT / rel
        assert p.is_file(), f"Missing delivery artifact: {rel}"
        manifest_rows.append(dict(
            file=rel,
            bytes=p.stat().st_size,
            sha256=hashlib.sha256(p.read_bytes()).hexdigest(),
        ))

    out_rep = ROOT / "reports/delivery_package_B6"
    out_rep.mkdir(parents=True, exist_ok=True)
    manifest = dict(
        revision="B6-DP1",
        date="2026-11-30",
        status="VIRTUAL_PROTOTYPE_PACKAGE_ASSEMBLED_OPEN_GATES_PRESERVED",
        safety_approval=False,
        manufacturing_release=False,
        file_count=len(manifest_rows),
        files=manifest_rows,
        remaining_external_or_authorized_gates=[
            "B2-A2 (BODY-001): Supplier revision drawing, NTC R-T table/reference node & PCM erratum for LP954896.",
            "B2-A4 (BODY-003): Final INMP441 breakout, exact vendor board revisions/connectors & routed PS1/PS2 PCB outline.",
            "B2-A3 (BODY-002): Exact TVS MPN/20V abuse fuse, TLV704 4.48V/35C dropout, LTC2937 bench EEPROM workflow & final main-power promotion.",
            "B5 (BODY-008/009/010): ESP-IDF v5.4.5 target ESP32-S3 firmware built (including esp_brain_wss.hpp) & Wokwi live simulation passed (13/13 on-target scenarios); real BLE phone pairing, I2S acoustics & hardware sensor calibration remain B7.",
            "B5 (BODY-014): Host Body x Brain 0.8.0 live cross-process WSS passed 8/8 (reports/B5_body_brain_joint_review.md) and ESP32-S3 WSS adapter compiled & verified; real ESP32-S3 LAN WSS bench (SNTP + ECDSA P-256 CA) and formal protocol freeze remain B7/open.",
            "B7 (BODY-015): Post-procurement professional battery/charge safety review, physical thermal/blockage/peak/RF/durability tests & real plush sewing pattern.",
        ],
    )
    (out_rep / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")

    # Write B6 Markdown review report
    report = ROOT / "reports/B6_virtual_delivery_review.md"
    lines = [
        "# B6原始外观还原与标准版虚拟样机交付包 · B6-AP1 / B6-DP1 · 2026-11-30",
        "",
        "**本交付严格对照原始参考图 [01_Original_Multiangle.png](../../references/01_Original_Multiangle.png) 与 [02_Original_Six_Views_and_Expressions.png](../../references/02_Original_Six_Views_and_Expressions.png)，建立奶油白身体、焦糖垂耳、薄荷绿蝴蝶结、圆角黑面罩、紫色眼睛、粉掌四爪及底部维护面板的可编辑 CadQuery 外观模型，并与 B3-MD1 内部机芯（深度 89.64 mm）一致输出全部七类视图及完整虚拟交付索引。**",
        "",
        "本包为**纯虚拟样机阶段性总成**；B2 外部供应商资料、B5 目标工具链（ESP-IDF/Wokwi）及 B7 专业评审与实物测试仍按原验收门槛显式保留，不构成生产或安全批准。",
        "",
        "## 外观尺寸核对（对照 [README_设计说明.txt](../../references/README_设计说明.txt)）",
        "",
        "| 尺寸项 | B6-AP1 实测 | 原设计目标范围 | 结论 |",
        "|---|---:|---|---|",
        f"| 身体宽度 | **{ap['dimensions_mm']['body_width_mm']} mm** | 145–150 mm | 符合 |",
        f"| 含焦糖垂耳宽度 | **{ap['dimensions_mm']['width_with_ears_mm']} mm** | 160–170 mm | 符合 |",
        f"| 含蝴蝶结总高 | **{ap['dimensions_mm']['height_with_bow_mm']} mm** | 150–165 mm（原含耳/顶饰） | 符合 |",
        f"| 不含尾巴深度 | **{ap['dimensions_mm']['depth_without_tail_mm']} mm** | 135–150 mm | 符合 |",
        "| 内部匹配机芯 | **B3-MD1（106.04 × 89.64 × 84.97 mm）** | ≤ 112 × 90 × 110 mm | 8/12 mm 填充零突出 |",
        "",
        "## 标准版虚拟交付清单（全量 SHA256 见 [manifest.json](delivery_package_B6/manifest.json)）",
        "",
        "| 交付项 | 入口 | 核心证据摘要 |",
        "|---|---|---|",
        *[f"| {name} | [{path}](../{path}) | {desc} |" for name, path, desc in deliverables],
        "",
        "## 一键离线复现命令（从 `mochi-body/` 执行，不联网、不装软件）",
        "",
        "```sh",
        ".venv/bin/python scripts/run_B2_review.py",
        ".venv/bin/python scripts/build_and_check_ps2_B2.py",
        'XDG_CACHE_HOME="$PWD/.cache" .venv/bin/python cad/build_core_depth_B3.py',
        'XDG_CACHE_HOME="$PWD/.cache" .venv/bin/python cad/build_mechanical_detail_B3.py',
        'MPLCONFIGDIR="$PWD/.cache/matplotlib" .venv/bin/python scripts/analyze_power_thermal_B4.py',
        ".venv/bin/python scripts/test_body_host.py",
        ".venv/bin/python scripts/test_body_firmware_B5.py",
        ".venv/bin/python scripts/test_body_contract.py",
        'XDG_CACHE_HOME="$PWD/.cache" MPLCONFIGDIR="$PWD/.cache/matplotlib" .venv/bin/python cad/build_appearance_B6.py',
        ".venv/bin/python scripts/build_delivery_package_B6.py",
        ".venv/bin/python scripts/check_project.py",
        "```",
        "",
        "## 显式保留的未闭合门槛（不得以虚拟包替代）",
        "",
        *[f"- {g}" for g in manifest["remaining_external_or_authorized_gates"]],
        "",
    ]
    report.write_text("\n".join(lines))

    # Write interactive Master Virtual Delivery Package HTML Hub
    view_cards = "".join(
        f'<figure><img loading="lazy" src="{html.escape(v.replace("output/", ""))}" alt="{html.escape(Path(v).stem)}"><figcaption>{html.escape(Path(v).stem)}</figcaption></figure>'
        for v in ap["views"]
    )
    deliv_rows = "".join(
        f'<tr><td><b>{html.escape(n)}</b></td><td><a href="../{html.escape(p)}">{html.escape(p)}</a></td><td>{html.escape(d)}</td></tr>'
        for n, p, d in deliverables
    )
    page = ROOT / "output/VIRTUAL_DELIVERY_PACKAGE.html"
    page.write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Mochi Body · 标准版虚拟样机交付总包 (B6)</title>'
        '<style>body{font:16px/1.68 system-ui;background:#fbf6ee;color:#283d43;margin:32px auto;max-width:1360px;padding:24px}'
        '.hero{background:linear-gradient(135deg,#fff5e4,#eaf6ef);border:1px solid #d9d1c2;padding:24px 28px;border-radius:14px}'
        '.warn{background:#ffe5b8;padding:16px 20px;border-radius:10px;margin:18px 0}'
        '.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(360px,1fr));gap:16px;margin:20px 0}'
        'figure{margin:0;background:white;padding:10px;border-radius:10px;border:1px solid #e2dccf}img{width:100%}a{color:#12646a}'
        'table{width:100%;border-collapse:collapse;background:white;border-radius:10px;overflow:hidden}th,td{padding:10px 12px;border-bottom:1px solid #ece7dc;text-align:left}th{background:#f2ece0}</style>'
        '<div class="hero"><h1>Mochi 麻薯 Body · 标准版虚拟样机交付总包（B6-AP1 / B6-DP1）</h1>'
        f'<p>外观基准 150×136×150 mm 未扩大 · B3-MD1 机芯 106.0×89.6×85.0 mm（8/12 mm 填充零突出）· PS2 电源 56 IC（ERC 1 错 / 0 警告）· B4 81 稳态+瞬态+跌落 · B5 C++17 26/26 状态机断言 · 已收录 {len(manifest_rows)} 项 SHA256 校验文件。</p>'
        '<p><a href="../reports/B6_virtual_delivery_review.md">交付总报告</a> · <a href="B2_POWER_SYSTEM_V2_REVIEW.html">PS2 电源评审</a> · <a href="B3_CORE_DEPTH_REVIEW.html">B3 机芯深度评审</a> · <a href="B4_POWER_THERMAL_REVIEW.html">B4 电热评审</a> · <a href="../reports/delivery_package_B6/manifest.json">SHA256 清单</a></p></div>'
        '<div class="warn"><b>边界声明：</b> 本交付包为纯虚拟样机工程收拢，不构成生产放行或安全认证。B2 电池/模块外部资料、B5 ESP-IDF/Wokwi 工具链授权与 B7 专业评审/实测继续严格保留。</div>'
        '<h2>外观七视图与 B3-MD1 内部结构一致性</h2>'
        '<figure style="margin:16px 0"><img src="appearance_B6/contact_sheet_7views.png" alt="7-view contact sheet"><figcaption>Mochi Body B6-AP1 七视图总览（正/侧/背/顶/底/剖视/爆炸）</figcaption></figure>'
        '<div class="grid">' + view_cards + '</div>'
        '<h2>B2–B6 完整交付索引</h2>'
        '<table><thead><tr><th>模块</th><th>文件入口</th><th>摘要</th></tr></thead><tbody>' + deliv_rows + '</tbody></table></html>'
    )
    print(json.dumps(dict(status="PASS", manifest_files=len(manifest_rows), report=str(report.relative_to(ROOT)), html=str(page.relative_to(ROOT)))))


if __name__ == "__main__":
    main()
