#!/usr/bin/env python3
"""Documented-input electrical screening, not SPICE, temperature or safety validation."""
from pathlib import Path
import csv
import hashlib
import itertools
import json
import math

ROOT = Path(__file__).resolve().parents[1]


def ntc_resistance(t_C, r25, beta):
    return r25 * math.exp(beta * (1 / (t_C + 273.15) - 1 / 298.15))


def trip_temperature(rtop, rbottom, ratio, r25, beta):
    parallel = rtop * ratio / (1 - ratio)
    inverse_r = 1 / parallel - 1 / rbottom
    if inverse_r <= 0:
        return None
    return 1 / (1 / 298.15 + math.log(1 / inverse_r / r25) / beta) - 273.15


def match_network(cold, hot, cold_ratio, hot_ratio, r25, beta):
    rc, rh = (ntc_resistance(t, r25, beta) for t in (cold, hot))
    bottom = rc * rh * (1 / cold_ratio - 1 / hot_ratio) / (
        rh * (1 / hot_ratio - 1) - rc * (1 / cold_ratio - 1))
    top = (1 / cold_ratio - 1) / (1 / bottom + 1 / rc)
    return {'top_ohm': top, 'bottom_ohm': bottom,
            'positive_passive_solution': top > 0 and bottom > 0}


def main():
    cfgpath = ROOT / 'config/power_B2.json'
    cfg = json.loads(cfgpath.read_text())
    pack = cfg['selection']['battery']
    inputs = cfg['ntc_analysis']
    r25, beta = pack['ntc_R25_ohm'], pack['ntc_B_K']
    divider_tol = inputs['divider_resistor_tolerance_fraction']
    ntc_tol = pack['ntc_R25_tolerance_fraction']
    networks, solutions = [], []
    for device, thresholds in inputs['comparators'].items():
        for cold, hot in [(0, 45), (2, 42)]:
            solutions.append({'charger': device, 'cold_C': cold, 'hot_C': hot,
                              **match_network(cold, hot, thresholds['cold_stop'][1],
                                              thresholds['hot_stop'][1], r25, beta)})
    for network in inputs['networks']:
        thresholds = inputs['comparators'][network['charger']]
        row = dict(network)
        row['nominal_trip_C'] = {
            key: trip_temperature(network['top_ohm'], network['bottom_ohm'], q[1], r25, beta)
            for key, q in thresholds.items()}
        row['beta_tolerance_scenarios'] = []
        for beta_tol in inputs['B_sensitivity_fractions']:
            bounds = {}
            for key, ratios in thresholds.items():
                temperatures = []
                for rt, rb, rn, bn, ratio in itertools.product(
                        [1-divider_tol, 1+divider_tol], [1-divider_tol, 1+divider_tol],
                        [1-ntc_tol, 1+ntc_tol], [1-beta_tol, 1+beta_tol], [ratios[0], ratios[2]]):
                    t = trip_temperature(network['top_ohm'] * rt, network['bottom_ohm'] * rb,
                                         ratio, r25 * rn, beta * bn)
                    if t is not None:
                        temperatures.append(t)
                bounds[key] = [min(temperatures), max(temperatures)]
            row['beta_tolerance_scenarios'].append({'assumed_B_tolerance_fraction': beta_tol,
                                                   'trip_bounds_C': bounds,
                                                   'assumption_not_supplier_guarantee': True})
        open_ratio = network['bottom_ohm'] / (network['top_ohm'] + network['bottom_ohm'])
        row['nominal_NTC_open_ratio'] = open_ratio
        row['nominal_open_is_cold_fault'] = open_ratio > thresholds['cold_stop'][2]
        row['nominal_short_is_hot_fault'] = 0 < thresholds['hot_stop'][0]
        networks.append(row)

    peak = cfg['current_analysis']
    currents = []
    for vb, host, efficiency, radio in itertools.product(
            peak['vcell_scenarios_V'], peak['host_5V_scenarios_A'],
            peak['efficiency_scenarios'], peak['lte_supply_requirement_A']):
        watts = 5 * host + peak['lte_voltage_V'] * peak['lte_supply_requirement_A'][radio]
        ibat = watts / (vb * efficiency) + peak['extra_direct_load_W'] / vb
        currents.append({'vcell_V': vb, 'host_5V_A': host, 'efficiency': efficiency, 'radio': radio,
                         'conditional_battery_A': ibat,
                         'exceeds_pack_continuous_rating': ibat > pack['max_continuous_discharge_A'],
                         'scope': 'supply capability pressure budget, not measured pulse or average current'})

    out = ROOT / 'reports/b2'
    out.mkdir(exist_ok=True)
    with (out / 'current_screening.csv').open('w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=list(currents[0])); writer.writeheader(); writer.writerows(currents)
    charge = cfg['charging_analysis']
    headroom = [{'input_cap_A_assumption': i,
                 'ideal_power_current_upper_A_at_2p75V': charge['input_voltage_upper_scenario_V'] * i / 2.75,
                 'scope': 'arithmetic power ceiling only; not a selected USB or protection setting'}
                for i in charge['input_cap_scenarios_A']]
    report = {
        'config_sha256': hashlib.sha256(cfgpath.read_bytes()).hexdigest(),
        'status': 'CONDITIONAL_ANALYSIS_ONLY_NOT_RELEASED',
        'source_ids': ['B201', 'B202', 'B209', 'B219'],
        'limitations': ['B3380 has no published tolerance or R-T table in the archived pack sheet.',
                       'Single-beta equation, resistor and comparator corners do not include thermal lag, attachment, EMI or fault transients.',
                       'A positive divider solution is not circuit qualification. Negative resistance means this simple topology cannot meet that nominal target.',
                       'Below 3A arithmetic is not a full power pass; above 3A has no qualified pulse permission.'],
        'ntc_networks': networks, 'divider_solutions': solutions,
        'current_cases': len(currents),
        'current_by_radio': {radio: {'cases': sum(x['radio'] == radio for x in currents),
                                     'over_continuous_ceiling': sum(x['radio'] == radio and x['exceeds_pack_continuous_rating'] for x in currents)}
                             for radio in peak['lte_supply_requirement_A']},
        'input_power_upper_bounds': headroom,
        'bq25895_default_exceeds_conservative_2A_comparison': charge['bq25895_power_on_ICHG_A'] > pack['design_comparison_ceiling_A'],
        'bq25606_1100ohm_charge_A_with_resistor_corner': [charge['bq25606_I_with_1100_ohm_A'][0] / 1.01,
                                                        charge['bq25606_I_with_1100_ohm_A'][2] / .99]
    }
    (out / 'power_screening.json').write_text(json.dumps(report, indent=2) + '\n')
    # Independent analytic invariants and inverse round-trips exercise the calculation.
    assert ntc_resistance(25, r25, beta) == r25
    assert ntc_resistance(0, r25, beta) > r25 > ntc_resistance(45, r25, beta)
    for sol in solutions:
        if sol['positive_passive_solution']:
            for name, temperature in [('cold_stop', sol['cold_C']), ('hot_stop', sol['hot_C'])]:
                q = inputs['comparators'][sol['charger']][name][1]
                assert abs(trip_temperature(sol['top_ohm'], sol['bottom_ohm'], q, r25, beta) - temperature) < 1e-8
    assert not next(x for x in solutions if x['charger'] == 'BQ25606' and x['cold_C'] == 2)['positive_passive_solution']
    print(json.dumps({'current_cases': len(currents), 'current_by_radio': report['current_by_radio'],
                      'calculation_checks': 'PASS', 'scope': report['status']}))


if __name__ == '__main__':
    main()
