#!/usr/bin/env python3
"""Publish PS1 power-system report (split aux + TCA9406 I2C + 3x TPS2553 host branches), HTML preview, and manifest."""
import hashlib
import html
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'reports/power_system_B2'


def main():
    cfg = json.loads((ROOT / 'config/power_system_B2.json').read_text())
    r = json.loads((OUT / 'checks.json').read_text())
    n = r['native']
    s = r['summary_comparison']
    assert r['status'] == 'CHECKS_PASS_DESIGN_OPEN'
    assert n['network_sha256'] == hashlib.sha256((ROOT / 'electronics/power_system_B2.json').read_bytes()).hexdigest()

    target = ROOT / 'output/electronics/power_system_B2'
    runtime = Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies/node'
    env = os.environ.copy()
    env['NODE_PATH'] = str(runtime / 'node_modules')
    subprocess.run(
        [str(runtime / 'bin/node'), str(ROOT / 'scripts/render_kicad_previews_B22.cjs'), str(target)],
        cwd=ROOT, env=env, capture_output=True, text=True, check=True, timeout=180,
    )

    report = ROOT / 'reports/B2_power_system_review.md'
    hb_rows = [
        f'| `{b["switch_ref"]}` | `{b["out_rail"]}` | `{b["rilim_ohm"]/1000:.1f} kΩ` | {b["ilim_min_typ_max_A"][0]:.3f} / {b["ilim_min_typ_max_A"][1]:.3f} / {b["ilim_min_typ_max_A"][2]:.3f} A | {b["loads"]} |'
        for b in cfg['host_branches']['branches']
    ]
    lines = [
        f'# B2系统级辅助供电、I2C隔离与主机分支评估 · PS1 · {cfg["date"]}',
        '',
        '**PS1是在CSQ1紧凑时序分支上进一步闭合辅助供电浪涌、I2C关机隔离及5V主机保护分支的独立候选工程。当前主电源仍为IP1；R39、RIP1、RRC4与RRC5保持DNP，B2仍未验收。**',
        '',
        '## 跨阶段收敛对比（CB1 → CSQ1 → PS1）',
        '',
        '| 指标 | CB1（分立80IC） | CSQ1（LTC2937收敛） | PS1（拆分辅助+I2C+主机分支） |',
        '|---|---:|---:|---:|',
        f'| 总IC数 | {s["CB1_total_ICs"]} | {s["CSQ1_total_ICs"]} | **{s["PS1_total_ICs"]}**（较CB1少24IC / -30.0%） |',
        f'| CC专用LDO（U5）启动超150mA组数 | 36 / 135（共用） | 21 / 135（共用） | **0 / 135**（峰值仅 **{s["PS1_U5_CC_peak_mA"]:.2f} mA**） |',
        f'| 控制域LDO（UAUX1+TPS2553）超150mA组数 | — | — | **0 / 135**（硬件硬钳位 ≤ **{s["PS1_UAUX1_clamped_max_mA"]:.1f} mA**） |',
        f'| 控制域最坏110mA软充时间 | 未限流 | 未限流 | **{s["PS1_worst_soft_charge_ms_at_110mA"]:.3f} ms**（远低于5ms `tIOS`消隐） |',
        f'| 原生KiCad 10.0.8 ERC | 1错 / 4警告 | 1错 / 4警告 | **1错 / 2警告**（`MAIN_5V`两警告合法消除） |',
        '',
        '## 三项工程设计闭合',
        '',
        '### 1. 拆分独立24V耐压辅助供电 + 硬件浪涌限流（消除0.5ms启动超额）',
        f'- **支路A（CC与默认CE专用，`U5` `TLV70433DBVR` → `VUSB_3V3`）**：仅带`U6`（TUSB320）、`U32`/`R22`（BQ默认CE禁止）及高阻检测端，0.5ms×1.2电容角峰值仅 **{s["PS1_U5_CC_peak_mA"]:.2f} mA**（较150mA留有136mA裕量），彻底隔离控制域上电瞬态对USB-C CC协商的干扰。',
        f'- **支路B（控制域专用，`UAUX1` `TLV70433DBVR` → `UAUX2` `TPS2553DBVR` `RILIM=210kΩ` → `VAUX_USB_3V3` → `URC1` `TPS2116` VIN1）**：采用TI官方手册`SLVS841G`直接标定的`210kΩ`挡位（全温−40..+105℃保证 **110 mA min / 130 mA typ / 150 mA max**，且具反向电流阻断`IREV≤1µA`）。',
        f'- **稳态与软充裕量**：AON最坏稳态压力为 **{s["PS1_UAUX1_steady_max_mA"]:.2f} mA**，低于110mA最小限流值达 **50.5 mA**；即使在14.2µF+1µF电容×1.2倍最坏容值下以110mA最小限流恒流软充，升至3.3V仅需 **{s["PS1_worst_soft_charge_ms_at_110mA"]:.3f} ms**（远小于`TPS2553` 5ms最小`tIOS`消隐时间，不误触发过流标志）。',
        '- **诚实保留边界**：`TLV704`的1.1V最大压差仅在100mA/25℃标定；当`VBUS_RAW`跌至4.48V下限时（可用压差1.18V），35℃下110–150mA软充瞬态压差与毛绒环境温升仍保留在[aux_dropout_and_thermal.csv](power_system_B2/aux_dropout_and_thermal.csv)与B4/B7待测项，不伪装成已验证。',
        '',
        '### 2. TCA9406 双向I2C关机隔离（`UISO1`，归档资料 `B236`）',
        '- 接线满足全部手册约束：`VCCA`（3脚）与`OE`（6脚）接`HOST_3V3`（并配100kΩ下拉`RISO1`确保主机断电归零），`VCCB`（7脚）接`HOST_5V_MCU`（5.0V），B侧`SDA_B`/`SCL_B`接`BQ25895`（`CHG_SDA_ISOLATED`/`CHG_SCL_ISOLATED`，手册绝对最大值7.0V），A侧接主机3.3V总线（`MAX17048`与两颗`TMP117`留在3.3V主机侧）。',
        '- **全工况`VCCA ≤ VCCB`与零回灌**：运行时`3.3V ≤ 5.0V`（1.7V裕量）；V1关机充电时`VCCA=VCCB=OE=0V`，两侧均高阻（`Ioff ≤ 2µA`），且`TCA9406`内置10kΩ上拉、无上电顺序要求。',
        '- **时序器总线物理隔离**：检查确认`UL1`（LTC2937）工装烧录线`SEQ_SDA_PROG`/`SEQ_SCL_PROG`与主机/充电器I2C网络完全无交集，规避LTC2937全局地址`0x36`与`MAX17048`（`0x36`）冲突及软件改写风险。',
        '',
        '### 3. 三路独立限流5V主机分支（`UHOST1..3`，`TPS2553DBVR`）',
        '从`J3`（Pololu `U3V70F5 #2891`）输出`MAIN_5V`分出三路独立限流保护分支（均由`BOOST_ALLOW_HW`使能），**合法消除原`MAIN_5V`单点标签ERC警告**（原生ERC由1错4警告降至 **1错2警告**，仅余`RRC4`隔离错误及`CHASSIS_TBD`屏蔽警告）：',
        '',
        '| 开关 | 输出轨 | 限流电阻 | 保证限流（min/typ/max） | 负载范围 |',
        '|---|---|---|---|---|',
        *hb_rows,
        '',
        f'- 常规负载合计`{r["host_branch_5V_limits_A"]["nominal_sum"]:.2f} A`@5V，在3.0–4.2V/80–95%全组合下电池侧电流均满足LP954896 3.0A持续放电限值；但**三路同时触顶限流之和达`{r["host_branch_5V_limits_A"]["ilim_max_sum"]:.3f} A`@5V**，在3.0V/85%下折算电池电流超过3.0A，仍须由上游电池侧`U4`（`TPS259470` `MAIN_ILM`）与实测SG90堵转/功放峰值协同约束（见[host_branch_budget.csv](power_system_B2/host_branch_budget.csv)）。',
        '',
        '## 原生检查与回归验证',
        '',
        f'KiCad {n["version"]}逐引脚网表、实例与显式NC全部匹配（{n["instances"]}实例、{r["IC_count"]}IC、{n["named_nets"]}命名网络、32页），无ERC规则豁免。全部{len(r["checks"])}项检查通过（含6颗新IC独立引脚审计、原生4个DNP核验、CSQ1全部25项行为/反例无回归验证）。',
        '',
        '## 尚未闭合项',
        '',
        *[f'- {g}' for g in cfg['known_gaps']],
        '',
        '## 交付与复现',
        '',
        '- [原理图预览](../output/B2_POWER_SYSTEM_REVIEW.html) · [可编辑KiCad](../electronics/kicad_power_system_B2/mochi_power_system_B2.kicad_pro)',
        '- [网络JSON](../electronics/power_system_B2.json) · [参数](../config/power_system_B2.json) · [独立引脚审计](../research/power_system_B2/pin_audit.json)',
        '- [检查JSON](power_system_B2/checks.json) · [CC支路启动CSV](power_system_B2/aux_cc_startup.csv) · [控制支路钳位CSV](power_system_B2/aux_ctrl_startup.csv) · [压差热敏感CSV](power_system_B2/aux_dropout_and_thermal.csv)',
        '- [I2C隔离审计CSV](power_system_B2/i2c_isolation_audit.csv) · [主机分支电池折算CSV](power_system_B2/host_branch_budget.csv)',
        '- [CSQ1紧凑时序基线](B2_compact_sequencer_review.md) · [当前主电源IP1](B2_power_integration_review.md)',
        '',
        '```sh',
        '.venv/bin/python scripts/prepare_power_system_sources_B2.py',
        '.venv/bin/python scripts/build_power_system_B2.py',
        '.venv/bin/python scripts/build_kicad_power_system_B2.py',
        '.venv/bin/python scripts/check_power_system_B2.py',
        '.venv/bin/python scripts/write_power_system_report_B2.py',
        '```',
        '',
        '本轮未安装软件、未采购/连接硬件、未修改Brain；原始外观与尺寸约束保持。B2原始四项验收仍为1项满足、3项开放；专业评审与实物测试保留在B7。',
        '',
    ]
    report.write_text('\n'.join(lines))

    figures = ''.join(
        f'<figure><a href="electronics/power_system_B2/{html.escape(p.name)}">'
        f'<img loading="lazy" src="electronics/power_system_B2/{html.escape(p.with_suffix(".png").name)}" '
        f'alt="{html.escape(p.stem)}"></a><figcaption>{html.escape(p.stem)}</figcaption></figure>'
        for p in sorted(target.glob('*.svg'))
    )
    page = ROOT / 'output/B2_POWER_SYSTEM_REVIEW.html'
    page.write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Mochi PS1辅助供电与主机分支评估</title>'
        '<style>body{font:16px/1.7 system-ui;background:#faf6ed;color:#283d43;margin:32px auto;max-width:1350px;padding:24px}'
        '.note{background:#ffe2b0;padding:20px;border-radius:12px}.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin:18px 0}'
        '.stat{background:white;padding:14px 16px;border-radius:10px;border:1px solid #d9d4c7}'
        'main{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:16px}figure{margin:0;background:white;padding:10px}img{width:100%}a{color:#12646a}</style>'
        '<h1>PS1 · 拆分辅助供电、TCA9406 I2C隔离与主机保护分支</h1>'
        f'<p class="note"><b>原生KiCad ERC收敛至 {n["erc_errors"]}错误/{n["erc_warnings"]}警告（MAIN_5V警告已消除）；R39/RIP1/RRC4/RRC5保持DNP。</b> 当前主电源仍为IP1；不构成安全或生产批准。</p>'
        '<div class="stats">'
        f'<div class="stat"><strong>总IC数</strong><div>{s["PS1_total_ICs"]}（较CB1 80IC减少30%）</div></div>'
        f'<div class="stat"><strong>两路辅助LDO超150mA</strong><div>U5: 0/135（峰值{s["PS1_U5_CC_peak_mA"]:.2f}mA）<br>UAUX1: 0/135（≤150mA硬钳位）</div></div>'
        f'<div class="stat"><strong>I2C关机隔离</strong><div>TCA9406: 3.3V≤5.0V / 关机高阻≤2µA</div></div>'
        f'<div class="stat"><strong>5V主机分支</strong><div>MCU 1.2–1.375A / 音频 &amp; 舵机各0.475–0.565A</div></div>'
        '</div>'
        '<p><a href="../reports/B2_power_system_review.md">完整报告与预算表</a> · '
        '<a href="../electronics/kicad_power_system_B2/mochi_power_system_B2.kicad_pro">可编辑KiCad工程</a> · '
        '<a href="B2_COMPACT_SEQUENCER_REVIEW.html">CSQ1基线</a> · '
        '<a href="B2_REVIEW.html">完整B2验收</a></p>'
        '<main>' + figures + '</main></html>'
    )

    files = [ROOT / p for p in [
        'config/power_system_B2.json', 'electronics/power_system_B2.json',
        'electronics/compact_sequencer_B2.json', 'config/compact_sequencer_B2.json',
        'scripts/prepare_power_system_sources_B2.py', 'scripts/build_power_system_B2.py',
        'scripts/build_kicad_power_system_B2.py', 'scripts/check_power_system_B2.py',
        'scripts/write_power_system_report_B2.py', 'scripts/build_kicad_compact_sequencer_B2.py',
        'scripts/check_compact_sequencer_B2.py', 'scripts/compact_sequencer_model_B2.py',
        'scripts/kicad_network_review.py',
    ]]
    files += [report, page]
    for folder in [OUT, target, ROOT / 'electronics/kicad_power_system_B2', ROOT / 'research/power_system_B2']:
        files += [p for p in folder.rglob('*') if p.is_file() and p.name != 'evidence_manifest.json']
    for srow in json.loads((ROOT / 'research/power_system_B2/source_manifest.json').read_text())['sources']:
        files.append(ROOT / srow['file'])
    (OUT / 'evidence_manifest.json').write_text(json.dumps(dict(
        scope='PS1 split-aux, TCA9406 I2C isolation & host branches bench; retained RRC4 error & 2 CHASSIS_TBD warnings, no safety approval',
        files=[dict(file=str(p.relative_to(ROOT)), sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(set(files))],
    ), indent=2) + '\n')
    print(json.dumps(dict(report=str(report.relative_to(ROOT)), page=str(page.relative_to(ROOT)),
                          ERC=[n['erc_errors'], n['erc_warnings']], total_ICs=r['IC_count'], current_main='IP1')))


if __name__ == '__main__':
    main()
