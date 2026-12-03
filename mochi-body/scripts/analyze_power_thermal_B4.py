#!/usr/bin/env python3
"""B4-TH1: Coupled PS1 + B3-CD1 steady, transient, blockage-degraded, fault-heating & voltage-sag analysis."""
import csv
import hashlib
import html
import itertools
import json
import os
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("XDG_CACHE_HOME", str(ROOT / ".cache"))
os.environ.setdefault("MPLCONFIGDIR", str(ROOT / ".cache/matplotlib"))

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def node_heat_W(cfg, state, tier):
    ps = cfg["ps1_efficiency_and_losses"]
    bat = cfg["battery_model"]
    r_tot = bat["R_cell_ohm"][tier] + bat["R_pcm_wire_ohm"][tier]
    if state == "off_charge":
        vbus = ps["vbus_charge_V"]
        i_in = ps["usb_input_current_A"]
        i_aux = ps["aux_usb_steady_A"][tier]
        eff = ps["bq25895_eff"][tier]
        p_in = vbus * i_in
        p_chg_loss = p_in * (1.0 - eff)
        p_efuse_ilim = (i_in ** 2) * (ps["efuse_ron_ohm"] + ps["tps2553_ron_ohm"])
        p_aux_ldo = max(0.0, vbus - 3.3) * i_aux + 3.3 * i_aux  # LDO + control ICs stay on power_pcb
        i_bat = (p_in * eff) / 3.8
        p_bat_joule = (i_bat ** 2) * r_tot
        return dict(battery=p_bat_joule, power_pcb=p_chg_loss + p_efuse_ilim + p_aux_ldo, logic_boost=0.0, shell=0.0)
    else:
        i_5v = ps["host_5V_load_A"][state][tier]
        p_5v = 5.0 * i_5v
        eff = ps["pololu_boost_eff"][tier]
        p_boost_loss = p_5v * (1.0 / eff - 1.0)
        i_bat = (p_5v / eff) / 3.7
        p_bat_joule = (i_bat ** 2) * r_tot
        p_path_loss = (i_bat ** 2) * ps["efuse_ron_ohm"] + (i_5v ** 2) * ps["tps2553_ron_ohm"]
        p_logic_heat = p_5v * (1.0 - (ps["speaker_acoustic_fraction_out"] if state == "voice" else 0.0))
        return dict(battery=p_bat_joule, power_pcb=p_path_loss, logic_boost=p_boost_loss + p_logic_heat, shell=0.0)


def build_conductance_matrix(cfg, tier, vent_mode):
    tn = cfg["thermal_network"]
    nodes = tn["nodes"]
    idx = {n: i for i, n in enumerate(nodes)}
    G = np.zeros((len(nodes), len(nodes)))
    g_amb = np.zeros(len(nodes))
    for a, b, g in tn["internal_edges_W_per_K"][tier]:
        ia, ib = idx[a], idx[b]
        G[ia, ia] += g
        G[ib, ib] += g
        G[ia, ib] -= g
        G[ib, ia] -= g
    g_amb[idx["shell"]] += tn["shell_to_ambient_W_per_K"][tier]
    for n, g in tn["extra_vent_conductance_W_per_K"][vent_mode].items():
        g_amb[idx[n]] += g
    for i in range(len(nodes)):
        G[i, i] += g_amb[i]
    return G, g_amb


def solve_steady(cfg, ambient, state, vent_mode, tier, extra_W=None):
    tn = cfg["thermal_network"]
    nodes = tn["nodes"]
    G, g_amb = build_conductance_matrix(cfg, tier, vent_mode)
    q = node_heat_W(cfg, state, tier)
    if extra_W:
        for k, v in extra_W.items():
            q[k] += v
    rhs = np.array([q[n] + g_amb[i] * ambient for i, n in enumerate(nodes)])
    T = np.linalg.solve(G, rhs)
    return {n: float(T[i]) for i, n in enumerate(nodes)}, q


