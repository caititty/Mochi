#!/usr/bin/env python3
"""Ideal pin-graph behavioral simulator for CSQ1 (LTC2937 + external safety/recovery collar).

Not SPICE, not asynchronous sub-millisecond timing, not physical safety approval.
"""
import copy


def decode_threshold(range_name, code):
    if range_name == 'HIGH':
        return round(0.9 + code / 50.0, 4)
    if range_name == 'LOW':
        return round(0.45 + code / 100.0, 4)
    if range_name == 'POS_ADJ':
        return round(0.18 + code / 250.0, 4)
    raise ValueError(range_name)


class CSQ1Simulator:
    def __init__(self, network, cfg, *, rip1_populated=False, rrc5_populated=False,
                 rrc4_populated=True, ton_delay_ms=300.0, ton_max_ms=655.0,
                 ce_ton_max_ms=41.0, por_delay_ms=300.0):
        self.cfg = cfg
        self.rip1_populated = rip1_populated
        self.rrc5_populated = rrc5_populated
        self.rrc4_populated = rrc4_populated
        self.ton_delay_ms = ton_delay_ms
        self.ton_max_ms = ton_max_ms
        self.ce_ton_max_ms = ce_ton_max_ms
        self.por_delay_ms = por_delay_ms
        self.div_ratio = (
            cfg['sequencer']['divider_5v_channels']['bottom_ohm']
            / (cfg['sequencer']['divider_5v_channels']['top_ohm']
               + cfg['sequencer']['divider_5v_channels']['bottom_ohm'])
        )
        # Extract UV/OV thresholds directly from configured LTC2937 register words.
        self.ch_limits = {}
        for ch in cfg['sequencer']['channels']:
            word = int(ch['v_threshold_hex'], 16)
            ov_code = (word >> 8) & 0xFF
            uv_code = word & 0xFF
            uv_pin = decode_threshold(ch['range'], uv_code)
            ov_pin = decode_threshold(ch['range'], ov_code)
            scale = (1.0 / self.div_ratio) if ch['divided'] else 1.0
            vdth_pin = 0.12 if ch['range'] == 'POS_ADJ' else 0.40
            self.ch_limits[ch['ch']] = dict(
                uv=uv_pin * scale, ov=ov_pin * scale, vdth=vdth_pin * scale,
            )
        self.reset()

    def reset(self):
        # External collar state
        self.por_timer_ms = 0.0
        self.seq_aon_ready = False
        self.seq_off_seen = False
        self.seq_armed = False
        self.prev_local_on = False
        # LTC2937 state machine
        self.ul1_restored = False
        self.ul1_restore_ms = 0.0
        self.ul1_state = 'OFF'  # OFF, POS1_DELAY, POS1_WAIT, POS2_DELAY, POS2_WAIT, POS3_DELAY, POS3_WAIT, SUPV, FAULT
        self.ul1_timer_ms = 0.0
        self.ul1_fault_latched = False
        self.ul1_fault_reason = None
        self.ul1_en = {3: False, 4: False, 5: False}
        self.prev_seq_on_cmd = False
        # Plant rail state (simple ramp fixture)
        self.vbus_protected_V = 0.0
        self.chg_in_V = 0.0
        self.time_ms = 0.0
        self.i2c_rejected_writes = 0

    def attempt_i2c_command(self, cmd):
        """Model WP=HIGH + i2c_on_off_mask=0 hardware protection."""
        self.i2c_rejected_writes += 1
        return dict(cmd=cmd, accepted=False, reason='WP_HIGH_AND_I2C_ON_OFF_MASK_ZERO')

    def _in_window(self, ch, voltage):
        lim = self.ch_limits[ch]
        return lim['uv'] <= voltage <= lim['ov']

    def _discharged(self, ch, voltage):
        return voltage < self.ch_limits[ch]['vdth']

    def step(self, dt_ms, inputs, *, rail_rise_ms=50.0, stall_protected=False,
             stall_charger=False, force_protected_V=None, force_chg_in_V=None,
             force_ul1_faultb_stuck_high=False, force_ul1_en_stuck_high=False):
        self.time_ms += dt_ms
        # Determine AON control rail voltage from TPS2116 priority MUX (USB VIN1 priority over VBAT VIN2)
        vusb_3v3 = inputs.get('vusb_3v3_V', 3.3)
        vbat_prot = inputs.get('vbat_prot_V', 3.7)
        if not self.rrc4_populated:
            aon_V = 0.0
        elif vusb_3v3 >= 2.8:
            aon_V = vusb_3v3
        else:
            aon_V = vbat_prot

        aon_alive = aon_V >= 2.85
        if not aon_alive:
            self.por_timer_ms = 0.0
            self.seq_aon_ready = False
            self.seq_off_seen = False
            self.seq_armed = False
            self.ul1_restored = False
            self.ul1_restore_ms = 0.0
            self.ul1_state = 'OFF'
            self.ul1_timer_ms = 0.0
            self.ul1_fault_latched = False
            self.ul1_fault_reason = None
            self.ul1_en = {3: False, 4: False, 5: False}
            self.prev_local_on = bool(inputs.get('local_on', False))
            self.prev_seq_on_cmd = False
            self.vbus_protected_V = 0.0
            self.chg_in_V = 0.0
            return self._snapshot(aon_V, inputs, False, False, False, False, False, False)

        # UCSQ8 TPS3808G30DBVR POR timer (300ms)
        if aon_V >= 2.90:
            self.por_timer_ms += dt_ms
            if self.por_timer_ms >= self.por_delay_ms:
                self.seq_aon_ready = True
        else:
            self.por_timer_ms = 0.0
            self.seq_aon_ready = False

        # UL1 EEPROM auto-restore (tRT <= 2ms)
        self.ul1_restore_ms += dt_ms
        if self.ul1_restore_ms >= 2.0:
            self.ul1_restored = True

        # External sensors & UCSQ1 CC qualifier
        vbus_raw = inputs.get('vbus_raw_V', 5.0)
        cc_1a5_or_3a = bool(inputs.get('cc_1a5_or_3a', True))
        cc_src_ok = (vusb_3v3 >= 3.12) and cc_1a5_or_3a
        uv_run_ok_n = bool(inputs.get('uv_run_ok_n', vbat_prot >= 3.2))
        pack_temp_ok = bool(inputs.get('pack_temp_ok_n', True))
        core_temp_ok = bool(inputs.get('core_temp_ok_n', True))
        sw_loop_ok = bool(inputs.get('sw_loop_ok_n', True))
        ovp_flt_n = bool(inputs.get('input_ovp_flt_n', True))
        ilim_flt_n = bool(inputs.get('input_ilim_flt_n', True))
        local_on = bool(inputs.get('local_on', False))
        local_off = not local_on

        # UCSQ2 dual-path battery qualification (RRC5 DNP unless test fixture)
        recovery_build_auth = bool(self.rrc5_populated and inputs.get('pack_recovery_evidence_fixture', False))
        chg_batt_qual_ok = uv_run_ok_n or recovery_build_auth

        # UCSQ3..UCSQ5 external hardware health aggregation
        ext_health_ok = all([
            chg_batt_qual_ok, pack_temp_ok, core_temp_ok,
            sw_loop_ok, ovp_flt_n, ilim_flt_n, cc_src_ok,
        ])

        # Wired-OR SEQ_FAULT_N (FAULTB): pulled low by UCSQ6 when ext_health_ok=0 OR by UL1 internal fault
        ext_pulling_faultb = not ext_health_ok
        ul1_sees_ext_faultb = ext_pulling_faultb and (not force_ul1_faultb_stuck_high)

        # Evaluate UL1 FAULTB exit condition (p.45): ON low and sequenced supplies discharged
        v5_V = aon_V if self.ul1_en[5] else 0.0
        all_seq_discharged = (
            self._discharged(3, self.vbus_protected_V)
            and self._discharged(4, self.chg_in_V)
            and self._discharged(5, v5_V)
        )
        if self.ul1_fault_latched and (not self.prev_seq_on_cmd) and all_seq_discharged and (not ul1_sees_ext_faultb):
            # Per LTC2937 p.31 & p.44-45: taking ON low with supplies discharged allows future re-arm,
            # while STATUS_INFORMATION / MONITOR_STATUS_HISTORY retain ul1_fault_reason until the next sequence-up.
            self.ul1_fault_latched = False
            self.ul1_state = 'OFF'

        seq_fault_n = (not ext_pulling_faultb) and (not self.ul1_fault_latched)
        if force_ul1_faultb_stuck_high:
            seq_fault_n = not self.ul1_fault_latched

        # UCSQ12..UCSQ14 local-confirm arm latch + hard permit
        seq_arm_base_ok = self.seq_aon_ready and ext_health_ok
        seq_health_clr_n = seq_arm_base_ok and seq_fault_n
        if not seq_health_clr_n:
            self.seq_off_seen = False
        elif local_off:
            self.seq_off_seen = True

        seq_arm_clr_n = seq_health_clr_n and self.seq_off_seen
        if not seq_arm_clr_n:
            self.seq_armed = False
        elif local_on and (not self.prev_local_on):
            self.seq_armed = True
        self.prev_local_on = local_on

        csq_build_charge_auth = self.rip1_populated
        csq_hard_permit = seq_arm_base_ok and local_on and csq_build_charge_auth
        seq_on_cmd = self.seq_armed and csq_hard_permit

        # Run side check (strictly requires real UV_RUN_OK_N and raw USB absent; independent of RRC5)
        run_allow_hw = False  # R39 always DNP; also requires UV_RUN_OK_N & USB absent

        # Step UL1 (LTC2937) state machine
        def trip_ul1(reason):
            self.ul1_fault_latched = True
            self.ul1_fault_reason = reason
            self.ul1_state = 'FAULT'
            self.ul1_en = {3: False, 4: False, 5: False}

        if self.ul1_restored:
            if ul1_sees_ext_faultb and self.ul1_state not in ('OFF', 'FAULT'):
                trip_ul1('EXTERNAL_FAULTB')
            elif self.ul1_state == 'FAULT':
                self.ul1_en = {3: False, 4: False, 5: False}
            elif not seq_on_cmd:
                if self.ul1_state in ('POS1_DELAY', 'POS1_WAIT', 'POS2_DELAY', 'POS2_WAIT', 'POS3_DELAY', 'POS3_WAIT'):
                    # Dropping ON mid-sequence is a CONTROL fault (p.43) -> immediate off
                    self.ul1_en = {3: False, 4: False, 5: False}
                    self.ul1_state = 'OFF'
                else:
                    self.ul1_en = {3: False, 4: False, 5: False}
                    self.ul1_state = 'OFF'
            else:
                # seq_on_cmd is HIGH
                pre_on_ok = (
                    self._in_window(1, vbus_raw)
                    and self._in_window(2, vusb_3v3)
                    and self._in_window(6, aon_V)
                )
                if self.ul1_state == 'OFF':
                    if not pre_on_ok:
                        trip_ul1('PRE_ON_RAIL_WINDOW')
                    elif all_seq_discharged:
                        self.ul1_fault_reason = None
                        self.ul1_state = 'POS1_DELAY'
                        self.ul1_timer_ms = 0.0
                elif self.ul1_state == 'POS1_DELAY':
                    if not pre_on_ok:
                        trip_ul1('PRE_ON_SUPERVISOR')
                    else:
                        self.ul1_timer_ms += dt_ms
                        if self.ul1_timer_ms >= self.ton_delay_ms:
                            self.ul1_en[3] = True
                            self.ul1_state = 'POS1_WAIT'
                            self.ul1_timer_ms = 0.0
                elif self.ul1_state == 'POS1_WAIT':
                    if not pre_on_ok or self.vbus_protected_V > self.ch_limits[3]['ov']:
                        trip_ul1('POS1_SUPERVISOR')
                    elif self._in_window(3, self.vbus_protected_V):
                        self.ul1_state = 'POS2_DELAY'
                        self.ul1_timer_ms = 0.0
                    else:
                        self.ul1_timer_ms += dt_ms
                        if self.ul1_timer_ms >= self.ton_max_ms:
                            trip_ul1('POS1_TON_MAX_TIMEOUT')
                elif self.ul1_state == 'POS2_DELAY':
                    if not pre_on_ok or not self._in_window(3, self.vbus_protected_V):
                        trip_ul1('POS2_SUPERVISOR')
                    else:
                        self.ul1_timer_ms += dt_ms
                        if self.ul1_timer_ms >= self.ton_delay_ms:
                            self.ul1_en[4] = True
                            self.ul1_state = 'POS2_WAIT'
                            self.ul1_timer_ms = 0.0
                elif self.ul1_state == 'POS2_WAIT':
                    if not pre_on_ok or not self._in_window(3, self.vbus_protected_V) or self.chg_in_V > self.ch_limits[4]['ov']:
                        trip_ul1('POS2_SUPERVISOR')
                    elif self._in_window(4, self.chg_in_V):
                        self.ul1_state = 'POS3_DELAY'
                        self.ul1_timer_ms = 0.0
                    else:
                        self.ul1_timer_ms += dt_ms
                        if self.ul1_timer_ms >= self.ton_max_ms:
                            trip_ul1('POS2_TON_MAX_TIMEOUT')
                elif self.ul1_state == 'POS3_DELAY':
                    if not pre_on_ok or not self._in_window(3, self.vbus_protected_V) or not self._in_window(4, self.chg_in_V):
                        trip_ul1('POS3_SUPERVISOR')
                    else:
                        self.ul1_timer_ms += dt_ms
                        if self.ul1_timer_ms >= self.ton_delay_ms:
                            self.ul1_en[5] = True
                            self.ul1_state = 'POS3_WAIT'
                            self.ul1_timer_ms = 0.0
                elif self.ul1_state == 'POS3_WAIT':
                    v5_now = aon_V if self.ul1_en[5] else 0.0
                    if not pre_on_ok or not self._in_window(3, self.vbus_protected_V) or not self._in_window(4, self.chg_in_V):
                        trip_ul1('POS3_SUPERVISOR')
                    elif self._in_window(5, v5_now):
                        self.ul1_state = 'SUPV'
                    else:
                        self.ul1_timer_ms += dt_ms
                        if self.ul1_timer_ms >= self.ce_ton_max_ms:
                            trip_ul1('POS3_TON_MAX_TIMEOUT')
                elif self.ul1_state == 'SUPV':
                    v5_now = aon_V if self.ul1_en[5] else 0.0
                    if not (pre_on_ok and self._in_window(3, self.vbus_protected_V)
                            and self._in_window(4, self.chg_in_V) and self._in_window(5, v5_now)):
                        trip_ul1('SUPERVISOR_RAIL_LOSS')

        # If UL1 just tripped, immediately reflect FAULTB clear on external arm latch on next cycle
        if self.ul1_fault_latched:
            self.seq_off_seen = False
            self.seq_armed = False
            seq_on_cmd = False
        self.prev_seq_on_cmd = seq_on_cmd

        # Independent external second cutoff gates (UCSQ15, UCSQ16)
        en3_eff = True if force_ul1_en_stuck_high else self.ul1_en[3]
        en4_eff = True if force_ul1_en_stuck_high else self.ul1_en[4]
        en5_eff = True if force_ul1_en_stuck_high else self.ul1_en[5]

        input_allow_hw = en3_eff and csq_hard_permit
        charge_path_allow_hw = en4_eff and csq_hard_permit
        charge_ce_allow_hw = en5_eff and csq_hard_permit

        # Update simple rail ramp plant
        ramp_step = (vbus_raw / max(rail_rise_ms, dt_ms)) * dt_ms
        if force_protected_V is not None:
            self.vbus_protected_V = force_protected_V
        elif input_allow_hw and (not stall_protected):
            self.vbus_protected_V = min(vbus_raw, self.vbus_protected_V + ramp_step)
        else:
            self.vbus_protected_V = max(0.0, self.vbus_protected_V - ramp_step * 2.0)

        if force_chg_in_V is not None:
            self.chg_in_V = force_chg_in_V
        elif charge_path_allow_hw and (not stall_charger) and self.vbus_protected_V >= 4.0:
            self.chg_in_V = min(self.vbus_protected_V, self.chg_in_V + ramp_step)
        else:
            self.chg_in_V = max(0.0, self.chg_in_V - ramp_step * 2.0)

        return self._snapshot(
            aon_V, inputs, ext_health_ok, csq_hard_permit,
            input_allow_hw, charge_path_allow_hw, charge_ce_allow_hw, run_allow_hw,
        )

    def _snapshot(self, aon_V, inputs, ext_health_ok, hard_permit,
                  in_allow, path_allow, ce_allow, run_allow):
        return dict(
            time_ms=round(self.time_ms, 1),
            aon_V=round(aon_V, 3),
            vbus_protected_V=round(self.vbus_protected_V, 3),
            chg_in_V=round(self.chg_in_V, 3),
            seq_aon_ready=self.seq_aon_ready,
            seq_off_seen=self.seq_off_seen,
            seq_armed=self.seq_armed,
            ext_health_ok=ext_health_ok,
            csq_hard_permit=hard_permit,
            ul1_state=self.ul1_state,
            ul1_fault_latched=self.ul1_fault_latched,
            ul1_fault_reason=self.ul1_fault_reason,
            INPUT_ALLOW_HW=in_allow,
            CHARGE_PATH_ALLOW_HW=path_allow,
            CHARGE_CE_ALLOW_HW=ce_allow,
            RUN_ALLOW_HW=run_allow,
        )
