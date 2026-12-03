#!/usr/bin/env python3
"""Publish CSQ1 compact sequencer convergence report, schematic previews, and evidence manifest."""
import hashlib
import html
import json
import os
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'reports/compact_sequencer_B2'


def main():
    cfg = json.loads((ROOT / 'config/compact_sequencer_B2.json').read_text())
    r = json.loads((OUT / 'checks.json').read_text())
    n = r['native']
    cmp = r['comparison_vs_CB1']
    assert r['status'] == 'CHECKS_PASS_DESIGN_OPEN'
    assert n['network_sha256'] == hashlib.sha256((ROOT / 'electronics/compact_sequencer_B2.json').read_bytes()).hexdigest()

    target = ROOT / 'output/electronics/compact_sequencer_B2'
    runtime = Path.home() / '.cache/codex-runtimes/codex-primary-runtime/dependencies/node'
    env = os.environ.copy()
    env['NODE_PATH'] = str(runtime / 'node_modules')
    subprocess.run(
        [str(runtime / 'bin/node'), str(ROOT / 'scripts/render_kicad_previews_B22.cjs'), str(target)],
        cwd=ROOT, env=env, capture_output=True, text=True, check=True, timeout=180,
    )

    report = ROOT / 'reports/B2_compact_sequencer_review.md'
    reg_rows = [
        f'| `{k}` | `{v}` |'
        for k, v in cfg['sequencer']['registers'].items()
    ]
    ch_rows = [
        f'| Ch{ch["ch"]} | `{ch["source_rail"]}` | `{ch["range"]}` | `{ch["v_threshold_hex"]}` | {ch["seq_up_pos"]} (async={ch["async_on_off"]}) | `{ch["en_net"] or "NC"}` | `{ch["ton_timers_hex"]}` |'
        for ch in cfg['sequencer']['channels']
    ]
    sc_rows = [
        f'| {sc["scenario"]} | {"满足模型性质" if sc["passed"] else "失败"} |'
        for sc in r['scenarios']
    ]

    lines = [
        f'# B2紧凑时序收敛与双路径控制评估 · CSQ1 · {cfg["date"]}',
        '',
        '**CSQ1是独立的LTC2937紧凑收敛分支，当前主电源仍为IP1。R39、RIP1、RRC4与RRC5全部保持DNP，缺省装配禁止运行、禁止供电、禁止充电及禁止低电池恢复充电。B2仍未验收。**',
        '',
        '## 架构收敛结果（CB1 80IC → CSQ1 50IC）',
        '',
        '用1颗`LTC2937IUHE#PBF`（5×6mm QFN-28，归档官方资料`BR02` Rev. B）加16颗外部安全/本地确认/恢复隔离逻辑替代原`CM1+CS1+IP1`的47颗分立充控IC，叠加保留的B2.4基础32IC及`TPS2116`（1IC）后，全图从CB1的80IC/40页收敛至**50IC/28页/229实例**，总IC减少30颗（-37.5%），充控子系统从47IC降至17IC（-63.8%）。',
        '',
        '| 指标 | CB1（分立80IC分支） | CSQ1（LTC2937收敛分支） | 变化 |',
        '|---|---:|---:|---:|',
        f'| 总IC数 | {cmp["CB1_total_ICs"]} | {cmp["CSQ1_total_ICs"]} | -{cmp["IC_reduction"]}（-{cmp["IC_reduction_pct"]}%） |',
        f'| AON控制域IC数 | {cmp["CB1_AON_ICs"]} | {cmp["CSQ1_AON_ICs"]} | -{cmp["CB1_AON_ICs"] - cmp["CSQ1_AON_ICs"]} |',
        f'| LVC非电源轨信号输入端点 | {cmp["CB1_nonrail_LVC_inputs"]} | {cmp["CSQ1_nonrail_LVC_inputs"]} | -{cmp["CB1_nonrail_LVC_inputs"] - cmp["CSQ1_nonrail_LVC_inputs"]} |',
        f'| MUX+迁移控制域标称电容 | {cmp["CB1_mux_load_cap_uF"]:.2f} µF | {cmp["CSQ1_mux_load_cap_uF"]:.2f} µF | -{cmp["CB1_mux_load_cap_uF"] - cmp["CSQ1_mux_load_cap_uF"]:.2f} µF |',
        f'| USB选中稳态压力范围（同口径） | {cmp["CB1_USB_pressure_mA"][0]:.2f}–{cmp["CB1_USB_pressure_mA"][1]:.2f} mA | {cmp["CSQ1_USB_pressure_mA"][0]:.2f}–{cmp["CSQ1_USB_pressure_mA"][1]:.2f} mA | 峰值下降 {cmp["CB1_USB_pressure_mA"][1] - cmp["CSQ1_USB_pressure_mA"][1]:.2f} mA |',
        f'| 启动压力峰值（135组） | {cmp["CB1_startup_max_mA"]:.1f} mA | {cmp["CSQ1_startup_max_mA"]:.1f} mA | -{cmp["CB1_startup_max_mA"] - cmp["CSQ1_startup_max_mA"]:.1f} mA |',
        f'| 超过原TLV704 150mA额定值组数 | {cmp["CB1_startup_over_150mA_rows"]} / 135 | {cmp["CSQ1_startup_over_150mA_rows"]} / 135 | -{cmp["CB1_startup_over_150mA_rows"] - cmp["CSQ1_startup_over_150mA_rows"]}（**仍未清零**） |',
        '',
        '## 关键工程闭合与显式保留边界',
        '',
        '1. **LTC2937供电与I2C地址隔离**：按手册第4页及图7低压模式，将`VPWR`（2脚）与`VDD`（3脚）并联接`AON_CTRL_CANDIDATE`（2.9–5.5V范围，V6直接监督2.90–4.40V）。因LTC2937全局地址`0x36`与电量计`MAX17048`（`0x36`）冲突，且不允许ESP32向时序器发送`CLEAR`/配置命令，本设计将`SCL`/`SDA`设为独立工装烧录网络（`ASEL=H/H/L → 0x4F`），`WP`（22脚）与`MARGB`（1脚）硬件上拉锁定，且寄存器`ON_OFF_CONTROL=0x0024`关闭`i2c_on_off_mask`（软件无法启动充电）。',
        '2. **外部防自启本地确认护圈**：手册第37页说明若`ON`引脚在上电时为高，LTC2937可自动启动时序。因此保留外部`TPS3808G30`上电复位 + `OFF_SEEN` SR锁存 + `SN74LVC1G74`上升沿触发器驱动`UL1`的`ON`脚，确保上电或掉压恢复时若本地开关一直处于ON，绝不自动启动充电；任意故障拉低`FAULTB`即清零锁存，必须人为完成`OFF→ON`并满足放电阈值（`discharge_start=1`）后才可重启。',
        '3. **运行欠压与恢复资格分离（闭合RC1阻断#2的结构耦合）**：保留5处真实电池端点在`VBAT_PROT`，`RUN_ALLOW_HW`继续严格依赖真实电池`UV_RUN_OK_N`；充电健康链改接`CHG_BATT_QUAL_OK = UV_RUN_OK_N OR RECOVERY_BUILD_AUTH(RRC5 DNP)`。缺省装配`RRC5=DNP`，死电池仍被物理阻断；仅在明确标注的测试夹具中才验证`VBAT=0V`时由USB优先MUX供电的恢复请求路径，且`pack_recovery_evidence_complete`仍为`false`。',
        '4. **独立第二切断路径**：外部物理健康汇总`EXT_HEALTH_OK`（电池资格、包/机芯温控、开关环路、OVP/ILIM故障、独立`TLV6700` CC源资格）一方面经开漏反相器`UCSQ6`拉低`UL1`的`FAULTB`（立即触发0重试关断），另一方面与`RIP1`（DNP）独立相与在`EN3/EN4/EN5`输出后端，即使`UL1`的`FAULTB`或`ENn`卡高仍可立即切断三路使能。',
        '5. **辅助源结论（诚实未批准）**：尽管收敛后AON IC从72降至42、启动超150mA组数从36降至21，**135组启动压力中仍有21组超过原TLV704的150mA额定值（最高193.3mA，主要来自0.5ms陡升假设下对14.2µF+2.2µF电容充电）**。因此仍**暂不批准**由单颗TLV704带起整个迁移控制域，后续需在独立限流软启动辅助源或进一步压缩B2.4运行侧分立逻辑后再重核。',
        '',
        '## LTC2937寄存器映像与通道边界',
        '',
        '5V三路分压采用`40.2kΩ / 10.0kΩ`（±1%，戴维南等效电阻`' + f'{r["divider_thevenin_ohm"]}Ω < 100kΩ`' + f'）；在24V原始VBUS故障下引脚电压约`{r["vbus_24v_divider_pin_V"]}V < 6.0V`绝对最大值（超过30.1V仍需上游`VBUS_TVS`钳位，未闭合）。完整最坏容差表见[threshold_corners.csv](compact_sequencer_B2/threshold_corners.csv)。',
        '',
        '| 寄存器 | 十六进制值 |',
        '|---|---|',
        *reg_rows,
        '',
        '| 通道 | 监测轨 | 量程 | 阈值字 | 上电位置 | 输出引脚 | TON定时器 |',
        '|---|---|---|---|---|---|---|',
        *ch_rows,
        '',
        '## 原生KiCad检查与理想行为验证',
        '',
        f'KiCad {n["version"]}逐引脚检查：{n["instances"]}实例、{r["IC_count"]}IC、{n["named_nets"]}命名网络、28页，网表/实例/显式NC全匹配，无规则豁免。ERC为**{n["erc_errors"]}错误/{n["erc_warnings"]}警告**——唯一错误为`RRC4`保持DNP导致的控制域未驱动，4条警告继承自原主负载/机壳未闭合接口。原生网表确认4个DNP连接：`R39`、`RIP1`、`RRC4`、`RRC5`。',
        '',
        f'全部{len(r["checks"])}项声明检查通过（含29脚独立pin_audit、18组LTC2937时序角扫描、128行输出使能切集与{len(r["scenarios"])}项场景/反例验证）。模型不是SPICE、不包含亚毫秒竞争或温升实测。',
        '',
        '| 场景 / 反例 | 声明性质 |',
        '|---|---|',
        *sc_rows,
        '',
        '## 尚未闭合项',
        '',
        *[f'- {g}' for g in cfg['known_gaps']],
        '',
        '## 交付与复现',
        '',
        '- [原理图预览](../output/B2_COMPACT_SEQUENCER_REVIEW.html) · [可编辑KiCad](../electronics/kicad_compact_sequencer_B2/mochi_compact_sequencer_B2.kicad_pro)',
        '- [网络JSON](../electronics/compact_sequencer_B2.json) · [参数](../config/compact_sequencer_B2.json) · [独立引脚审计](../research/compact_sequencer_B2/pin_audit.json)',
        '- [检查JSON](compact_sequencer_B2/checks.json) · [阈值容差CSV](compact_sequencer_B2/threshold_corners.csv) · [时序扫描CSV](compact_sequencer_B2/timing_corners.csv) · [使能切集CSV](compact_sequencer_B2/enable_cutset.csv)',
        '- [电流压力CSV](compact_sequencer_B2/current_pressure.csv) · [启动压力CSV](compact_sequencer_B2/startup_pressure.csv) · [LDO热压力CSV](compact_sequencer_B2/LDO_thermal_pressure.csv)',
        '- [当前主电源IP1](B2_power_integration_review.md) · [CB1控制域对比基线](B2_control_domain_review.md)',
        '',
        '```sh',
        '.venv/bin/python scripts/prepare_compact_sources_B2.py',
        '.venv/bin/python scripts/build_compact_sequencer_B2.py',
        '.venv/bin/python scripts/build_kicad_compact_sequencer_B2.py',
        '.venv/bin/python scripts/check_compact_sequencer_B2.py',
        '.venv/bin/python scripts/write_compact_sequencer_report_B2.py',
        '```',
        '',
        '本轮未安装软件、未采购/连接硬件、未修改Brain；原始外观与尺寸约束保持。B2原始四项验收仍为1项满足、3项开放；专业评审与实物测试保留在B7。',
        '',
    ]
    report.write_text('\n'.join(lines))

    figures = ''.join(
        f'<figure><a href="electronics/compact_sequencer_B2/{html.escape(p.name)}">'
        f'<img loading="lazy" src="electronics/compact_sequencer_B2/{html.escape(p.with_suffix(".png").name)}" '
        f'alt="{html.escape(p.stem)}"></a><figcaption>{html.escape(p.stem)}</figcaption></figure>'
        for p in sorted(target.glob('*.svg'))
    )
    page = ROOT / 'output/B2_COMPACT_SEQUENCER_REVIEW.html'
    page.write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Mochi CSQ1紧凑时序收敛评估</title>'
        '<style>body{font:16px/1.7 system-ui;background:#faf6ed;color:#283d43;margin:32px auto;max-width:1350px;padding:24px}'
        '.note{background:#ffe2b0;padding:20px;border-radius:12px}.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:12px;margin:18px 0}'
        '.stat{background:white;padding:14px 16px;border-radius:10px;border:1px solid #d9d4c7}'
        'main{display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:16px}figure{margin:0;background:white;padding:10px}img{width:100%}a{color:#12646a}</style>'
        '<h1>CSQ1 · LTC2937紧凑时序收敛与双路径评估</h1>'
        f'<p class="note"><b>独立收敛分支保留ERC {n["erc_errors"]}错误/{n["erc_warnings"]}警告；R39、RIP1、RRC4、RRC5保持DNP。</b> 当前主电源仍为IP1；不代表恢复充电或辅助源选型冻结。</p>'
        '<div class="stats">'
        f'<div class="stat"><strong>总IC收敛</strong><div>CB1 {cmp["CB1_total_ICs"]} → CSQ1 {cmp["CSQ1_total_ICs"]} (-{cmp["IC_reduction_pct"]}%)</div></div>'
        f'<div class="stat"><strong>AON控制IC</strong><div>{cmp["CB1_AON_ICs"]} → {cmp["CSQ1_AON_ICs"]}</div></div>'
        f'<div class="stat"><strong>稳态USB压力</strong><div>{cmp["CSQ1_USB_pressure_mA"][0]:.2f}–{cmp["CSQ1_USB_pressure_mA"][1]:.2f} mA (CB1最高{cmp["CB1_USB_pressure_mA"][1]:.2f} mA)</div></div>'
        f'<div class="stat"><strong>启动超150mA组数</strong><div>{cmp["CB1_startup_over_150mA_rows"]} → {cmp["CSQ1_startup_over_150mA_rows"]} / 135 (仍待辅助源闭合)</div></div>'
        '</div>'
        '<p><a href="../reports/B2_compact_sequencer_review.md">完整报告与寄存器表</a> · '
        '<a href="../electronics/kicad_compact_sequencer_B2/mochi_compact_sequencer_B2.kicad_pro">可编辑KiCad工程</a> · '
        '<a href="B2_CONTROL_DOMAIN_REVIEW.html">CB1对比基线</a> · '
        '<a href="B2_REVIEW.html">完整B2验收</a></p>'
        '<main>' + figures + '</main></html>'
    )

    files = [ROOT / p for p in [
        'config/compact_sequencer_B2.json', 'electronics/compact_sequencer_B2.json',
        'electronics/power_network_B24.json', 'electronics/recovery_B2.json',
        'scripts/prepare_compact_sources_B2.py', 'scripts/build_compact_sequencer_B2.py',
        'scripts/build_kicad_compact_sequencer_B2.py', 'scripts/compact_sequencer_model_B2.py',
        'scripts/check_compact_sequencer_B2.py', 'scripts/write_compact_sequencer_report_B2.py',
        'scripts/build_kicad_power_integration_B2.py', 'scripts/build_kicad_power_B24.py',
        'scripts/build_kicad_power_B23.py', 'scripts/build_kicad_power_B22.py',
        'scripts/kicad_network_review.py',
    ]]
    files += [report, page]
    for folder in [OUT, target, ROOT / 'electronics/kicad_compact_sequencer_B2', ROOT / 'research/compact_sequencer_B2']:
        files += [p for p in folder.rglob('*') if p.is_file() and p.name != 'evidence_manifest.json']
    for s in json.loads((ROOT / 'research/compact_sequencer_B2/source_manifest.json').read_text())['sources']:
        files.append(ROOT / s['file'])
    (OUT / 'evidence_manifest.json').write_text(json.dumps(dict(
        scope='CSQ1 compact LTC2937 convergence bench; retained RRC4 ERC error, no safety or auxiliary-source approval',
        files=[dict(file=str(p.relative_to(ROOT)), sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(set(files))],
    ), indent=2) + '\n')
    print(json.dumps(dict(report=str(report.relative_to(ROOT)), page=str(page.relative_to(ROOT)),
                          ERC=[n['erc_errors'], n['erc_warnings']], total_ICs=r['IC_count'], current_main='IP1')))


if __name__ == '__main__':
    main()
