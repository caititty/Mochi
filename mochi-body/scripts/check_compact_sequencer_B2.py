#!/usr/bin/env python3
"""Audit CSQ1: pinout, LTC2937 register math, native KiCad ERC, behavioral scenarios, and CB1-comparable current ledger."""
import copy
import csv
import hashlib
import itertools
import json
from pathlib import Path
import xml.etree.ElementTree as ET
from kicad_network_review import review
from compact_sequencer_model_B2 import CSQ1Simulator, decode_threshold

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'reports/compact_sequencer_B2'


def encode_threshold(range_name, v_pin):
    if range_name == 'HIGH':
        return int(round(50.0 * (v_pin - 0.9)))
    if range_name == 'LOW':
        return int(round(100.0 * (v_pin - 0.45)))
    if range_name == 'POS_ADJ':
        return int(round(250.0 * (v_pin - 0.18)))
    raise ValueError(range_name)


def validate_base_migration(base_src, d, cfg):
    p = {c['ref']: c for c in d['components']}
    preserve = set(cfg['preserve_battery_endpoints'])
    usb = set(cfg['usb_pullup_endpoints'])
    aon = cfg['new_control_rail']
    for c in base_src['components']:
        assert p[c['ref']]['part'] == c['part']
        assert p[c['ref']].get('population') == c.get('population')
        for pin, net in c['pins'].items():
            key = c['ref'] + ':' + pin
            expected = net if net != 'VBAT_PROT' or key in preserve else ('VUSB_3V3' if key in usb else aon)
            assert p[c['ref']]['pins'][pin] == expected, (key, expected, p[c['ref']]['pins'][pin])
    for ref, status in cfg['proposed_physical_population'].items():
        assert p[ref]['population'] == status == 'DNP', (ref, p[ref].get('population'))
    assert not d['charge_recovery_implemented'] and not d['review_approved'] and not d['manufacturing_release']


def run_sequence(sim, steps, inputs, **kw):
    trace = []
    for _ in range(steps):
        trace.append(sim.step(10.0, inputs, **kw))
    return trace


