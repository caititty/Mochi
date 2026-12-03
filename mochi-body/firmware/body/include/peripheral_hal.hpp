#pragma once
#include <cstdint>
#include "control_gate.hpp"

namespace mochi {

enum class Expression {
    BootNeutral,
    IdleCalm,
    Listening,
    Speaking,
    HappyWag,
    ChargingLocked,
    ThermalDerated,
    FaultSafe,
    Sleeping
};

struct BranchFaults {
    // Active-low hardware flags from PS1 TPS2553 host branches (true = healthy/high, false = fault/low)
    bool mcu_ok = true;
    bool audio_ok = true;
    bool servo_ok = true;
};

struct DisplayPort {
    virtual ~DisplayPort() = default;
    virtual void set_expression(Expression expr) = 0;
    virtual void set_brightness(int pct) = 0;
};

struct TouchPort {
    virtual ~TouchPort() = default;
    virtual bool read_raw_pressed() = 0;
};

struct ServoPort {
    virtual ~ServoPort() = default;
    virtual void set_angle_deg(double angle_deg) = 0;
    virtual void disable_pwm() = 0;
};

struct AudioPort {
    virtual ~AudioPort() = default;
    virtual void set_volume(int pct) = 0;
    virtual void set_mic_enabled(bool enabled) = 0;
    virtual void mute_speaker() = 0;
};

struct TelemetryPort {
    virtual ~TelemetryPort() = default;
    virtual Sensors read_sensors() = 0;
    virtual BranchFaults read_branch_faults() = 0;
};

}  // namespace mochi
