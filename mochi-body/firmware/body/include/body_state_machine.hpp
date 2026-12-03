#pragma once
#include <algorithm>
#include <cstdint>
#include "control_gate.hpp"
#include "peripheral_hal.hpp"

namespace mochi {

enum class BodyState {
    Boot,
    Idle,
    Listening,
    Speaking,
    ChargingLocked,
    ThermalDerated,
    FaultLatched,
    SafeShutdown
};

struct PolicyThresholds {
    // Anchored to B4-TH1 thermal & voltage-sag findings; reviewed must be true for actuation.
    LocalLimits gate_limits{};
    double derate_battery_C = 38.0;
    double derate_core_C = 52.0;
    double low_batt_derate_V = 3.45;
    int derated_max_volume = 40;
    int derated_max_brightness = 45;
    uint32_t touch_debounce_ms = 60;
    uint32_t touch_cancel_hold_ms = 600;
};

struct IntentResult {
    bool accepted = false;
    Reject gate_rejection = Reject::None;
    const char* reason = "OK";
};

class BodyStateMachine {
public:
    BodyStateMachine(PolicyThresholds cfg,
                     DisplayPort& display,
                     TouchPort& touch,
                     ServoPort& servo,
                     AudioPort& audio,
                     TelemetryPort& telemetry)
        : cfg_(cfg),
          gate_(cfg.gate_limits),
          display_(display),
          touch_(touch),
          servo_(servo),
          audio_(audio),
          telemetry_(telemetry) {
        enter_safe_idle_outputs(Expression::BootNeutral);
    }

    BodyState state() const { return state_; }
    bool fault_latched() const { return fault_latched_; }
    bool servo_enabled() const { return servo_active_; }
    int current_volume() const { return volume_; }
    int current_brightness() const { return brightness_; }
    uint32_t local_cancel_count() const { return cancel_count_; }

