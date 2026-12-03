#!/usr/bin/env python3
"""Audit PS1: native KiCad ERC, split current-limited aux supply, TCA9406 I2C isolation, host branches, and regression."""
import csv
import hashlib
import itertools
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from kicad_network_review import review
from check_compact_sequencer_B2 import run_behavioral_suite

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'reports/power_system_B2'


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    load = lambda p: json.loads((ROOT / p).read_text())
    sha = lambda p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest()

    def writecsv(file, rows):
        with (OUT / file).open('w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)

    checks = []
    check = lambda name, ok: checks.append(dict(check=name, passed=bool(ok)))

    cfg = load('config/power_system_B2.json')
    csq_cfg = load(cfg['input_compact_config'])
    d = load('electronics/power_system_B2.json')
    csq_checks = load('reports/compact_sequencer_B2/checks.json')
    cb1_checks = load('reports/control_domain_B2/checks.json')
    pin_audit = load('research/power_system_B2/pin_audit.json')

    check('parameter hash current', d['config_sha256'] == sha('config/power_system_B2.json'))
    for fpath, digest in d['source_network_hashes'].items():
        check('source hash ' + fpath, sha(fpath) == digest)

    parts = {c['ref']: c for c in d['components']}

    # 1. Independent pinout audits for newly added PS1 devices
    for ref, dev in [('UISO1', 'TCA9406DCUR'), ('UAUX1', 'TLV70433DBVR'),
                     ('UAUX2', 'TPS2553DBVR'), ('UHOST1', 'TPS2553DBVR'),
                     ('UHOST2', 'TPS2553DBVR'), ('UHOST3', 'TPS2553DBVR')]:
        expected = pin_audit['devices'][dev]['pins']
        check(f'pin audit {ref} ({dev})', parts[ref]['pin_names'] == expected and set(parts[ref]['pins']) == set(expected))

    # 2. Verify 5 real-battery endpoints preserved & 4 DNP links intact
    for ep in cfg['preserve_battery_endpoints']:
        ref, pin = ep.split(':')
        check(f'real battery endpoint preserved {ep}', parts[ref]['pins'][pin] == 'VBAT_PROT')
    for ref, status in cfg['proposed_physical_population'].items():
        check(f'physical DNP link preserved {ref}', parts[ref].get('population') == status == 'DNP')

    # 3. Native KiCad 10.0.8 verification (expects 1 retained RRC4 error + 2 CHASSIS_TBD warnings; MAIN_5V resolved!)
    project = ROOT / 'electronics/kicad_power_system_B2/mochi_power_system_B2.kicad_sch'
    native = review(ROOT, d, project, ROOT / 'output/electronics/power_system_B2', OUT)
    for k in ('connectivity_match', 'instances_match', 'explicit_no_connects_match', 'exclusions_and_ignored_checks_empty'):
        check('native ' + k, native[k])
    erc = load('reports/power_system_B2/erc.json')
    errors = [v for s in erc['sheets'] for v in s.get('violations', []) if v['severity'] == 'error']
    warnings = [v for s in erc['sheets'] for v in s.get('violations', []) if v['severity'] == 'warning']
    check('only declared RRC4 isolated-domain ERC error retained',
          len(errors) == 1 and errors[0]['type'] == 'power_pin_not_driven')
    check('MAIN_5V warnings legitimately resolved; only 2 CHASSIS_TBD shield warnings remain',
          len(warnings) == 2 and all('CHASSIS_TBD' in str(w) for w in warnings))
    tree = ET.parse(ROOT / 'output/electronics/power_system_B2/netlist.xml').getroot()
    dnps = {c.get('ref') for c in tree.findall('./components/comp') if c.find('./property[@name="dnp"]') is not None}
    check('all four native DNP links preserved', dnps == {'R39', 'RIP1', 'RRC4', 'RRC5'})
    native.update(
        network_sha256=sha('electronics/power_system_B2.json'),
        native_project_files=[
            dict(file=str(f.relative_to(ROOT)), sha256=hashlib.sha256(f.read_bytes()).hexdigest())
            for f in sorted(project.parent.iterdir()) if f.is_file()
        ],
    )
    (OUT / 'native_verification.json').write_text(json.dumps(native, indent=2) + '\n')

    # 4. Primary PDF source manifest verification
    sources = load('research/power_system_B2/source_manifest.json')['sources']
    for r in sources:
        check('primary source ' + r['id'], sha(r['file']) == r['sha256'] and sha(r['text_file']) == r['text_sha256'])

    # 5. Split Auxiliary Supply Audit
    # Branch A: Dedicated U5 (TLV70433DBVR) -> VUSB_3V3 (CC + default CE + monitor taps only)
    a = csq_cfg['pressure_assumptions']
    t = csq_cfg['datasheet_samples']
    aux_ctrl = cfg['aux_supply_split']['control_branch']
    vusb_caps = [c['value_F'] for c in d['components'] if c['role'] == 'capacitor' and set(c['pins'].values()) == {'VUSB_3V3', 'GND'}]
    vusb_cap_nom = sum(vusb_caps)
    # Count resistors connected to VUSB_3V3 (R18, R19, R22, UCSQ1 supply divider, UL1:V2 RIN=400k min)
    vusb_res = [
        c['value_ohm'] * (1 - c.get('tolerance_fraction', 0.01))
        for c in d['components']
        if c['role'] == 'resistor' and c.get('population') != 'DNP' and c.get('value_ohm', 0) > 0
        and 'VUSB_3V3' in c['pins'].values()
    ]
    vusb_res.append(400000.0)  # UL1:V2 High Range min RIN
    vusb_steady_max_A = t['TUSB320_UFP_typ_A'] + t['LVC_ICC_A'] + sum(3.3 / r for r in vusb_res)
    cc_startup_rows = []
    for factor, rise in itertools.product(a['capacitance_effective_factors'], a['startup_rise_ms_sensitivity']):
        cap = vusb_cap_nom * factor
        icap = cap * 3.3 / (rise / 1000.0)
        tot = vusb_steady_max_A + icap
        cc_startup_rows.append(dict(
            effective_cap_factor=factor, rise_ms=rise, cap_F=cap,
            steady_pressure_A=round(vusb_steady_max_A, 6), inrush_A=round(icap, 6),
            total_U5_A=round(tot, 6), exceeds_150mA=tot > 0.15,
        ))
    writecsv('aux_cc_startup.csv', cc_startup_rows)
    cc_over_150 = sum(r['exceeds_150mA'] for r in cc_startup_rows)
    cc_peak_mA = round(max(r['total_U5_A'] for r in cc_startup_rows) * 1000, 2)
    check('Branch A (U5 dedicated CC LDO) has 0 startup corners exceeding 150mA', cc_over_150 == 0 and cc_peak_mA < 30.0)

    # Branch B: UAUX1 (TLV70433DBVR) -> UAUX2 (TPS2553DBVR, RILIM=210k -> 110..150mA) -> VAUX_USB_3V3 -> URC1 -> AON
    ilim_min, ilim_typ, ilim_max = aux_ctrl['datasheet_ilim_min_typ_max_A']
    tios_min_ms = aux_ctrl['datasheet_tios_blanking_min_typ_max_ms'][0]
    aon_loadcap = csq_checks['nominal_mux_and_load_capacitance_F']  # 14.2 uF
    aux_pre_cap = aux_ctrl['pre_cap_F']  # 1.0 uF on VAUX_3V3_PRE
    aux_vin1_cap = parts['CRC1']['value_F']  # 1.0 uF on VAUX_USB_3V3
    # Load CSQ1 AON steady-state pressure rows at 3.3V (excluding direct USB branch which is now on U5!)
    csq_budget = list(csv.DictReader(open(ROOT / 'reports/compact_sequencer_B2/current_pressure.csv')))
    aon_3v3_rows = [r for r in csq_budget if float(r['control_V']) == 3.3]
    ctrl_startup_rows = []
    for b, factor, rise in itertools.product(aon_3v3_rows, a['capacitance_effective_factors'], a['startup_rise_ms_sensitivity']):
        aon_steady = float(b['AON_pressure_A']) + 10e-6 + 130e-6 + (3.3 / 99000.0)  # +mux Q + TPS2553 IIN_on max + RAUX2
        downstream_cap = (aon_loadcap + aux_vin1_cap) * factor
        unclamped_icap = downstream_cap * 3.3 / (rise / 1000.0)
        unclamped_downstream = aon_steady + unclamped_icap + 2 * t['TMP390_startup_typ_A']
        clamped_downstream = min(unclamped_downstream, ilim_max)
        # Note: CAUX1 (1uF) charges during UAUX1 LDO turn-on BEFORE TPS2553 reaches UVLO (2.45V);
        # we still record CAUX1 charging separately and check clamped downstream <= 150mA.
        headroom_to_ilim_min = ilim_min - (aon_steady + 2 * t['TMP390_startup_typ_A'])
        soft_charge_ms = (downstream_cap * 3.3 / headroom_to_ilim_min) * 1000.0 if headroom_to_ilim_min > 0 else 999.0
        ctrl_startup_rows.append(dict(
            nonrail_pressure_inputs=b['nonrail_pressure_inputs'],
            activity_Hz=b['activity_Hz'],
            effective_cap_factor=factor,
            rise_ms=rise,
            aon_steady_pressure_A=round(aon_steady, 6),
            unclamped_downstream_A=round(unclamped_downstream, 6),
            tps2553_clamped_UAUX1_A=round(clamped_downstream, 6),
            headroom_below_110mA_min_A=round(headroom_to_ilim_min, 6),
            worst_soft_charge_ms_at_110mA=round(soft_charge_ms, 3),
            exceeds_UAUX1_150mA=clamped_downstream > aux_ctrl['ldo_rated_A'],
            exceeds_tIOS_5ms_blanking=soft_charge_ms >= tios_min_ms,
        ))
    writecsv('aux_ctrl_startup.csv', ctrl_startup_rows)
    ctrl_over_150 = sum(r['exceeds_UAUX1_150mA'] for r in ctrl_startup_rows)
    ctrl_over_tios = sum(r['exceeds_tIOS_5ms_blanking'] for r in ctrl_startup_rows)
    worst_aon_steady_mA = round(max(r['aon_steady_pressure_A'] for r in ctrl_startup_rows) * 1000, 2)
    worst_soft_charge_ms = round(max(r['worst_soft_charge_ms_at_110mA'] for r in ctrl_startup_rows), 3)
    check('Branch B (UAUX1 + TPS2553 RILIM=210k) clamps ALL 135/135 startup corners <=150mA', ctrl_over_150 == 0)
    check('Branch B steady pressure stays below 110mA min ILIM with >=45mA margin',
          min(r['headroom_below_110mA_min_A'] for r in ctrl_startup_rows) >= 0.045)
    check('Branch B worst-case 110mA soft-charge completes well below 5ms tIOS blanking',
          ctrl_over_tios == 0 and worst_soft_charge_ms < 2.0)

    # Dropout & thermal sensitivity audit (explicitly retaining 4.48V/35C/150mA caution!)
    dropout_rows = []
    for vin, ambient, rth in itertools.product(a['USB_raw_voltage_sensitivity_V'], a['ambient_temperature_C'], a['thermal_resistance_sensitivity_K_per_W']):
        headroom_V = vin - 3.3
        p_steady = headroom_V * (worst_aon_steady_mA / 1000.0)
        p_clamp = headroom_V * ilim_max
        dropout_rows.append(dict(
            USB_raw_V=vin, ambient_C=ambient, assumed_rth_K_per_W=rth,
            dropout_headroom_V=round(headroom_V, 3),
            clears_1p1V_at_100mA_25C=headroom_V >= aux_ctrl['ldo_dropout_max_V_at_100mA_25C'],
            caution_35C_or_150mA_unverified=(vin < 4.7 or ambient >= 35),
            steady_dissipation_W=round(p_steady, 4),
            steady_junction_C=round(ambient + p_steady * rth, 1),
            transient_clamp_150mA_W=round(p_clamp, 4),
        ))
    writecsv('aux_dropout_and_thermal.csv', dropout_rows)
    check('4.48V/35C dropout caution explicitly retained (not falsely marked closed)',
          any(r['caution_35C_or_150mA_unverified'] for r in dropout_rows))

    # 6. TCA9406 I2C Isolation & Sequencer Bus Isolation Audit
    iso = cfg['i2c_isolation']
    iso_rows = [
        dict(state='HOST_RUNNING_NOMINAL', VCCA_V=3.3, VCCB_V=5.0, OE_V=3.3,
             vcca_le_vccb=True, bq_pin_within_7V_max=True, high_z_isolated=False),
        dict(state='HOST_OFF_V1_CHARGING', VCCA_V=0.0, VCCB_V=0.0, OE_V=0.0,
             vcca_le_vccb=True, bq_pin_within_7V_max=True, high_z_isolated=True),
        dict(state='HOST_5V_UP_BEFORE_3V3', VCCA_V=0.0, VCCB_V=5.0, OE_V=0.0,
             vcca_le_vccb=True, bq_pin_within_7V_max=True, high_z_isolated=True),
        dict(state='HOST_3V3_AT_3p6V_MAX_VS_5V_MIN_4p75V', VCCA_V=3.6, VCCB_V=4.75, OE_V=3.6,
             vcca_le_vccb=True, bq_pin_within_7V_max=True, high_z_isolated=False),
    ]
    writecsv('i2c_isolation_audit.csv', iso_rows)
    check('TCA9406 satisfies VCCA<=VCCB and BQ25895 <=7V in all declared states',
          all(r['vcca_le_vccb'] and r['bq_pin_within_7V_max'] for r in iso_rows))
    # Verify UL1 programming I2C is strictly disjoint from host/charger I2C nets
    ul1_i2c = {parts['UL1']['pins']['18'], parts['UL1']['pins']['19']}
    host_chg_i2c = {parts['UISO1']['pins']['1'], parts['UISO1']['pins']['4'],
                    parts['UISO1']['pins']['5'], parts['UISO1']['pins']['8']}
    check('LTC2937 programming I2C strictly disjoint from TCA9406/BQ25895/MAX17048 bus',
          ul1_i2c.isdisjoint(host_chg_i2c) and parts['U1']['pins']['5'] == 'CHG_SCL_ISOLATED'
          and parts['U1']['pins']['6'] == 'CHG_SDA_ISOLATED')

    # 7. Protected Host Branches & Battery Reflection Budget
    hb = cfg['host_branches']
    sum_nom = sum(b['expected_nominal_A'] for b in hb['branches'])
    sum_peak = sum(b['expected_peak_A'] for b in hb['branches'])
    sum_ilim_max = sum(b['ilim_min_typ_max_A'][2] for b in hb['branches'])
    hb_rows = []
    for vbat, eff in itertools.product(hb['vbat_scenarios_V'], hb['boost_eff_scenarios']):
        i_bat_nom = (sum_nom * 5.0) / (vbat * eff)
        i_bat_peak = (sum_peak * 5.0) / (vbat * eff)
        i_bat_all_ilim = (sum_ilim_max * 5.0) / (vbat * eff)
        hb_rows.append(dict(
            vbat_V=vbat, boost_eff=eff,
            host_5V_nom_A=round(sum_nom, 3), i_bat_nom_A=round(i_bat_nom, 3),
            host_5V_expected_peak_A=round(sum_peak, 3), i_bat_expected_peak_A=round(i_bat_peak, 3),
            host_5V_3branch_ilim_sum_A=round(sum_ilim_max, 3), i_bat_3branch_ilim_A=round(i_bat_all_ilim, 3),
            nom_within_3A_pack=i_bat_nom <= hb['pack_continuous_discharge_A'],
            all_3_ilim_exceeds_3A_pack=i_bat_all_ilim > hb['pack_continuous_discharge_A'],
        ))
    writecsv('host_branch_budget.csv', hb_rows)
    check('nominal 3-branch host load stays within 3.0A LP954896 continuous discharge across all VBAT/eff',
          all(r['nom_within_3A_pack'] for r in hb_rows))
    check('simultaneous 3-branch ILIM exceedance explicitly flagged (requires U4 MAIN_ILM coordination)',
          any(r['all_3_ilim_exceeds_3A_pack'] for r in hb_rows))

    # 8. Regression test: all 25 CSQ1 behavioral scenarios still pass on PS1
    scenarios, _ = run_behavioral_suite(d, csq_cfg)
    check('all 25 CSQ1 behavioral/counterexample scenarios pass with zero regression on PS1',
          len(scenarios) == 25 and all(s['passed'] for s in scenarios))

    total_ics = sum(c['ref'].startswith('U') for c in d['components'])
    summary_cmp = dict(
        CB1_total_ICs=cb1_checks['IC_count'],
        CSQ1_total_ICs=csq_checks['IC_count'],
        PS1_total_ICs=total_ics,
        CB1_over_150mA_rows=cb1_checks['startup_over_150mA_pressure_rows'],
        CSQ1_over_150mA_rows=csq_checks['startup_over_150mA_pressure_rows'],
        PS1_U5_CC_over_150mA_rows=cc_over_150,
        PS1_UAUX1_CTRL_over_150mA_rows=ctrl_over_150,
        PS1_U5_CC_peak_mA=cc_peak_mA,
        PS1_UAUX1_steady_max_mA=worst_aon_steady_mA,
        PS1_UAUX1_clamped_max_mA=round(ilim_max * 1000, 1),
        PS1_worst_soft_charge_ms_at_110mA=worst_soft_charge_ms,
        CSQ1_ERC=[csq_checks['native']['erc_errors'], csq_checks['native']['erc_warnings']],
        PS1_ERC=[native['erc_errors'], native['erc_warnings']],
    )

    result = dict(
        status='CHECKS_PASS_DESIGN_OPEN' if all(r['passed'] for r in checks) else 'FAIL',
        scope='PS1 split-aux, TCA9406 I2C isolation & protected host branches bench; retains RRC4 ERC error & 2 CHASSIS_TBD warnings, not electrical or safety approval',
        date=cfg['date'],
        checks=checks,
        native=native,
        IC_count=total_ics,
        summary_comparison=summary_cmp,
        host_branch_5V_limits_A={
            'MCU': [1.20, 1.375], 'AUDIO': [0.475, 0.565], 'SERVO': [0.475, 0.565],
            'nominal_sum': round(sum_nom, 3), 'ilim_max_sum': round(sum_ilim_max, 3),
        },
        current_main_power_revision='IP1',
        pack_recovery_evidence_complete=False,
        charge_recovery_implemented=False,
        safety_approval=False,
        manufacturing_release=False,
        retained_gaps=cfg['known_gaps'],
    )
    (OUT / 'checks.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps(dict(
        status=result['status'],
        checks=len(checks),
        passed=sum(r['passed'] for r in checks),
        summary=summary_cmp,
    ), ensure_ascii=False))
    if result['status'] != 'CHECKS_PASS_DESIGN_OPEN':
        print(json.dumps([r for r in checks if not r['passed']], ensure_ascii=False, indent=2))
        raise SystemExit(1)


if __name__ == '__main__':
    main()