def run_behavioral_suite(d, cfg):
    nominal = dict(
        vbus_raw_V=5.0, vusb_3v3_V=3.3, vbat_prot_V=3.7,
        cc_1a5_or_3a=True, uv_run_ok_n=True, pack_temp_ok_n=True,
        core_temp_ok_n=True, sw_loop_ok_n=True, input_ovp_flt_n=True,
        input_ilim_flt_n=True, local_on=False,
    )

    def bring_to_charge(sim, base_in=None, rail_rise_ms=50.0):
        inp = dict(nominal)
        if base_in:
            inp.update(base_in)
        inp['local_on'] = False
        tr = run_sequence(sim, 35, inp, rail_rise_ms=rail_rise_ms)
        inp['local_on'] = True
        tr += run_sequence(sim, 130, inp, rail_rise_ms=rail_rise_ms)
        return tr, inp

    scenarios = []
    nominal_trace = []

    def rec(name, ok, detail=''):
        scenarios.append(dict(scenario=name, passed=bool(ok), detail=detail))

    # 1. As-built DNP prevents every enable even under valid OFF->ON
    sim = CSQ1Simulator(d, cfg, rip1_populated=False, rrc5_populated=False, rrc4_populated=False)
    tr, _ = bring_to_charge(sim)
    rec('as-built DNP (RRC4/RIP1/RRC5) prevents every enable',
        all(not (r['INPUT_ALLOW_HW'] or r['CHARGE_PATH_ALLOW_HW'] or r['CHARGE_CE_ALLOW_HW'] or r['RUN_ALLOW_HW']) for r in tr))

    # 2. Even with RRC4 populated in bench fixture, RIP1 DNP blocks all enables
    sim = CSQ1Simulator(d, cfg, rip1_populated=False, rrc5_populated=False, rrc4_populated=True)
    tr, _ = bring_to_charge(sim)
    rec('RIP1 DNP alone prevents every charge enable',
        all(not (r['INPUT_ALLOW_HW'] or r['CHARGE_PATH_ALLOW_HW'] or r['CHARGE_CE_ALLOW_HW']) for r in tr))

    # 3. Test-only release fixture reaches Charge in strict order INPUT -> PATH -> CE
    sim = CSQ1Simulator(d, cfg, rip1_populated=True, rrc5_populated=False, rrc4_populated=True)
    tr, _ = bring_to_charge(sim)
    nominal_trace = tr
    first_in = next((i for i, r in enumerate(tr) if r['INPUT_ALLOW_HW']), None)
    first_path = next((i for i, r in enumerate(tr) if r['CHARGE_PATH_ALLOW_HW']), None)
    first_ce = next((i for i, r in enumerate(tr) if r['CHARGE_CE_ALLOW_HW']), None)
    order_ok = (first_in is not None and first_path is not None and first_ce is not None
                and first_in < first_path < first_ce and tr[-1]['ul1_state'] == 'SUPV')
    rec('test-only release fixture reaches charge in strict INPUT->PATH->CE order', order_ok,
        f'steps=({first_in},{first_path},{first_ce})')

    # 4..14 Single-fault stop and latch-on-recovery checks (must NOT auto-restart when fault clears)
    fault_cases = [
        ('VBUS_RAW overvoltage stops and latches on recovery', dict(vbus_raw_V=5.8)),
        ('VBUS_RAW undervoltage stops and latches on recovery', dict(vbus_raw_V=4.2)),
        ('VUSB_3V3 drop stops and latches on recovery', dict(vusb_3v3_V=2.85)),
        ('default Rp (CC_OUT1_N high) stops and latches on recovery', dict(cc_1a5_or_3a=False)),
        ('UV_RUN_OK_N loss (RRC5 DNP) stops and latches on recovery', dict(uv_run_ok_n=False)),
        ('PACK_TEMP_OK_N fault stops and latches on recovery', dict(pack_temp_ok_n=False)),
        ('CORE_TEMP_OK_N fault stops and latches on recovery', dict(core_temp_ok_n=False)),
        ('SW_LOOP_OK_N fault stops and latches on recovery', dict(sw_loop_ok_n=False)),
        ('INPUT_OVP_FLT_N fault stops and latches on recovery', dict(input_ovp_flt_n=False)),
        ('INPUT_ILIM_FLT_N fault stops and latches on recovery', dict(input_ilim_flt_n=False)),
    ]
    for title, override in fault_cases:
        sim = CSQ1Simulator(d, cfg, rip1_populated=True, rrc5_populated=False, rrc4_populated=True)
        tr, inp = bring_to_charge(sim)
        assert tr[-1]['CHARGE_CE_ALLOW_HW']
        bad = dict(inp, **override)
        tr_bad = run_sequence(sim, 10, bad)
        tr_rec = run_sequence(sim, 80, inp)  # fault clears while switch held ON
        stopped = not (tr_bad[-1]['INPUT_ALLOW_HW'] or tr_bad[-1]['CHARGE_PATH_ALLOW_HW'] or tr_bad[-1]['CHARGE_CE_ALLOW_HW'])
        stayed_off = all(not (r['INPUT_ALLOW_HW'] or r['CHARGE_PATH_ALLOW_HW'] or r['CHARGE_CE_ALLOW_HW']) for r in tr_rec)
        rec(title, stopped and stayed_off)

    # 15. Protected rail loss after turn-on stops and latches
    sim = CSQ1Simulator(d, cfg, rip1_populated=True, rrc4_populated=True)
    tr, inp = bring_to_charge(sim)
    tr_drop = run_sequence(sim, 5, inp, force_protected_V=2.0)
    tr_rec = run_sequence(sim, 80, inp)
    rec('protected rail loss stops and latches on recovery',
        (not tr_drop[-1]['CHARGE_CE_ALLOW_HW']) and all(not r['INPUT_ALLOW_HW'] for r in tr_rec))

    # 16. Charger rail loss after turn-on stops and latches
    sim = CSQ1Simulator(d, cfg, rip1_populated=True, rrc4_populated=True)
    tr, inp = bring_to_charge(sim)
    tr_drop = run_sequence(sim, 5, inp, force_chg_in_V=2.0)
    tr_rec = run_sequence(sim, 80, inp)
    rec('charger rail loss stops and latches on recovery',
        (not tr_drop[-1]['CHARGE_CE_ALLOW_HW']) and all(not r['INPUT_ALLOW_HW'] for r in tr_rec))

    # 17. Stalled protected rail times out at ton_max and remains latched
    sim = CSQ1Simulator(d, cfg, rip1_populated=True, rrc4_populated=True)
    inp = dict(nominal, local_on=False)
    run_sequence(sim, 35, inp)
    inp['local_on'] = True
    tr_stall = run_sequence(sim, 120, inp, stall_protected=True)
    tr_after = run_sequence(sim, 60, inp, stall_protected=False)
    rec('stalled protected rail times out and remains latched',
        tr_stall[-1]['ul1_fault_reason'] == 'POS1_TON_MAX_TIMEOUT'
        and all(not r['INPUT_ALLOW_HW'] for r in tr_after))

    # 18. Stalled charger rail times out at ton_max and remains latched
    sim = CSQ1Simulator(d, cfg, rip1_populated=True, rrc4_populated=True)
    inp = dict(nominal, local_on=False)
    run_sequence(sim, 35, inp)
    inp['local_on'] = True
    tr_stall = run_sequence(sim, 170, inp, stall_charger=True)
    tr_after = run_sequence(sim, 60, inp, stall_charger=False)
    rec('stalled charger rail times out and remains latched',
        tr_stall[-1]['ul1_fault_reason'] == 'POS2_TON_MAX_TIMEOUT'
        and all(not r['INPUT_ALLOW_HW'] for r in tr_after))

    # 19. UL1 FAULTB stuck-high stopped immediately by independent external CSQ_HARD_PERMIT
    sim = CSQ1Simulator(d, cfg, rip1_populated=True, rrc4_populated=True)
    tr, inp = bring_to_charge(sim)
    bad = dict(inp, pack_temp_ok_n=False)
    tr_bad = run_sequence(sim, 5, bad, force_ul1_faultb_stuck_high=True)
    rec('UL1 FAULTB stuck-high still stopped by external hard-permit cutoff',
        all(not (r['INPUT_ALLOW_HW'] or r['CHARGE_PATH_ALLOW_HW'] or r['CHARGE_CE_ALLOW_HW']) for r in tr_bad))

    # 20. UL1 EN3/EN4/EN5 stuck-high stopped immediately by independent external CSQ_HARD_PERMIT
    sim = CSQ1Simulator(d, cfg, rip1_populated=True, rrc4_populated=True)
    tr, inp = bring_to_charge(sim)
    bad = dict(inp, core_temp_ok_n=False)
    tr_bad = run_sequence(sim, 5, bad, force_ul1_en_stuck_high=True)
    rec('UL1 ENn stuck-high still stopped by external hard-permit cutoff',
        all(not (r['INPUT_ALLOW_HW'] or r['CHARGE_PATH_ALLOW_HW'] or r['CHARGE_CE_ALLOW_HW']) for r in tr_bad))

    # 21. I2C command & write attack rejected (WP=HIGH, i2c_on_off_mask=0)
    sim = CSQ1Simulator(d, cfg, rip1_populated=True, rrc4_populated=True)
    resp1 = sim.attempt_i2c_command('ON_OFF_CONTROL:i2c_on_off=1')
    resp2 = sim.attempt_i2c_command('STORE_EEPROM_OVERRIDE')
    inp = dict(nominal, local_on=False)
    tr_idle = run_sequence(sim, 40, inp)
    rec('I2C start and EEPROM write rejected under WP=HIGH & i2c_on_off_mask=0',
        (not resp1['accepted']) and (not resp2['accepted']) and all(not r['INPUT_ALLOW_HW'] for r in tr_idle))

    # 22. Power-on / brownout with switch HELD ON never auto-starts LTC2937
    sim = CSQ1Simulator(d, cfg, rip1_populated=True, rrc4_populated=True)
    inp_held = dict(nominal, local_on=True)
    tr_boot = run_sequence(sim, 120, inp_held)
    # Also simulate brownout while charging and power return with switch held ON
    tr_ok, inp_on = bring_to_charge(sim)
    assert tr_ok[-1]['CHARGE_CE_ALLOW_HW']
    run_sequence(sim, 10, dict(inp_on, vusb_3v3_V=0.0, vbat_prot_V=0.0))
    tr_ret = run_sequence(sim, 120, inp_on)
    rec('boot or brownout return with switch held ON never auto-rearms LTC2937',
        all(not r['INPUT_ALLOW_HW'] for r in tr_boot) and all(not r['INPUT_ALLOW_HW'] for r in tr_ret))

    # 23. Intentional quiet OFF->ON after fault starts a fresh charging session
    sim = CSQ1Simulator(d, cfg, rip1_populated=True, rrc4_populated=True)
    tr, inp = bring_to_charge(sim)
    run_sequence(sim, 10, dict(inp, pack_temp_ok_n=False))
    run_sequence(sim, 20, inp)  # still latched ON
    run_sequence(sim, 25, dict(inp, local_on=False))  # intentional OFF + discharge
    tr_fresh = run_sequence(sim, 130, dict(inp, local_on=True))
    rec('intentional quiet OFF->ON recovery starts fresh session', tr_fresh[-1]['CHARGE_CE_ALLOW_HW'])

    # 24. Dead/PCM-cut battery (VBAT=0V, UV_RUN_OK_N=0) with RRC5 DNP remains BLOCKED even on USB MUX
    sim = CSQ1Simulator(d, cfg, rip1_populated=True, rrc5_populated=False, rrc4_populated=True)
    tr, _ = bring_to_charge(sim, dict(vbat_prot_V=0.0, uv_run_ok_n=False))
    rec('dead battery (VBAT=0V) stays blocked as-built while RRC5 is DNP',
        all(not (r['INPUT_ALLOW_HW'] or r['CHARGE_PATH_ALLOW_HW'] or r['CHARGE_CE_ALLOW_HW']) for r in tr))

    # 25. Test-only recovery fixture (RRC5 populated + pack_evidence=True) allows USB-supplied recovery charge while RUN stays OFF
    sim = CSQ1Simulator(d, cfg, rip1_populated=True, rrc5_populated=True, rrc4_populated=True)
    tr, _ = bring_to_charge(sim, dict(vbat_prot_V=0.0, uv_run_ok_n=False, pack_recovery_evidence_fixture=True))
    rec('test-only RRC5 recovery fixture reaches charge at VBAT=0V while RUN stays FALSE',
        tr[-1]['CHARGE_CE_ALLOW_HW'] and all(not r['RUN_ALLOW_HW'] for r in tr))

    # 26. Retained counterexample: common upstream thermal sensor failed-normal still allows charge (documented open gap!)
    sim = CSQ1Simulator(d, cfg, rip1_populated=True, rrc4_populated=True)
    tr, _ = bring_to_charge(sim, dict(pack_temp_ok_n=True))  # physical overtemp masked by failed-normal sensor
    rec('retained counterexample: failed-normal upstream sensor remains unmitigated in logic',
        tr[-1]['CHARGE_CE_ALLOW_HW'], 'Honest retained gap: logic cannot detect failed-normal remote TMP390.')

    return scenarios, nominal_trace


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

    cfg = load('config/compact_sequencer_B2.json')
    d = load('electronics/compact_sequencer_B2.json')
    base_src = load(cfg['input_base_network'])
    cb1 = load('reports/control_domain_B2/checks.json')
    pin_audit = load('research/compact_sequencer_B2/pin_audit.json')

    check('parameter hash current', d['config_sha256'] == sha('config/compact_sequencer_B2.json'))
    for fpath, digest in d['source_network_hashes'].items():
        check('source hash ' + fpath, sha(fpath) == digest)

    # 1. Independent pinout verification for LTC2937IUHE#PBF
    parts = {c['ref']: c for c in d['components']}
    ul1 = parts['UL1']
    expected_pins = pin_audit['devices']['LTC2937IUHE#PBF']['pins']
    check('UL1 29-pin audit matches independent BR02 fixture', ul1['pin_names'] == expected_pins and set(ul1['pins']) == set(expected_pins))

    # 2. Verify base VBAT migration & negative tests
    validate_base_migration(base_src, d, cfg)
    check('all base B2.4 VBAT endpoints migrated with 5 battery endpoints preserved', True)
    writecsv('migration_plan.csv', d['migration_plan'])
    for ref, pin, val in [('U1', '13', 'AON_CTRL_CANDIDATE'), ('R11', '1', 'AON_CTRL_CANDIDATE'),
                          ('RRC4', 'population', 'POPULATED'), ('RRC5', 'population', 'POPULATED')]:
        bad = copy.deepcopy(d)
        c = next(x for x in bad['components'] if x['ref'] == ref)
        if pin == 'population':
            c['population'] = val
        else:
            c['pins'][pin] = val
        try:
            validate_base_migration(base_src, bad, cfg)
        except AssertionError:
            check('negative check rejected ' + ref + ':' + pin, True)
        else:
            check('negative check rejected ' + ref + ':' + pin, False)

    # 3. Verify bit-exact LTC2937 register map & worst-case threshold corners
    div = cfg['sequencer']['divider_5v_channels']
    r_th = (div['top_ohm'] * div['bottom_ohm']) / (div['top_ohm'] + div['bottom_ohm'])
    check('5V divider Thevenin resistance < 100kOhm (p.38)', r_th < div['thevenin_max_allowed_ohm'])
    vbus_24v_pin = 24.0 * div['bottom_ohm'] / (div['top_ohm'] + div['bottom_ohm'])
    check('V1 divider stays below 6.0V abs max at 24V raw VBUS (surge TVS still open)', vbus_24v_pin < 6.0)

    acc = cfg['sequencer']['datasheet_limits']['VMON_acc_codes_55_to_255_fraction']
    tol = div['tolerance_fraction']
    ilkg = cfg['sequencer']['datasheet_limits']['ILKG_adj_max_A']
    thresh_rows = []
    v_range_word = 0
    for ch in cfg['sequencer']['channels']:
        v_range_word |= (ch['range_code'] << ((ch['ch'] - 1) * 2))
        k_nom = (div['bottom_ohm'] / (div['top_ohm'] + div['bottom_ohm'])) if ch['divided'] else 1.0
        te_uv = encode_threshold(ch['range'], ch['target_uv_V'] * k_nom)
        te_ov = encode_threshold(ch['range'], ch['target_ov_V'] * k_nom)
        expected_hex = f'0x{(te_ov << 8) | te_uv:04X}'
        check(f'LTC2937 V_THRESHOLD_{ch["ch"]} bit-exact {expected_hex}', ch['v_threshold_hex'] == expected_hex and 55 <= te_uv <= 255 and 55 <= te_ov <= 255)
        uv_pin = decode_threshold(ch['range'], te_uv)
        ov_pin = decode_threshold(ch['range'], te_ov)
        if ch['divided']:
            k_min = (div['bottom_ohm'] * (1 - tol)) / (div['top_ohm'] * (1 + tol) + div['bottom_ohm'] * (1 - tol))
            k_max = (div['bottom_ohm'] * (1 + tol)) / (div['top_ohm'] * (1 - tol) + div['bottom_ohm'] * (1 + tol))
            leak_shift = ilkg * div['top_ohm']
            uv_min = (uv_pin * (1 - acc) - leak_shift) / k_max
            uv_max = (uv_pin * (1 + acc) + leak_shift) / k_min
            ov_min = (ov_pin * (1 - acc) - leak_shift) / k_max
            ov_max = (ov_pin * (1 + acc) + leak_shift) / k_min
            vdth_min, vdth_typ, vdth_max = [v / k_max for v in [0.05, 0.12, 0.19]]
            vdth_max = 0.19 / k_min
        else:
            uv_min, uv_max = uv_pin * (1 - acc), uv_pin * (1 + acc)
            ov_min, ov_max = ov_pin * (1 - acc), ov_pin * (1 + acc)
            vdth_min, vdth_typ, vdth_max = 0.30, 0.40, 0.50
        thresh_rows.append(dict(
            ch=ch['ch'], source_rail=ch['source_rail'], range=ch['range'],
            v_threshold_hex=ch['v_threshold_hex'],
            uv_nom_V=round(uv_pin / k_nom, 4), uv_min_V=round(uv_min, 4), uv_max_V=round(uv_max, 4),
            ov_nom_V=round(ov_pin / k_nom, 4), ov_min_V=round(ov_min, 4), ov_max_V=round(ov_max, 4),
            vdth_min_V=round(vdth_min, 4), vdth_typ_V=round(vdth_typ, 4), vdth_max_V=round(vdth_max, 4),
            seq_up_pos=ch['seq_up_pos'], async_on_off=ch['async_on_off'],
        ))
    check('LTC2937 V_RANGE word matches channels', f'0x{v_range_word:04X}' == cfg['sequencer']['registers']['0x03_V_RANGE'])
    writecsv('threshold_corners.csv', thresh_rows)

    # 4. Timing corner sweep (ton_delay min/typ/max x ton_max min/typ/max x rail_rise 50/400ms)
    timing_rows = []
    lim = cfg['sequencer']['datasheet_limits']
    for tond_us, tonmax_ms, rise_ms in itertools.product(lim['tOND_us_per_LSB_min_typ_max'], lim['tON_MAX_111b_min_typ_max_ms'], [50.0, 400.0]):
        tond_ms = 3750 * tond_us / 1000.0
        sim = CSQ1Simulator(d, cfg, rip1_populated=True, rrc4_populated=True, ton_delay_ms=tond_ms, ton_max_ms=tonmax_ms)
        inp = dict(vbus_raw_V=5.0, vusb_3v3_V=3.3, vbat_prot_V=3.7, cc_1a5_or_3a=True,
                   uv_run_ok_n=True, pack_temp_ok_n=True, core_temp_ok_n=True, sw_loop_ok_n=True,
                   input_ovp_flt_n=True, input_ilim_flt_n=True, local_on=False)
        run_sequence(sim, 35, inp, rail_rise_ms=rise_ms)
        inp['local_on'] = True
        tr = run_sequence(sim, 260, inp, rail_rise_ms=rise_ms)
        # Also test stalled protected rail at this corner
        sim_st = CSQ1Simulator(d, cfg, rip1_populated=True, rrc4_populated=True, ton_delay_ms=tond_ms, ton_max_ms=tonmax_ms)
        inp['local_on'] = False
        run_sequence(sim_st, 35, inp, rail_rise_ms=rise_ms)
        inp['local_on'] = True
        tr_st = run_sequence(sim_st, 200, inp, rail_rise_ms=rise_ms, stall_protected=True)
        timing_rows.append(dict(
            ton_delay_ms=round(tond_ms, 1), ton_max_ms=tonmax_ms, rail_rise_ms=rise_ms,
            normal_reaches_charge=tr[-1]['CHARGE_CE_ALLOW_HW'],
            stall_latches_timeout=(tr_st[-1]['ul1_fault_reason'] == 'POS1_TON_MAX_TIMEOUT' and not tr_st[-1]['INPUT_ALLOW_HW']),
            margin_to_ton_max_ms=round(tonmax_ms - rise_ms, 1),
        ))
    writecsv('timing_corners.csv', timing_rows)
    check('all 18 LTC2937 timing corners reach charge normally and latch on stall',
          all(r['normal_reaches_charge'] and r['stall_latches_timeout'] for r in timing_rows))

    # 5. Native KiCad 10.0.8 verification
    project = ROOT / 'electronics/kicad_compact_sequencer_B2/mochi_compact_sequencer_B2.kicad_sch'
    native = review(ROOT, d, project, ROOT / 'output/electronics/compact_sequencer_B2', OUT)
    for k in ('connectivity_match', 'instances_match', 'explicit_no_connects_match', 'exclusions_and_ignored_checks_empty'):
        check('native ' + k, native[k])
    erc = load('reports/compact_sequencer_B2/erc.json')
    errors = [v for s in erc['sheets'] for v in s.get('violations', []) if v['severity'] == 'error']
    expected_iso_err = (len(errors) == 1 and errors[0]['type'] == 'power_pin_not_driven')
    check('only declared RRC4 isolated-domain ERC error retained (1 error / 4 inherited warnings)',
          expected_iso_err and native['erc_warnings'] == 4)
    tree = ET.parse(ROOT / 'output/electronics/compact_sequencer_B2/netlist.xml').getroot()
    dnps = {c.get('ref') for c in tree.findall('./components/comp') if c.find('./property[@name="dnp"]') is not None}
    check('all four native DNP links preserved', dnps == {'R39', 'RIP1', 'RRC4', 'RRC5'})
    native.update(
        network_sha256=sha('electronics/compact_sequencer_B2.json'),
        native_project_files=[
            dict(file=str(f.relative_to(ROOT)), sha256=hashlib.sha256(f.read_bytes()).hexdigest())
            for f in sorted(project.parent.iterdir()) if f.is_file()
        ],
    )
    (OUT / 'native_verification.json').write_text(json.dumps(native, indent=2) + '\n')

    # 6. Primary PDF source manifest verification
    sources = load('research/compact_sequencer_B2/source_manifest.json')['sources']
    for r in sources:
        check('primary source ' + r['id'], sha(r['file']) == r['sha256'] and sha(r['text_file']) == r['text_sha256'])

    # 7. Behavioral scenario suite & 128-row output enable cutset
    scenarios, nominal_trace = run_behavioral_suite(d, cfg)
    for sc in scenarios:
        check('scenario: ' + sc['scenario'], sc['passed'])
    writecsv('nominal_trace.csv', nominal_trace)

    cutset_rows = []
    for bits in itertools.product([0, 1], repeat=7):
        aon_rdy, ext_ok, loc_on, rip1, en3, en4, en5 = bits
        hard_permit = bool(aon_rdy and ext_ok and loc_on and rip1)
        cutset_rows.append(dict(
            SEQ_AON_READY=aon_rdy, EXT_HEALTH_OK=ext_ok, LOCAL_ON_RESOLVED=loc_on, RIP1_AUTH=rip1,
            SEQ_EN_INPUT=en3, SEQ_EN_PATH=en4, SEQ_EN_CE=en5,
            INPUT_ALLOW_HW=int(bool(en3) and hard_permit),
            CHARGE_PATH_ALLOW_HW=int(bool(en4) and hard_permit),
            CHARGE_CE_ALLOW_HW=int(bool(en5) and hard_permit),
        ))
    writecsv('enable_cutset.csv', cutset_rows)
    check('128-row output enable cutset enforces zero enables whenever any permit bit is 0',
          all((r['INPUT_ALLOW_HW'] == 0 and r['CHARGE_PATH_ALLOW_HW'] == 0 and r['CHARGE_CE_ALLOW_HW'] == 0)
              for r in cutset_rows if not (r['SEQ_AON_READY'] and r['EXT_HEALTH_OK'] and r['LOCAL_ON_RESOLVED'] and r['RIP1_AUTH'])))

    # 8. Apples-to-apples CB1-comparable IC current, capacitance, startup & thermal pressure ledger
    aon = cfg['new_control_rail']
    a = cfg['pressure_assumptions']
    t = cfg['datasheet_samples']
    alias = {'PACK_SENSOR_VDD': aon, 'CORE_SENSOR_VDD': aon, 'PACK_SENSOR_GND': 'GND', 'CORE_SENSOR_GND': 'GND'}
    resolve = lambda n: alias.get(n, n)

    icrows = []
    inputrows = []
    driver_nets = set()
    for c in d['components']:
        if not c['ref'].startswith('U'):
            continue
        pins = native['libpins'][c['ref'] + '_device']
        mpn = c['part']
        candidates = [n for pin, n in c['pins'].items() if pins[pin][0] in ('VCC', 'VDD')]
        if not candidates:
            continue
        rail = resolve(candidates[0])
        if rail not in (aon, 'VUSB_3V3'):
            continue
        if mpn == 'LTC2937IUHE#PBF':
            base = t['LTC2937_IVPWR_max_A']
            scope = t['LTC2937_scope']
        elif mpn.startswith('SN74LVC'):
            base = t['LVC_ICC_A']
            scope = 'ICC table requires stated input levels and zero output load; DeltaICC/dynamic/output loads separate.'
            for pin, n in c['pins'].items():
                typ = pins[pin][1]
                if typ == 'output' and n is not None and rail == aon:
                    driver_nets.add(n)
                if typ == 'input' and n is not None:
                    nonrail = resolve(n) not in (aon, 'VUSB_3V3', 'GND')
                    inputrows.append(dict(ref=c['ref'], pin=pin, net=n, supply=rail, nonrail_signal=nonrail))
        elif mpn.startswith('TPS3808'):
            base = t['TPS3808_IDD_A']
            scope = t['TPS3808_scope']
        elif mpn.startswith('TMP390'):
            base = t['TMP390_average_IQ_A']
            scope = t['TMP390_scope']
        elif mpn == 'TLV7044PWR':
            base = 4 * t['TLV7044_per_channel_A']
            scope = t['TLV7044_scope']
        elif mpn == 'TLV6700DDCR':
            base = t['TLV6700_IDD_A']
            scope = t['TLV6700_scope']
        elif mpn == 'TUSB320LAIRWBR':
            base = t['TUSB320_UFP_typ_A']
            scope = t['TUSB320_scope']
        else:
            raise AssertionError(('unclassified control IC', c['ref'], mpn))
        icrows.append(dict(ref=c['ref'], part=mpn, rail=rail, current_sample_A=base, scope=scope, source_ids=','.join(c['source_ids'])))

    writecsv('IC_current_ledger.csv', icrows)
    writecsv('LVC_inputs.csv', inputrows)
    aon_ic_count = sum(r['rail'] == aon for r in icrows)
    usb_ic_count = sum(r['rail'] == 'VUSB_3V3' for r in icrows)
    nonrail_total = sum(r['nonrail_signal'] for r in inputrows)
    check('AON IC count materially reduced vs CB1 (42 vs 72)', aon_ic_count < cb1['AON_IC_count'])
    check('nonrail LVC input count materially reduced vs CB1', nonrail_total < cb1['LVC_nonrail_endpoint_count'])

    resistors = []
    for c in d['components']:
        if c['role'] != 'resistor' or c.get('population') == 'DNP' or c.get('value_ohm', 0) <= 0:
            continue
        nets = {resolve(n) for n in c['pins'].values()}
        if aon in nets:
            rail = aon
            kind = 'direct rail, all other nodes forced zero pressure'
        elif 'VUSB_3V3' in nets:
            rail = 'VUSB_3V3'
            kind = 'direct rail, all other nodes forced zero pressure'
        elif nets & driver_nets:
            rail = aon
            kind = 'logic output driven high, other resistor end forced zero pressure'
        else:
            continue
        resistors.append(dict(ref=c['ref'], rail=rail, value_ohm=c['value_ohm'],
                              minimum_ohm=c['value_ohm'] * (1 - c.get('tolerance_fraction', 0.01)), basis=kind))
    # Include LTC2937 High-Range V2 (VUSB_3V3), V5 (SEQ_EN_CE), V6 (AON) RIN = 400k min load explicitly.
    rin_min = cfg['sequencer']['datasheet_limits']['RIN_high_low_min_ohm']
    resistors.append(dict(ref='UL1:V2_RIN', rail='VUSB_3V3', value_ohm=600000, minimum_ohm=rin_min, basis='LTC2937 High-Range V2 min input resistance'))
    resistors.append(dict(ref='UL1:V5_RIN', rail=aon, value_ohm=600000, minimum_ohm=rin_min, basis='LTC2937 High-Range V5 min input resistance'))
    resistors.append(dict(ref='UL1:V6_RIN', rail=aon, value_ohm=600000, minimum_ohm=rin_min, basis='LTC2937 High-Range V6 min input resistance'))
    writecsv('resistor_pressure_branches.csv', resistors)

    caps = []
    for c in d['components']:
        if c['role'] != 'capacitor':
            continue
        nets = {resolve(n) for n in c['pins'].values()}
        if nets == {aon, 'GND'} or nets == {'AUX_MUX_OUT', 'GND'}:
            caps.append(dict(ref=c['ref'], rail='mux output plus migration load', nominal_F=c['value_F']))
        elif nets == {'VUSB_3V3', 'GND'}:
            caps.append(dict(ref=c['ref'], rail='direct USB regulator output', nominal_F=c['value_F']))
    writecsv('capacitance_ledger.csv', caps)
    loadcap = sum(r['nominal_F'] for r in caps if r['rail'].startswith('mux'))
    usbcap = sum(r['nominal_F'] for r in caps if r['rail'].startswith('direct'))
    check('charger BAT capacitor C5 never charged from auxiliary', not any(r['ref'] == 'C5' for r in caps))
    check('migrated AON capacitance reduced vs CB1 (17.2uF)', loadcap < cb1['nominal_mux_and_load_capacitance_F'])

    base_aon = sum(r['current_sample_A'] for r in icrows if r['rail'] == aon)
    base_usb = sum(r['current_sample_A'] for r in icrows if r['rail'] == 'VUSB_3V3')
    lvc_count = sum(r['part'].startswith('SN74LVC') and r['rail'] == aon for r in icrows)
    leak = sum(r['supply'] == aon for r in inputrows) * a['additional_input_leakage_per_LVC_pin_A']
    supervisors = sum(r['part'].startswith('TPS3808') for r in icrows if r['rail'] == aon)
    nonrail_grid = [nonrail_total if x == 'ALL' else x for x in a['nonrail_input_counts_sensitivity']]

    budget = []
    for voltage, nonrail, freq in itertools.product(a['control_voltages_V'], nonrail_grid, a['logic_activity_sensitivity_Hz']):
        res_aon = sum(voltage / r['minimum_ohm'] for r in resistors if r['rail'] == aon)
        res_usb = sum(3.3 / r['minimum_ohm'] for r in resistors if r['rail'] == 'VUSB_3V3')
        mr = supervisors * voltage / t['TPS3808_MR_min_ohm']
        dyn = lvc_count * a['effective_switching_capacitance_per_logic_IC_F'] * voltage * freq
        delta = nonrail * t['LVC_delta_ICC_one_input_A']
        aon_cur = base_aon + res_aon + mr + leak + dyn + delta
        usb_cur = aon_cur + base_usb + res_usb + 10e-6
        budget.append(dict(
            control_V=voltage, nonrail_pressure_inputs=nonrail, activity_Hz=freq,
            IC_table_samples_A=base_aon, resistor_branch_pressure_A=res_aon,
            MR_low_pressure_A=mr, input_leakage_pressure_A=leak,
            dynamic_pressure_A=dyn, delta_ICC_pressure_A=delta,
            AON_pressure_A=aon_cur, direct_USB_pressure_A=base_usb + res_usb + 10e-6,
            total_USB_pressure_A=usb_cur, guaranteed_maximum=False,
        ))
    writecsv('current_pressure.csv', budget)

    usbrows = [r for r in budget if r['control_V'] == 3.3]
    startup = []
    for b, factor, rise in itertools.product(usbrows, a['capacitance_effective_factors'], a['startup_rise_ms_sensitivity']):
        cap = (loadcap + usbcap) * factor
        icap = cap * 3.3 / (rise / 1000.0)
        total = b['total_USB_pressure_A'] + icap + 2 * t['TMP390_startup_typ_A']
        startup.append(dict(
            nonrail_pressure_inputs=b['nonrail_pressure_inputs'], activity_Hz=b['activity_Hz'],
            effective_cap_factor=factor, rise_ms=rise, total_charged_cap_F=cap,
            constant_load_pressure_A=b['total_USB_pressure_A'], capacitor_current_pressure_A=icap,
            sensor_startup_typ_allowance_A=2 * t['TMP390_startup_typ_A'], total_pressure_A=total,
            exceeds_TLV704_150mA=total > t['TLV704_rated_output_A'], is_guaranteed_or_simulated_waveform=False,
        ))
    writecsv('startup_pressure.csv', startup)

    worst = max(usbrows, key=lambda r: r['total_USB_pressure_A'])
    thermal = []
    for vin, ambient, rth in itertools.product(a['USB_raw_voltage_sensitivity_V'], a['ambient_temperature_C'], a['thermal_resistance_sensitivity_K_per_W']):
        power = (vin - 3.3) * worst['total_USB_pressure_A']
        thermal.append(dict(
            USB_raw_V=vin, ambient_C=ambient, assumed_thermal_resistance_K_per_W=rth,
            regulator_dissipation_pressure_W=power, conditional_junction_C=ambient + power * rth,
            not_measured_not_toy_thermal_model=True,
        ))
    writecsv('LDO_thermal_pressure.csv', thermal)

    total_ics = sum(c['ref'].startswith('U') for c in d['components'])
    over_150 = sum(r['exceeds_TLV704_150mA'] for r in startup)
    comparison = dict(
        CB1_total_ICs=cb1['IC_count'], CSQ1_total_ICs=total_ics,
        IC_reduction=cb1['IC_count'] - total_ics,
        IC_reduction_pct=round(100.0 * (cb1['IC_count'] - total_ics) / cb1['IC_count'], 1),
        CB1_AON_ICs=cb1['AON_IC_count'], CSQ1_AON_ICs=aon_ic_count,
        CB1_nonrail_LVC_inputs=cb1['LVC_nonrail_endpoint_count'], CSQ1_nonrail_LVC_inputs=nonrail_total,
        CB1_mux_load_cap_uF=round(cb1['nominal_mux_and_load_capacitance_F'] * 1e6, 2),
        CSQ1_mux_load_cap_uF=round(loadcap * 1e6, 2),
        CB1_USB_pressure_mA=[round(cb1['USB_selected_pressure_min_A'] * 1000, 2), round(cb1['USB_selected_pressure_max_A'] * 1000, 2)],
        CSQ1_USB_pressure_mA=[round(min(r['total_USB_pressure_A'] for r in usbrows) * 1000, 2), round(worst['total_USB_pressure_A'] * 1000, 2)],
        CB1_startup_over_150mA_rows=cb1['startup_over_150mA_pressure_rows'],
        CSQ1_startup_over_150mA_rows=over_150,
        CB1_startup_max_mA=round(cb1['startup_pressure_max_A'] * 1000, 1),
        CSQ1_startup_max_mA=round(max(r['total_pressure_A'] for r in startup) * 1000, 1),
    )
    check('CSQ1 reduces steady-state max USB current pressure vs CB1',
          comparison['CSQ1_USB_pressure_mA'][1] < comparison['CB1_USB_pressure_mA'][1])
    check('CSQ1 reduces startup peak pressure vs CB1',
          comparison['CSQ1_startup_max_mA'] < comparison['CB1_startup_max_mA'])

    result = dict(
        status='CHECKS_PASS_DESIGN_OPEN' if all(r['passed'] for r in checks) else 'FAIL',
        scope='CSQ1 compact LTC2937 convergence bench: native ERC, behavioral counterexamples, and CB1-comparable budget; retains RRC4 undriven ERC error, not electrical or safety approval',
        date=cfg['date'],
        checks=checks,
        scenarios=scenarios,
        native=native,
        IC_count=total_ics,
        AON_IC_count=aon_ic_count,
        direct_USB_IC_count=usb_ic_count,
        LVC_nonrail_endpoint_count=nonrail_total,
        AON_base_IC_table_samples_A=base_aon,
        USB_base_IC_table_samples_A=base_usb,
        nominal_mux_and_load_capacitance_F=loadcap,
        nominal_direct_USB_capacitance_F=usbcap,
        vbus_24v_divider_pin_V=round(vbus_24v_pin, 3),
        divider_thevenin_ohm=round(r_th, 1),
        current_pressure_rows=len(budget),
        startup_rows=len(startup),
        thermal_rows=len(thermal),
        startup_over_150mA_pressure_rows=over_150,
        USB_selected_pressure_min_A=min(r['total_USB_pressure_A'] for r in usbrows),
        USB_selected_pressure_max_A=worst['total_USB_pressure_A'],
        startup_pressure_min_A=min(r['total_pressure_A'] for r in startup),
        startup_pressure_max_A=max(r['total_pressure_A'] for r in startup),
        comparison_vs_CB1=comparison,
        current_main_power_revision='IP1',
        guaranteed_worst_case_current_A=None,
        auxiliary_source_frozen=False,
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
        ERC=[native['erc_errors'], native['erc_warnings']],
        comparison_vs_CB1=comparison,
    ), ensure_ascii=False))
    if result['status'] != 'CHECKS_PASS_DESIGN_OPEN':
        print(json.dumps([r for r in checks if not r['passed']], ensure_ascii=False, indent=2))
        raise SystemExit(1)


if __name__ == '__main__':
    main()
