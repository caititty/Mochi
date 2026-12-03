#include <cmath>
#include <iostream>
#include <string>
#include "body_state_machine.hpp"

using namespace mochi;

struct MockDisplay : DisplayPort {
    Expression last_expr = Expression::BootNeutral;
    int last_brightness = -1;
    void set_expression(Expression e) override { last_expr = e; }
    void set_brightness(int p) override { last_brightness = p; }
};

struct MockTouch : TouchPort {
    bool pressed = false;
    bool read_raw_pressed() override { return pressed; }
};

struct MockServo : ServoPort {
    bool pwm_on = false;
    double angle = 0.0;
    int disable_calls = 0;
    void set_angle_deg(double a) override { pwm_on = true; angle = a; }
    void disable_pwm() override { pwm_on = false; disable_calls++; }
};

struct MockAudio : AudioPort {
    int volume = 0;
    bool muted = true;
    bool mic_on = false;
    void set_volume(int p) override { volume = p; muted = (p == 0); }
    void set_mic_enabled(bool e) override { mic_on = e; }
    void mute_speaker() override { muted = true; }
};

struct MockTelemetry : TelemetryPort {
    Sensors s{};
    BranchFaults bf{};
    Sensors read_sensors() override { return s; }
    BranchFaults read_branch_faults() override { return bf; }
};

static int passed = 0, failed = 0;
static void check(const std::string& name, bool cond) {
    if (cond) {
        passed++;
    } else {
        failed++;
        std::cerr << "FAIL: " << name << "\n";
    }
}

static PolicyThresholds reviewed_cfg() {
    PolicyThresholds cfg{};
    cfg.gate_limits.reviewed = true;
    cfg.gate_limits.min_battery_C = 0.0;
    cfg.gate_limits.max_battery_C = 45.0;
    cfg.gate_limits.min_core_C = 0.0;
    cfg.gate_limits.max_core_C = 60.0;
    cfg.gate_limits.min_cell_V = 3.20;
    cfg.gate_limits.max_cell_V = 4.25;
    cfg.gate_limits.max_angle_deg = 25.0;
    cfg.gate_limits.max_motion_ms = 1500;
    cfg.gate_limits.max_sensor_age_ms = 500;
    cfg.gate_limits.max_volume = 80;
    cfg.gate_limits.max_brightness = 85;
    return cfg;
}

static Sensors nominal_sensors(uint64_t ts) {
    Sensors s{};
    s.valid = true;
    s.battery_C = 30.0;
    s.core_C = 38.0;
    s.cell_V = 3.85;
    s.sampled_ms = ts;
    return s;
}

static AuthContext valid_auth(uint64_t epoch) {
    AuthContext a{};
    a.encrypted_authenticated = true;
    a.owner_bound = true;
    a.session_epoch = epoch;
    a.source = 1;
    return a;
}