def simulate_transient(cfg, ambient, state, vent_mode, tier, extra_W=None):
    tn = cfg["thermal_network"]
    nodes = tn["nodes"]
    G, g_amb = build_conductance_matrix(cfg, tier, vent_mode)
    C = np.array([tn["capacitance_J_per_K"][n] for n in nodes])
    q = node_heat_W(cfg, state, tier)
    if extra_W:
        for k, v in extra_W.items():
            q[k] += v
    qvec = np.array([q[n] for n in nodes])
    dt = cfg["transient"]["dt_s"]
    steps = int(cfg["transient"]["duration_s"] / dt)
    # Implicit backward Euler: (diag(C)/dt + G) T_{k+1} = diag(C)/dt * T_k + q + g_amb * ambient
    A = np.diag(C / dt) + G
    T = np.full(len(nodes), ambient, dtype=float)
    times = [0.0]
    hist = {n: [ambient] for n in nodes}
    for s in range(1, steps + 1):
        rhs = (C / dt) * T + qvec + g_amb * ambient
        T = np.linalg.solve(A, rhs)
        times.append(s * dt / 60.0)  # minutes
        for i, n in enumerate(nodes):
            hist[n].append(float(T[i]))
    return times, hist


def main():
    cfg_path = ROOT / "config/power_thermal_B4.json"
    cfg = json.loads(cfg_path.read_text())
    out_rep = ROOT / "reports/power_thermal_B4"
    out_img = ROOT / "output/thermal_B4_TH1"
    out_rep.mkdir(parents=True, exist_ok=True)
    out_img.mkdir(parents=True, exist_ok=True)

    def writecsv(file, rows):
        with (out_rep / file).open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)

    # 1. Full 81-scenario steady-state thermal matrix (3 amb x 3 state x 3 vent x 3 tier)
    steady_rows = []
    for amb, state, vent, tier in itertools.product(
        cfg["ambient_C"], cfg["states"], cfg["ventilation_modes"], cfg["uncertainty_tiers"]
    ):
        T, q = solve_steady(cfg, amb, state, vent, tier)
        bat_over_45 = (state == "off_charge" and T["battery"] > cfg["battery_model"]["charge_temp_limit_C"])
        core_over_60 = max(T["power_pcb"], T["logic_boost"]) > cfg["battery_model"]["core_warning_C"]
        steady_rows.append(dict(
            ambient_C=amb, state=state, ventilation=vent, tier=tier,
            total_heat_W=round(sum(q.values()), 3),
            T_battery_C=round(T["battery"], 2),
            T_power_pcb_C=round(T["power_pcb"], 2),
            T_logic_boost_C=round(T["logic_boost"], 2),
            T_shell_C=round(T["shell"], 2),
            off_charge_bat_over_45C=bat_over_45,
            core_over_60C=core_over_60,
        ))
    writecsv("steady_thermal_matrix.csv", steady_rows)

    # 2. Fault thermal matrix (at 35C, nominal_12mm & worst_insulated, sealed vs vent_blocked_degraded)
    fault_rows = []
    for fsc in cfg["fault_scenarios"]:
        base_state = "voice" if "SERVO" in fsc["id"] else "off_charge"
        for tier in ("nominal_12mm", "worst_insulated"):
            for vent in ("sealed", "vent_blocked_degraded"):
                T, q = solve_steady(cfg, 35.0, base_state, vent, tier, extra_W=fsc["extra_W"])
                times, hist = simulate_transient(cfg, 35.0, base_state, vent, tier, extra_W=fsc["extra_W"])
                t_at_15m = {n: round(hist[n][90], 2) for n in cfg["thermal_network"]["nodes"]}
                t_at_60m = {n: round(hist[n][360], 2) for n in cfg["thermal_network"]["nodes"]}
                fault_rows.append(dict(
                    fault_id=fsc["id"], tier=tier, ventilation=vent,
                    total_heat_W=round(sum(q.values()), 3),
                    T_bat_15m_C=t_at_15m["battery"], T_bat_60m_C=t_at_60m["battery"], T_bat_steady_C=round(T["battery"], 2),
                    T_hot_15m_C=max(t_at_15m["power_pcb"], t_at_15m["logic_boost"]),
                    T_hot_steady_C=round(max(T["power_pcb"], T["logic_boost"]), 2),
                ))
    writecsv("fault_thermal_matrix.csv", fault_rows)

    # 3. Simultaneous peak current & voltage sag audit
    bat = cfg["battery_model"]
    ps = cfg["ps1_efficiency_and_losses"]
    load_profiles = [
        ("idle_nominal", 0.22),
        ("voice_nominal", 0.68),
        ("voice_plus_servo_peak", 1.35),
        ("ps1_3branch_ilim_sum_fault", 2.505),
    ]
    sag_rows = []
    for vocv, tier, (pname, i5v) in itertools.product(bat["v_ocv_sag_V"], cfg["uncertainty_tiers"], load_profiles):
        eff = ps["pololu_boost_eff"][tier]
        r_tot = bat["R_cell_ohm"][tier] + bat["R_pcm_wire_ohm"][tier]
        # Solve quadratic V_term * I_bat = P_in => I_bat = (V_ocv - sqrt(V_ocv^2 - 4*R*P_in)) / (2*R)
        p_in = (5.0 * i5v) / eff
        disc = vocv ** 2 - 4.0 * r_tot * p_in
        if disc < 0:
            i_bat, v_term, collapse = 99.0, 0.0, True
        else:
            i_bat = (vocv - np.sqrt(disc)) / (2.0 * r_tot)
            v_term = vocv - i_bat * r_tot
            collapse = False
        sag_rows.append(dict(
            V_ocv_V=vocv, tier=tier, profile=pname, load_5V_A=i5v,
            boost_eff=eff, R_total_ohm=r_tot, I_bat_A=round(float(i_bat), 3),
            V_bat_loaded_V=round(float(v_term), 3),
            exceeds_3A_pack=bool(i_bat > bat["continuous_discharge_A"]),
            trips_3V_UV_run=bool(v_term < bat["uv_run_cutoff_V"] or collapse),
        ))
    writecsv("peak_sag_matrix.csv", sag_rows)

    # 4. Generate 3 engineering plots
    # Plot 1: Steady-state peak temperatures vs Ambient (nominal_12mm vs worst_insulated, sealed vs natural_vented)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), facecolor="#faf8f3")
    for ax, st_name, title in [
        (axes[0], "off_charge", "Off-State Charge (0.75A USB): Battery Node Temp"),
        (axes[1], "voice", "Voice Active: Logic/Boost & Battery Node Temp"),
    ]:
        ax.set_facecolor("#ffffff")
        for vent, ls in [("sealed", "-"), ("natural_vented", "--"), ("vent_blocked_degraded", ":")]:
            for tier, col in [("nominal_12mm", "#2a7b6f"), ("worst_insulated", "#c4563a")]:
                xs = cfg["ambient_C"]
                key = "T_battery_C" if st_name == "off_charge" else "T_logic_boost_C"
                ys = [next(r[key] for r in steady_rows if r["ambient_C"] == x and r["state"] == st_name and r["ventilation"] == vent and r["tier"] == tier) for x in xs]
                ax.plot(xs, ys, marker="o", linestyle=ls, color=col, lw=1.8, label=f"{tier}/{vent}")
        if st_name == "off_charge":
            ax.axhline(45.0, color="#aa2222", lw=1.5, ls="-.", label="45°C Charge Limit")
        else:
            ax.axhline(60.0, color="#aa2222", lw=1.5, ls="-.", label="60°C Linear Caution")
        ax.set_title(title, fontsize=11)
        ax.set_xlabel("Ambient (°C)")
        ax.set_ylabel("Conditional Node Temp (°C)")
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=7.5, loc="upper left")
    fig.suptitle("B4-TH1 Conditional Steady-State Thermal Sensitivity (Unvalidated Lumped Model)", fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(out_img / "steady_vs_ambient.png", dpi=140)
    plt.close(fig)

    # Plot 2: 2-hour transient curves at 35C (nominal_12mm & worst_insulated)
    fig, axes = plt.subplots(1, 2, figsize=(12, 4.8), facecolor="#faf8f3")
    for ax, st_name, node_k, limit_y, title in [
        (axes[0], "off_charge", "battery", 45.0, "35°C Off-Charge Transient (Battery Node)"),
        (axes[1], "voice", "logic_boost", 60.0, "35°C Voice Active Transient (Logic/Boost Node)"),
    ]:
        ax.set_facecolor("#ffffff")
        for tier, col in [("nominal_12mm", "#2a7b6f"), ("worst_insulated", "#c4563a")]:
            for vent, ls in [("natural_vented", "--"), ("sealed", "-"), ("vent_blocked_degraded", ":")]:
                ts, hist = simulate_transient(cfg, 35.0, st_name, vent, tier)
                ax.plot(ts, hist[node_k], color=col, ls=ls, lw=1.8, label=f"{tier}/{vent}")
        ax.axhline(limit_y, color="#aa2222", lw=1.4, ls="-.")
        ax.set_title(title, fontsize=11)
        ax.set_xlabel("Time (minutes)")
        ax.set_ylabel("Conditional Temp (°C)")
        ax.grid(True, alpha=0.3)
        ax.legend(fontsize=7.5)
    fig.suptitle("B4-TH1 2-Hour Transient Thermal Response at 35°C Ambient", fontsize=12, fontweight="bold")
    fig.tight_layout()
    fig.savefig(out_img / "transient_35C_profiles.png", dpi=140)
    plt.close(fig)

    # Plot 3: Battery voltage sag vs 3.0V UV cutoff at nominal_12mm (140mOhm) & worst_insulated (240mOhm)
    fig, ax = plt.subplots(figsize=(8.5, 4.8), facecolor="#faf8f3")
    ax.set_facecolor("#ffffff")
    for tier, ls in [("nominal_12mm", "-"), ("worst_insulated", "--")]:
        for pname, col in [("voice_nominal", "#2a7b6f"), ("voice_plus_servo_peak", "#d4882a"), ("ps1_3branch_ilim_sum_fault", "#b8352b")]:
            xs = bat["v_ocv_sag_V"]
            ys = [next(r["V_bat_loaded_V"] for r in sag_rows if r["V_ocv_V"] == x and r["tier"] == tier and r["profile"] == pname) for x in xs]
            ax.plot(xs, ys, marker="s", ls=ls, color=col, lw=1.8, label=f"{pname} ({tier})")
    ax.axhline(3.0, color="#aa2222", lw=1.6, ls="-.", label="U7 UV_RUN Cutoff (3.0V)")
    ax.set_title("B4-TH1 Loaded Battery Terminal Voltage vs OCV (PS1 Boost + Cell/PCM Impedance)")
    ax.set_xlabel("Battery OCV (V)")
    ax.set_ylabel("Loaded Battery Voltage VBAT_PROT (V)")
    ax.grid(True, alpha=0.3)
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(out_img / "peak_voltage_sag.png", dpi=140)
    plt.close(fig)

    # Summarize risk counters
    off_over_45 = sum(r["off_charge_bat_over_45C"] for r in steady_rows)
    core_over_60 = sum(r["core_over_60C"] for r in steady_rows)
    nom_35_off_sealed = next(r for r in steady_rows if r["ambient_C"] == 35.0 and r["state"] == "off_charge" and r["ventilation"] == "sealed" and r["tier"] == "nominal_12mm")
    worst_35_off_sealed = next(r for r in steady_rows if r["ambient_C"] == 35.0 and r["state"] == "off_charge" and r["ventilation"] == "sealed" and r["tier"] == "worst_insulated")
    nom_35_voice_sealed = next(r for r in steady_rows if r["ambient_C"] == 35.0 and r["state"] == "voice" and r["ventilation"] == "sealed" and r["tier"] == "nominal_12mm")
    worst_35_voice_sealed = next(r for r in steady_rows if r["ambient_C"] == 35.0 and r["state"] == "voice" and r["ventilation"] == "sealed" and r["tier"] == "worst_insulated")
    f1_nom = next(r for r in fault_rows if r["fault_id"] == "F1_SERVO_STALL_CLAMP" and r["tier"] == "nominal_12mm" and r["ventilation"] == "sealed")
    sag_uv_trips = sum(r["trips_3V_UV_run"] for r in sag_rows if r["profile"] != "ps1_3branch_ilim_sum_fault")

    checks_list = [
        dict(check="81 steady-state scenarios (3 amb x 3 states x 3 vents x 3 tiers) computed", passed=len(steady_rows) == 81),
        dict(check="12 fault steady/transient scenarios computed", passed=len(fault_rows) == 12),
        dict(check="48 peak voltage-sag corners computed", passed=len(sag_rows) == 48),
        dict(check="35C nominal_12mm sealed off_charge stays below 45C charge limit", passed=nom_35_off_sealed["T_battery_C"] < 45.0),
        dict(check="worst_insulated high-risk thermal rows explicitly retained (not hidden)", passed=core_over_60 > 0),
        dict(check="all 3 engineering plots rendered", passed=all((out_img / f).is_file() for f in ("steady_vs_ambient.png", "transient_35C_profiles.png", "peak_voltage_sag.png"))),
    ]

    result = dict(
        revision="B4-TH1",
        date=cfg["date"],
        status="CONDITIONAL_CHECKS_PASS_SAFETY_OPEN" if all(c["passed"] for c in checks_list) else "FAIL",
        config_sha256=hashlib.sha256(cfg_path.read_bytes()).hexdigest(),
        checks=checks_list,
        steady_scenario_count=len(steady_rows),
        fault_scenario_count=len(fault_rows),
        sag_scenario_count=len(sag_rows),
        off_charge_battery_over_45C_scenarios=off_over_45,
        core_over_60C_scenarios=core_over_60,
        normal_load_uv_trips_at_low_ocv=sag_uv_trips,
        highlights=dict(
            nom_35C_sealed_off_charge=nom_35_off_sealed,
            worst_35C_sealed_off_charge=worst_35_off_sealed,
            nom_35C_sealed_voice=nom_35_voice_sealed,
            worst_35C_sealed_voice=worst_35_voice_sealed,
            fault_servo_stall_35C_nom=f1_nom,
        ),
        limitations=cfg["limitations"],
        safety_approval=False,
    )
    (out_rep / "checks.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")

    # Write B4 Markdown report & HTML review page
    report = ROOT / "reports/B4_power_thermal_review.md"
    lines = [
        f'# B4供电与散热条件验证（PS1电路 + B3-CD1 12mm压缩布局）· B4-TH1 · {cfg["date"]}',
        "",
        "**本报告耦合 PS1 真实器件损耗公式与 B3-CD1（12 mm 填充零突出）布局，完成 81 组稳态、2 小时瞬态、12 组故障发热与 48 组峰值电压跌落分析。全部毛绒导热、接触热阻与电芯内阻均为显式上下界假设，不构成实物温升预测或安全批准（实物测试保留在 B7）。**",
        "",
        "## 核心风险发现（诚实暴露红区，不做虚假达标）",
        "",
        "| 典型工况（35℃ 最高环境、全封闭） | 电池节点条件温度 | 电源/逻辑热点条件温度 | 工程风险与处置 |",
        "|---|---:|---:|---|",
        f"| 关机充电 0.75A（`nominal_12mm`） | **{nom_35_off_sealed['T_battery_C']} °C** | {nom_35_off_sealed['T_power_pcb_C']} °C | 低于 45℃ 充电上限；依赖硬件 NTC/TMP390 切断 |",
        f"| 关机充电 0.75A（`worst_insulated`） | **{worst_35_off_sealed['T_battery_C']} °C** | {worst_35_off_sealed['T_power_pcb_C']} °C | **高保温/高内阻最坏假设逼近或超过 45℃ 风险区**，必须保留底进顶排通风且禁止无温控充电 |",
        f"| 持续语音交互（`nominal_12mm`） | {nom_35_voice_sealed['T_battery_C']} °C | **{nom_35_voice_sealed['T_logic_boost_C']} °C** | 超过 60℃ 线性模型警示线；需依赖低进高排通风与语音占空比限功 |",
        f"| 持续语音交互（`worst_insulated`） | {worst_35_voice_sealed['T_battery_C']} °C | **{worst_35_voice_sealed['T_logic_boost_C']} °C** | **显著超温红区**；严禁长时全功率封闭语音，B5 固件须加入 TMP117 降功/停机 |",
        f"| 故障 F1：舵机堵转 565mA 持续钳位（35℃） | {f1_nom['T_bat_60m_C']} °C（60分） | **{f1_nom['T_hot_steady_C']} °C**（稳态） | 即使 `UHOST3` 硬件限流 565mA，持续堵转仍导致严重局部温升，**B5 固件必须设舵机动作超时自动断 PWM** |",
        "",
        f"- 81 组稳态矩阵中：**{off_over_45} 组**关机充电电池节点超 45℃，**{core_over_60} 组**核心逻辑/升压节点超 60℃（全部集中在 `worst_insulated` 或 35℃ 持续语音封闭/堵塞情景，见 [steady_thermal_matrix.csv](power_thermal_B4/steady_thermal_matrix.csv)）。",
        f"- 48 组峰值跌落矩阵中：在 `V_ocv = 3.2 V` 且高内阻（`240 mΩ`）下，`voice_plus_servo_peak`（1.35 A @ 5 V）或三路同时满限流（2.505 A @ 5 V）会将 `VBAT_PROT` 拉至 3.0 V 以下触发 `U7` 欠压保护或超过 3.0 A 持续放电限值（共 **{sag_uv_trips} 组**常规工况低电触发欠压，见 [peak_sag_matrix.csv](power_thermal_B4/peak_sag_matrix.csv)）；因此 B5 固件应在 `MAX17048` 低电量（如 `< 3.45 V`）时主动禁用舵机与限制功放音量。",
        "",
        "## 交付文件与复现",
        "",
        "- [交互式电热图表评审页](../output/B4_POWER_THERMAL_REVIEW.html)",
        "- [81组稳态CSV](power_thermal_B4/steady_thermal_matrix.csv) · [12组故障瞬态CSV](power_thermal_B4/fault_thermal_matrix.csv) · [48组峰值跌落CSV](power_thermal_B4/peak_sag_matrix.csv) · [检查JSON](power_thermal_B4/checks.json)",
        "",
        "```sh",
        'MPLCONFIGDIR="$PWD/.cache/matplotlib" .venv/bin/python scripts/analyze_power_thermal_B4.py',
        "```",
        "",
        "## 限制边界",
        "",
        *[f"- {x}" for x in cfg["limitations"]],
        "",
    ]
    report.write_text("\n".join(lines))

    page = ROOT / "output/B4_POWER_THERMAL_REVIEW.html"
    page.write_text(
        '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>Mochi Body B4-TH1 电热与跌落分析</title>'
        '<style>body{font:16px/1.7 system-ui;background:#faf6ed;color:#283d43;margin:32px auto;max-width:1280px;padding:24px}'
        '.note{background:#ffe2b0;padding:18px 20px;border-radius:10px}figure{background:white;padding:14px;border-radius:10px;border:1px solid #dfd8c8;margin:20px 0}img{width:100%}a{color:#12646a}</style>'
        '<h1>B4-TH1 · 耦合 PS1 电路与 B3-CD1 12mm 布局的电热/瞬态/跌落分析</h1>'
        f'<p class="note"><b>条件敏感性模型（未校准，不代表实物温升或安全批准）。</b> 81 组稳态中 {off_over_45} 组充电电池超 45℃、{core_over_60} 组核心超 60℃，全部暴露并转为 B5 固件限功/超时与 B7 实测要求。</p>'
        '<p><a href="../reports/B4_power_thermal_review.md">完整分析报告</a> · <a href="../reports/power_thermal_B4/steady_thermal_matrix.csv">81组稳态CSV</a> · <a href="../reports/power_thermal_B4/fault_thermal_matrix.csv">12组故障CSV</a> · <a href="../reports/power_thermal_B4/peak_sag_matrix.csv">48组跌落CSV</a></p>'
        '<figure><img src="thermal_B4_TH1/steady_vs_ambient.png"><figcaption>25/30/35℃ 稳态条件温度（封闭 / 自然通风 / 堵塞退化）</figcaption></figure>'
        '<figure><img src="thermal_B4_TH1/transient_35C_profiles.png"><figcaption>35℃ 下 2 小时瞬态温升曲线</figcaption></figure>'
        '<figure><img src="thermal_B4_TH1/peak_voltage_sag.png"><figcaption>不同内阻与负载下的电池端口电压跌落（对照 U7 3.0V 欠压门限）</figcaption></figure></html>'
    )

    # Manifest
    mfiles = [cfg_path, ROOT / "scripts/analyze_power_thermal_B4.py", report, page]
    for folder in (out_rep, out_img):
        mfiles += [p for p in folder.rglob("*") if p.is_file() and p.name != "evidence_manifest.json"]
    (out_rep / "evidence_manifest.json").write_text(json.dumps(dict(
        scope="B4-TH1 conditional coupled PS1+B3 thermal/transient/fault/sag analysis; not physical thermal or safety approval",
        files=[dict(file=str(p.relative_to(ROOT)), sha256=hashlib.sha256(p.read_bytes()).hexdigest()) for p in sorted(set(mfiles))],
    ), indent=2) + "\n")

    print(json.dumps(dict(
        status=result["status"],
        checks=len(checks_list),
        steady=len(steady_rows),
        faults=len(fault_rows),
        sag=len(sag_rows),
        off_over_45C=off_over_45,
        core_over_60C=core_over_60,
        nom_35_off_bat_C=nom_35_off_sealed["T_battery_C"],
        worst_35_off_bat_C=worst_35_off_sealed["T_battery_C"],
    ), ensure_ascii=False))
    if result["status"] != "CONDITIONAL_CHECKS_PASS_SAFETY_OPEN":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