    void tick(uint64_t now_ms, uint64_t local_epoch, bool brain_connected) {
        last_now_ms_ = now_ms;
        last_epoch_ = local_epoch;
        const Sensors s = telemetry_.read_sensors();
        const BranchFaults bf = telemetry_.read_branch_faults();
        last_sensors_ = s;
        last_faults_ = bf;

        // 1. Touch debounce & local cancel gesture (always active even offline)
        const bool raw = touch_.read_raw_pressed();
        if (raw) {
            if (!touch_down_) {
                touch_down_ = true;
                touch_start_ms_ = now_ms;
                cancel_fired_for_hold_ = false;
            } else if (!cancel_fired_for_hold_ && now_ms >= touch_start_ms_ + cfg_.touch_cancel_hold_ms) {
                cancel_fired_for_hold_ = true;
                cancel_count_++;
                local_cancel_active_actions();
            }
        } else {
            touch_down_ = false;
            cancel_fired_for_hold_ = false;
        }

        // 2. Unreviewed limits guard (must stay Boot/safe before comparing numeric thresholds)
        if (!cfg_.gate_limits.reviewed) {
            enter_safe_idle_outputs(Expression::BootNeutral);
            state_ = BodyState::Boot;
            return;
        }

        // 3. Hard fault checks (cannot be cleared remotely!)
        const bool sensor_stale = (!s.valid) || (now_ms < s.sampled_ms) ||
                                  (now_ms - s.sampled_ms > cfg_.gate_limits.max_sensor_age_ms);
        const bool hard_thermal = s.valid && (s.battery_C >= cfg_.gate_limits.max_battery_C ||
                                              s.core_C >= cfg_.gate_limits.max_core_C ||
                                              s.battery_C < cfg_.gate_limits.min_battery_C ||
                                              s.core_C < cfg_.gate_limits.min_core_C);
        const bool branch_fault = (!bf.mcu_ok) || (!bf.audio_ok) || (!bf.servo_ok);

        if (s.hardware_trip || hard_thermal || branch_fault || s.jammed) {
            latch_fault();
            return;
        }

        if (fault_latched_) {
            enter_safe_idle_outputs(Expression::FaultSafe);
            state_ = BodyState::FaultLatched;
            return;
        }

        // 3. V1 off-state charging lockout
        if (s.charging) {
            enter_safe_idle_outputs(Expression::ChargingLocked);
            state_ = BodyState::ChargingLocked;
            return;
        }

        // 4. Critical low-battery shutdown (B4-TH1 sag floor)
        if (s.valid && s.cell_V < cfg_.gate_limits.min_cell_V) {
            enter_safe_idle_outputs(Expression::Sleeping);
            state_ = BodyState::SafeShutdown;
            return;
        }

        // 5. Stale/unreviewed guard keeps actuators strictly disabled
        if (!cfg_.gate_limits.reviewed || sensor_stale) {
            enter_safe_idle_outputs(Expression::BootNeutral);
            state_ = BodyState::Boot;
            return;
        }

        // 6. B4-TH1 thermal or low-battery sag derating (disables servo, caps volume/brightness)
        const bool derate_thermal = (s.battery_C >= cfg_.derate_battery_C) || (s.core_C >= cfg_.derate_core_C);
        const bool derate_sag = (s.cell_V < cfg_.low_batt_derate_V);
        if (derate_thermal || derate_sag) {
            gate_.local_stop();
            servo_.disable_pwm();
            servo_active_ = false;
            volume_ = std::min(volume_, cfg_.derated_max_volume);
            brightness_ = std::min(brightness_, cfg_.derated_max_brightness);
            audio_.set_volume(volume_);
            display_.set_brightness(brightness_);
            display_.set_expression(Expression::ThermalDerated);
            state_ = BodyState::ThermalDerated;
            return;
        }

        // 7. Continuous ControlGate tick (enforces F1 servo max_motion_ms timeout!)
        if (!gate_.tick(now_ms, local_epoch, s)) {
            if (servo_active_) {
                servo_.disable_pwm();
                servo_active_ = false;
            }
        }

        // 8. Offline fallback
        if (!brain_connected) {
            if (state_ == BodyState::Speaking || state_ == BodyState::Listening) {
                audio_.mute_speaker();
                audio_.set_mic_enabled(false);
            }
            if (!servo_active_) {
                display_.set_expression(Expression::IdleCalm);
            }
            state_ = BodyState::Idle;
            return;
        }

        if (state_ == BodyState::Boot || state_ == BodyState::ChargingLocked ||
            state_ == BodyState::ThermalDerated || state_ == BodyState::SafeShutdown) {
            state_ = BodyState::Idle;
            display_.set_expression(Expression::IdleCalm);
        }
    }

    IntentResult handle_remote_command(uint64_t now_ms, uint64_t local_epoch,
                                       const AuthContext& auth, const Command& cmd) {
        // Remote commands can NEVER clear a latched hardware/thermal/branch fault
        if (fault_latched_ || state_ == BodyState::FaultLatched) {
            return {false, Reject::Safety, "FAULT_LATCHED_NO_REMOTE_CLEAR"};
        }
        if (state_ == BodyState::ChargingLocked) {
            return {false, Reject::Safety, "CHARGING_LOCKED"};
        }
        if (state_ == BodyState::SafeShutdown || state_ == BodyState::Boot) {
            return {false, Reject::Safety, "NOT_READY_FOR_ACTUATION"};
        }
        if (cmd.op == Op::WagTail && state_ == BodyState::ThermalDerated) {
            return {false, Reject::Safety, "DERATED_SERVO_DISABLED"};
        }

        const Result res = gate_.request(now_ms, local_epoch, auth, cmd, last_sensors_);
        if (!res.accepted()) {
            return {false, res.rejection, "CONTROL_GATE_REJECTED"};
        }

        switch (cmd.op) {
        case Op::Stop:
        case Op::Sleep:
            local_cancel_active_actions();
            return {true, Reject::None, "STOPPED"};
        case Op::SetVolume: {
            int capped = res.applied_value;
            if (state_ == BodyState::ThermalDerated) {
                capped = std::min(capped, cfg_.derated_max_volume);
            }
            volume_ = capped;
            audio_.set_volume(volume_);
            return {true, Reject::None, "VOLUME_SET"};
        }
        case Op::SetBrightness: {
            int capped = res.applied_value;
            if (state_ == BodyState::ThermalDerated) {
                capped = std::min(capped, cfg_.derated_max_brightness);
            }
            brightness_ = capped;
            display_.set_brightness(brightness_);
            return {true, Reject::None, "BRIGHTNESS_SET"};
        }
        case Op::WagTail:
            servo_.set_angle_deg(cmd.angle_deg);
            servo_active_ = true;
            display_.set_expression(Expression::HappyWag);
            return {true, Reject::None, "WAG_STARTED"};
        default:
            return {false, Reject::UnknownOperation, "UNKNOWN_OP"};
        }
    }