int main() {
    // 1. Default unreviewed limits refuse actuation and keep servo disabled
    {
        PolicyThresholds unrev{};
        MockDisplay d; MockTouch t; MockServo sv; MockAudio au; MockTelemetry tel;
        tel.s = nominal_sensors(100);
        BodyStateMachine sm(unrev, d, t, sv, au, tel);
        sm.tick(100, 1, true);
        Command wag{Op::WagTail, 1, 1, 1100, 0, 15.0, 500};
        auto r = sm.handle_remote_command(100, 1, valid_auth(1), wag);
        check("unreviewed limits keep state in Boot", sm.state() == BodyState::Boot);
        check("unreviewed limits reject wag", !r.accepted && !sv.pwm_on);
    }

    // 2. Nominal idle, wag within +-25deg, and F1 servo max_motion_ms automatic PWM cutoff
    {
        MockDisplay d; MockTouch t; MockServo sv; MockAudio au; MockTelemetry tel;
        tel.s = nominal_sensors(1000);
        BodyStateMachine sm(reviewed_cfg(), d, t, sv, au, tel);
        sm.tick(1000, 7, true);
        check("transitions to Idle when healthy", sm.state() == BodyState::Idle);

        Command over_ang{Op::WagTail, 1, 7, 2000, 0, 30.0, 500};
        check("rejects >25deg tail angle", !sm.handle_remote_command(1000, 7, valid_auth(7), over_ang).accepted);

        Command ok_wag{Op::WagTail, 2, 7, 2000, 0, 20.0, 800};
        auto r = sm.handle_remote_command(1000, 7, valid_auth(7), ok_wag);
        check("accepts valid 20deg wag", r.accepted && sv.pwm_on && std::abs(sv.angle - 20.0) < 1e-6);

        // Replay rejected
        check("rejects replayed sequence", !sm.handle_remote_command(1100, 7, valid_auth(7), ok_wag).accepted);

        // After 800ms duration expires, tick MUST disable PWM automatically (F1 thermal safety!)
        tel.s = nominal_sensors(1850);
        sm.tick(1850, 7, true);
        check("auto-disables servo PWM after motion timeout", !sv.pwm_on && !sm.servo_enabled());
    }

    // 3. B4-TH1 Thermal derating (core >= 52C or battery >= 38C) disables servo & caps volume
    {
        MockDisplay d; MockTouch t; MockServo sv; MockAudio au; MockTelemetry tel;
        tel.s = nominal_sensors(1000);
        BodyStateMachine sm(reviewed_cfg(), d, t, sv, au, tel);
        sm.tick(1000, 1, true);
        Command vol{Op::SetVolume, 1, 1, 2000, 75, 0, 0};
        check("sets normal volume 75", sm.handle_remote_command(1000, 1, valid_auth(1), vol).accepted && sm.current_volume() == 75);

        tel.s = nominal_sensors(1200);
        tel.s.core_C = 54.0;
        sm.tick(1200, 1, true);
        check("enters ThermalDerated at 54C core", sm.state() == BodyState::ThermalDerated);
        check("caps volume to 40 when derated", sm.current_volume() == 40 && au.volume == 40);
        Command wag{Op::WagTail, 2, 1, 2200, 0, 15.0, 500};
        check("vetoes servo wag during ThermalDerated", !sm.handle_remote_command(1200, 1, valid_auth(1), wag).accepted && !sv.pwm_on);
    }

    // 4. B4-TH1 Low-battery sag guard (3.40V derates servo; 3.15V enters SafeShutdown)
    {
        MockDisplay d; MockTouch t; MockServo sv; MockAudio au; MockTelemetry tel;
        tel.s = nominal_sensors(1000);
        tel.s.cell_V = 3.40;
        BodyStateMachine sm(reviewed_cfg(), d, t, sv, au, tel);
        sm.tick(1000, 1, true);
        check("enters derated sag-guard at 3.40V", sm.state() == BodyState::ThermalDerated);
        Command wag{Op::WagTail, 1, 1, 2000, 0, 10.0, 400};
        check("blocks servo at 3.40V to prevent 3.0V UV trip", !sm.handle_remote_command(1000, 1, valid_auth(1), wag).accepted);

        tel.s = nominal_sensors(1200);
        tel.s.cell_V = 3.15;
        sm.tick(1200, 1, true);
        check("enters SafeShutdown below 3.20V", sm.state() == BodyState::SafeShutdown && au.muted && !sv.pwm_on);
    }

    // 5. Hard overtemp / PS1 UHOST3 servo branch fault latches FaultLatched & rejects remote clear
    {
        MockDisplay d; MockTouch t; MockServo sv; MockAudio au; MockTelemetry tel;
        tel.s = nominal_sensors(1000);
        BodyStateMachine sm(reviewed_cfg(), d, t, sv, au, tel);
        sm.tick(1000, 1, true);
        Command wag{Op::WagTail, 1, 1, 2000, 0, 15.0, 800};
        check("wag active before fault", sm.handle_remote_command(1000, 1, valid_auth(1), wag).accepted && sv.pwm_on);

        // Inject PS1 UHOST3 servo overcurrent fault!
        tel.s = nominal_sensors(1100);
        tel.bf.servo_ok = false;
        sm.tick(1100, 1, true);
        check("PS1 servo branch fault latches FaultLatched and kills PWM",
              sm.state() == BodyState::FaultLatched && sm.fault_latched() && !sv.pwm_on && au.muted);

        // Fault pin recovers, but latch MUST stay latched (no auto-restart, no remote clear!)
        tel.s = nominal_sensors(1300);
        tel.bf.servo_ok = true;
        sm.tick(1300, 1, true);
        Command stop_cmd{Op::Stop, 2, 1, 2300, 0, 0, 0};
        check("stays FaultLatched even after fault pin clears", sm.state() == BodyState::FaultLatched);
        check("remote command cannot clear latched fault", !sm.handle_remote_command(1300, 1, valid_auth(1), stop_cmd).accepted);

        // Only explicit local power-cycle reset with healthy sensors clears it
        check("local power-cycle reset clears fault", sm.local_power_cycle_reset(tel.s, tel.bf) && !sm.fault_latched());
    }

    // 6. V1 off-state charging lockout & offline fallback & local touch cancel preemption
    {
        MockDisplay d; MockTouch t; MockServo sv; MockAudio au; MockTelemetry tel;
        tel.s = nominal_sensors(1000);
        tel.s.charging = true;
        BodyStateMachine sm(reviewed_cfg(), d, t, sv, au, tel);
        sm.tick(1000, 1, true);
        check("charging forces ChargingLocked", sm.state() == BodyState::ChargingLocked);
        check("voice blocked while charging", !sm.start_voice_interaction(true));

        tel.s = nominal_sensors(1200);
        tel.s.charging = false;
        sm.tick(1200, 1, true);
        check("starts speaking when healthy", sm.start_voice_interaction(true) && sm.state() == BodyState::Speaking);

        // Local touch hold >= 600ms preempts speaking immediately!
        t.pressed = true;
        sm.tick(1300, 1, true);
        tel.s = nominal_sensors(1950);
        sm.tick(1950, 1, true);
        check("local touch hold cancels speaking & mutes audio",
              sm.local_cancel_count() == 1 && au.muted && sm.state() == BodyState::Idle);
        t.pressed = false;

        // Offline drop returns cleanly to Idle & mutes
        sm.start_voice_interaction(true);
        tel.s = nominal_sensors(2100);
        sm.tick(2100, 1, false);
        check("offline drop mutes speaker and returns to Idle", au.muted && sm.state() == BodyState::Idle);
    }

    // 7. Unauthenticated command & stale sensor rejection
    {
        MockDisplay d; MockTouch t; MockServo sv; MockAudio au; MockTelemetry tel;
        tel.s = nominal_sensors(1000);
        BodyStateMachine sm(reviewed_cfg(), d, t, sv, au, tel);
        sm.tick(1000, 1, true);
        AuthContext bad_auth = valid_auth(1);
        bad_auth.encrypted_authenticated = false;
        Command wag{Op::WagTail, 1, 1, 2000, 0, 10.0, 500};
        check("rejects unauthenticated remote command", !sm.handle_remote_command(1000, 1, bad_auth, wag).accepted);

        // Sensor becomes stale (>500ms old)
        sm.tick(1600, 1, true);
        check("stale sensor returns to Boot and blocks actuation", sm.state() == BodyState::Boot && !sv.pwm_on);
    }

    std::cout << "{\"passed\":" << passed << ",\"failed\":" << failed
              << ",\"scope\":\"C++17 host state machine & HAL safety authority checks; ESP-IDF target build and Wokwi pending toolchain authorization\"}\n";
    return failed ? 1 : 0;
}
