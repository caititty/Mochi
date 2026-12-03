#pragma once
#include <cstdint>

namespace mochi {
// Executable local-input contract only. No GPIO, hardware latch or charger
// register driver is implemented. Review flags remain false in real defaults.
enum class ChargePhase { Disabled, Off, Qualify, InputWait, ChargerWait, Charge, Fault };
enum class CcGrant { Unknown, Default, Amp1p5, Amp3 };
struct ChargeConfig {
    bool pack_reviewed=false, circuit_reviewed=false, limits_reviewed=false;
    std::uint64_t sensor_age_ms=0, qualify_ms=0, rail_settle_ms=0, rail_timeout_ms=0, detach_ms=0;
};
struct ChargeSignals {
    std::uint64_t sampled_at_ms=0;
    bool valid=false, usb_present=false, absent_voltage_confirmed=false;
    bool sink_role=false, raw_voltage_ok=false, control_supply_ok=false;
    bool pack_present=false, thermal_ok=false, input_fault_n=false, limit_fault_n=false;
    bool protected_rail_ok=false, charger_rail_ok=false;
    CcGrant grant=CcGrant::Unknown;
};
struct ChargeCommands {
    ChargePhase phase=ChargePhase::Disabled;
    bool input_enable=false, path_enable=false, ce_sink=false, main_inhibit=true;
};
class ChargeSequenceModel {
    const ChargeConfig cfg_;
    ChargePhase phase_=ChargePhase::Off;
    bool trip_=false, clock_seen_=false, detached_=false, qualifying_=false, stable_=false;
    std::uint64_t last_=0, detach_since_=0, qualify_since_=0, stage_since_=0, stable_since_=0;
    CcGrant session_grant_=CcGrant::Unknown;
public:
    explicit ChargeSequenceModel(ChargeConfig cfg):cfg_(cfg){}
    ChargeCommands tick(std::uint64_t now,const ChargeSignals& s) {
        ChargeCommands out;
        const bool reviewed=cfg_.pack_reviewed && cfg_.circuit_reviewed && cfg_.limits_reviewed &&
            cfg_.sensor_age_ms>0 && cfg_.qualify_ms>0 && cfg_.rail_settle_ms>0 &&
            cfg_.rail_timeout_ms>cfg_.rail_settle_ms && cfg_.detach_ms>0;
        const bool clock_ok=!clock_seen_ || now>=last_;
        last_=now;clock_seen_=true;
        const bool fresh=s.valid && s.sampled_at_ms<=now && now-s.sampled_at_ms<=cfg_.sensor_age_ms;
        if (!reviewed) return out;
        const bool detached=fresh && clock_ok && !s.usb_present && s.absent_voltage_confirmed;
        if (detached) {
            if (!detached_) {detach_since_=now;detached_=true;}
            if (now-detach_since_>=cfg_.detach_ms) {trip_=false;phase_=ChargePhase::Off;}
        } else detached_=false;
        if (!clock_ok || !fresh) {trip_=true;detached_=false;}
        if (!s.usb_present) {
            qualifying_=false;stable_=false;
            if (!trip_) phase_=ChargePhase::Off;
            out.phase=trip_?ChargePhase::Fault:ChargePhase::Off;
            out.main_inhibit=trip_ || !detached;
            return out;
        }
        const bool grant_ok=s.grant==CcGrant::Amp1p5 || s.grant==CcGrant::Amp3;
        const bool source=s.sink_role && s.raw_voltage_ok && s.control_supply_ok && grant_ok;
        const bool health=s.pack_present && s.thermal_ok && s.input_fault_n && s.limit_fault_n;
        const bool energized=phase_==ChargePhase::InputWait || phase_==ChargePhase::ChargerWait || phase_==ChargePhase::Charge;
        if (!health || (energized && (!source || s.grant!=session_grant_))) trip_=true;
        if (energized && phase_!=ChargePhase::InputWait && !s.protected_rail_ok) trip_=true;
        if (phase_==ChargePhase::Charge && !s.charger_rail_ok) trip_=true;
        if (trip_) {phase_=ChargePhase::Fault;qualifying_=false;stable_=false;out.phase=phase_;return out;}
        if (!source) {phase_=ChargePhase::Off;qualifying_=false;stable_=false;out.phase=phase_;return out;}
        if (!energized) {
            if (!qualifying_ || session_grant_!=s.grant) {qualifying_=true;qualify_since_=now;session_grant_=s.grant;}
            phase_=ChargePhase::Qualify;
            if (now-qualify_since_>=cfg_.qualify_ms) {phase_=ChargePhase::InputWait;stage_since_=now;stable_=false;}
        } else if (phase_==ChargePhase::InputWait || phase_==ChargePhase::ChargerWait) {
            const bool rail=phase_==ChargePhase::InputWait?s.protected_rail_ok:s.charger_rail_ok;
            if (!rail) stable_=false;
            else if (!stable_) {stable_=true;stable_since_=now;}
            if (now-stage_since_>=cfg_.rail_timeout_ms) {trip_=true;phase_=ChargePhase::Fault;}
            else if (stable_ && now-stable_since_>=cfg_.rail_settle_ms) {
                phase_=phase_==ChargePhase::InputWait?ChargePhase::ChargerWait:ChargePhase::Charge;
                stage_since_=now;stable_=false;
            }
        }
        out.phase=phase_;
        out.input_enable=phase_==ChargePhase::InputWait || phase_==ChargePhase::ChargerWait || phase_==ChargePhase::Charge;
        out.path_enable=phase_==ChargePhase::ChargerWait || phase_==ChargePhase::Charge;
        out.ce_sink=phase_==ChargePhase::Charge;
        return out;
    }
};
}