    bool start_voice_interaction(bool speaking) {
        if (fault_latched_ || state_ == BodyState::ChargingLocked ||
            state_ == BodyState::SafeShutdown || state_ == BodyState::Boot) {
            return false;
        }
        if (speaking) {
            audio_.set_mic_enabled(false);
            audio_.set_volume(state_ == BodyState::ThermalDerated
                                  ? std::min(volume_, cfg_.derated_max_volume)
                                  : volume_);
            display_.set_expression(Expression::Speaking);
            if (state_ != BodyState::ThermalDerated) state_ = BodyState::Speaking;
        } else {
            audio_.mute_speaker();
            audio_.set_mic_enabled(true);
            display_.set_expression(Expression::Listening);
            if (state_ != BodyState::ThermalDerated) state_ = BodyState::Listening;
        }
        return true;
    }

    // Only an explicit physical local reset / power cycle can clear a latched fault.
    bool local_power_cycle_reset(const Sensors& fresh_s, const BranchFaults& fresh_bf) {
        if (fresh_s.hardware_trip || fresh_s.jammed || !fresh_s.valid ||
            !fresh_bf.mcu_ok || !fresh_bf.audio_ok || !fresh_bf.servo_ok) {
            return false;
        }
        fault_latched_ = false;
        enter_safe_idle_outputs(Expression::BootNeutral);
        state_ = BodyState::Boot;
        return true;
    }

private:
    void latch_fault() {
        fault_latched_ = true;
        enter_safe_idle_outputs(Expression::FaultSafe);
        state_ = BodyState::FaultLatched;
    }

    void local_cancel_active_actions() {
        gate_.local_stop();
        servo_.disable_pwm();
        servo_active_ = false;
        audio_.mute_speaker();
        audio_.set_mic_enabled(false);
        if (!fault_latched_ && state_ != BodyState::ChargingLocked && state_ != BodyState::SafeShutdown) {
            display_.set_expression(Expression::IdleCalm);
            if (state_ != BodyState::ThermalDerated) state_ = BodyState::Idle;
        }
    }

    void enter_safe_idle_outputs(Expression expr) {
        gate_.local_stop();
        servo_.disable_pwm();
        servo_active_ = false;
        audio_.mute_speaker();
        audio_.set_mic_enabled(false);
        display_.set_expression(expr);
    }

    PolicyThresholds cfg_;
    ControlGate gate_;
    DisplayPort& display_;
    TouchPort& touch_;
    ServoPort& servo_;
    AudioPort& audio_;
    TelemetryPort& telemetry_;

    BodyState state_ = BodyState::Boot;
    bool fault_latched_ = false;
    bool servo_active_ = false;
    int volume_ = 50;
    int brightness_ = 70;
    bool touch_down_ = false;
    bool cancel_fired_for_hold_ = false;
    uint64_t touch_start_ms_ = 0;
    uint32_t cancel_count_ = 0;
    uint64_t last_now_ms_ = 0;
    uint64_t last_epoch_ = 0;
    Sensors last_sensors_{};
    BranchFaults last_faults_{};
};

}  // namespace mochi
