#pragma once
#include <cstdint>

namespace mochi {
// Behavioral reference for candidate hardware/firmware coordination. No GPIO,
// analog circuit, comparator timing, or actual hardware latch is implemented.
enum class UsbGrant { Absent, Unknown, Default, Amp1p5, Amp3 };
enum class PowerMode { Unreviewed, Off, QualifyingUsb, Charging, Running, Inhibited };
struct PowerReview {
    bool pack_and_ntc_reviewed=false;
    bool hardware_power_chain_reviewed=false;
    bool limits_reviewed=false;
    bool lte_populated=false; // V1 is always false.
    std::uint64_t max_sensor_age_ms=0;
    std::uint64_t usb_qualification_ms=0;
};
struct PowerInputs {
    std::uint64_t sampled_at_ms=0;
    bool samples_valid=false;
    bool local_switch_on=false;
    bool pack_present=false;
    bool run_voltage_ok=false;
    bool battery_hardware_ok=false;
    bool core_hardware_ok=false;
    bool overcurrent_ok=false;
    bool usb_present=false;
    bool usb_role_is_sink=false;
    bool usb_voltage_ok=false;
    UsbGrant usb_grant=UsbGrant::Absent;
};
struct PowerRequests {
    bool actuator=false;
    bool amplifier=false;
    bool modem=false;
    // No field may clear a hardware trip, arm the local switch, change limits,
    // alter USB grant, or assert a safety sensor.
};
struct PowerOutputs {
    PowerMode mode=PowerMode::Unreviewed;
    bool main_enable=false;
    bool charger_enable=false;
    bool actuator_enable=false;
    bool amplifier_enable=false;
    bool modem_enable=false;
};

class PowerSupervisorModel {
    const PowerReview review_;
    bool off_seen_=false;
    bool run_armed_=false;
    bool previous_switch_=false;
    bool run_trip_=false;
    bool charge_trip_=false;
    bool last_usb_present_=false;
    UsbGrant previous_grant_=UsbGrant::Absent;
    bool qualifying_=false;
    std::uint64_t usb_since_=0;
    bool clock_seen_=false;
    std::uint64_t last_ms_=0;
public:
    explicit PowerSupervisorModel(PowerReview review):review_(review){}
    PowerOutputs tick(std::uint64_t now, const PowerInputs& in,
                      const PowerRequests& request) {
        PowerOutputs out;
        const bool reviewed=review_.pack_and_ntc_reviewed &&
            review_.hardware_power_chain_reviewed && review_.limits_reviewed &&
            review_.max_sensor_age_ms>0 && review_.usb_qualification_ms>0;
        const bool clock_ok=!clock_seen_ || now>=last_ms_;
        clock_seen_=true; last_ms_=now;
        const bool fresh=in.samples_valid && in.sampled_at_ms<=now &&
            now-in.sampled_at_ms<=review_.max_sensor_age_ms;
        const bool common_ok=clock_ok && fresh && in.pack_present &&
            in.battery_hardware_ok && in.core_hardware_ok && in.overcurrent_ok;
        // Physical faults and invalid local sensor evidence disarm immediately.
        if (!common_ok) {
            run_trip_=true; run_armed_=false;
            if (in.usb_present) charge_trip_=true;
        }
        // Observing physical OFF is required before any future rising edge.
        if (!in.local_switch_on) {
            off_seen_=true; run_armed_=false;
        }
        // USB insertion inhibits RUN even before CC qualification. Removing USB
        // does not restart a tail that was active before charging.
        if (in.usb_present) {
            run_armed_=false; off_seen_=false;
        }
        const bool local_rising=in.local_switch_on && !previous_switch_;
        if (local_rising && off_seen_ && !in.usb_present && common_ok && in.run_voltage_ok) {
            run_trip_=false; run_armed_=true; off_seen_=false;
        }
        if (!in.run_voltage_ok) { run_trip_=true; run_armed_=false; }
        previous_switch_=in.local_switch_on;
        if (!in.usb_present) {
            charge_trip_=false; qualifying_=false;
        }
        const bool sufficient_grant=in.usb_grant==UsbGrant::Amp1p5 || in.usb_grant==UsbGrant::Amp3;
        const bool source_ok=in.usb_present && in.usb_role_is_sink &&
            in.usb_voltage_ok && sufficient_grant;
        if (!source_ok) qualifying_=false;
        if (source_ok && (!qualifying_ || !last_usb_present_ || previous_grant_!=in.usb_grant)) {
            qualifying_=true; usb_since_=now;
        }
        last_usb_present_=in.usb_present; previous_grant_=in.usb_grant;
        if (!reviewed) return out;
        out.mode=PowerMode::Off;
        if (in.usb_present) {
            out.mode=(common_ok && !charge_trip_ && source_ok)?PowerMode::QualifyingUsb:PowerMode::Inhibited;
            if (common_ok && !charge_trip_ && source_ok && qualifying_ && now-usb_since_>=review_.usb_qualification_ms) {
                out.mode=PowerMode::Charging; out.charger_enable=true;
            }
        } else if (common_ok && !run_trip_ && run_armed_ && in.local_switch_on && in.run_voltage_ok) {
            out.mode=PowerMode::Running; out.main_enable=true;
            out.actuator_enable=request.actuator;
            out.amplifier_enable=request.amplifier;
            out.modem_enable=review_.lte_populated && request.modem;
        } else if (!common_ok || (in.local_switch_on && (!run_armed_ || run_trip_))) {
            out.mode=PowerMode::Inhibited;
        }
        return out;
    }
};
}
