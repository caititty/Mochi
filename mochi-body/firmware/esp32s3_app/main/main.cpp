#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "esp_heap_caps.h"
#include "esp_log.h"
#include "esp_random.h"
#include "esp_system.h"
#include "esp_task_wdt.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "nvs_flash.h"

#include "ble_framing_codec.hpp"
#include "body_state_machine.hpp"
#include "esp_audio_synth.hpp"
#include "esp_brain_wss.hpp"
#include "esp_mpu6050.hpp"
#include "esp_peripherals.hpp"
#include "esp_usb_bridge.hpp"
#include "esp_wireless.hpp"
#include "network_manager.hpp"

#ifdef CONFIG_MOCHI_ENABLE_LTE_4G
#error "V1 Standard Edition forbids enabling LTE/4G modem branch."
#endif

static const char* TAG = "mochi_body_app";

namespace {

#if defined(CONFIG_MOCHI_WOKWI_SIM_HARNESS) || !defined(CONFIG_MOCHI_DESKTOP_KIT_MODE)
mochi::PolicyThresholds make_test_thresholds(bool reviewed) {
    mochi::PolicyThresholds cfg{};
    cfg.gate_limits.reviewed = reviewed;
    cfg.gate_limits.min_battery_C = 0.0;
    cfg.gate_limits.max_battery_C = 45.0;   // B4-TH1 ceiling
    cfg.gate_limits.min_core_C = 0.0;
    cfg.gate_limits.max_core_C = 60.0;      // B4-TH1 ceiling
    cfg.gate_limits.min_cell_V = 3.00;      // B4-TH1 sag floor
    cfg.gate_limits.max_cell_V = 4.25;
    cfg.gate_limits.max_angle_deg = 25.0;
    cfg.gate_limits.max_motion_ms = 2000;   // F1 servo stall protection
    cfg.gate_limits.max_sensor_age_ms = 1500;
    cfg.gate_limits.max_volume = 85;
    cfg.gate_limits.max_brightness = 90;
    return cfg;
}
#endif

#ifdef CONFIG_MOCHI_WOKWI_SIM_HARNESS
mochi::Sensors make_nominal_sensors(uint64_t now_ms) {
    mochi::Sensors s{};
    s.valid = true;
    s.battery_C = 31.0;
    s.core_C = 38.0;
    s.cell_V = 3.85;
    s.sampled_ms = now_ms;
    return s;
}

std::vector<uint8_t> build_frame(uint16_t msg_id, uint16_t stream, uint8_t idx, uint8_t count,
                                 uint16_t total, const uint8_t* payload, size_t len) {
    std::vector<uint8_t> out(mochi::ble::kHeaderBytes + len);
    out[0] = static_cast<uint8_t>(msg_id & 0xFF);
    out[1] = static_cast<uint8_t>(msg_id >> 8);
    out[2] = static_cast<uint8_t>(stream & 0xFF);
    out[3] = static_cast<uint8_t>(stream >> 8);
    out[4] = idx;
    out[5] = count;
    out[6] = static_cast<uint8_t>(total & 0xFF);
    out[7] = static_cast<uint8_t>(total >> 8);
    if (len > 0) std::memcpy(out.data() + mochi::ble::kHeaderBytes, payload, len);
    return out;
}

struct SimStats {
    int passed = 0;
    int failed = 0;
    void check(bool cond, const char* name) {
        esp_task_wdt_reset();
        if (cond) {
            ++passed;
            ESP_LOGI(TAG, "[PASS] %s", name);
        } else {
            ++failed;
            ESP_LOGE(TAG, "[FAIL] %s", name);
        }
    }
};

void run_on_target_verification(mochi::hw::EspDisplayPort& disp,
                                mochi::hw::EspTouchPort& touch,
                                mochi::hw::EspServoPort& servo,
                                mochi::hw::EspAudioPort& audio,
                                mochi::hw::EspTelemetryPort& telem) {
    SimStats st{};
    const uint64_t t_start_us = static_cast<uint64_t>(esp_timer_get_time());

    // SIM-01: Default unreviewed limits refuse actuation & keep physical LEDC PWM disabled
    {
        mochi::BodyStateMachine sm(make_test_thresholds(false), disp, touch, servo, audio, telem);
        telem.set_sim_override(true, make_nominal_sensors(100), mochi::BranchFaults{});
        sm.tick(100, 1, true);
        st.check(sm.state() == mochi::BodyState::Boot && !servo.pwm_enabled() && servo.last_duty() == 0,
                 "SIM-01 unreviewed limits stay Boot with LEDC PWM=0");
    }

    // SIM-02: Authenticated WagTail drives real LEDC servo PWM > 0, then F1 timeout drops PWM to 0
    {
        mochi::BodyStateMachine sm(make_test_thresholds(true), disp, touch, servo, audio, telem);
        telem.set_sim_override(true, make_nominal_sensors(1000), mochi::BranchFaults{});
        sm.tick(1000, 1, true);
        mochi::AuthContext auth{true, true, 1, 0};
        mochi::Command wag{mochi::Op::WagTail, 1, 1, 2500, 0, 18.0, 600};
        auto res = sm.handle_remote_command(1000, 1, auth, wag);
        st.check(res.accepted && servo.pwm_enabled() && servo.last_duty() > 0 &&
                     disp.expression() == mochi::Expression::HappyWag,
                 "SIM-02a WagTail accepted and drives real LEDC PWM > 0");

        telem.set_sim_override(true, make_nominal_sensors(1700), mochi::BranchFaults{});
        sm.tick(1700, 1, true);
        st.check(!servo.pwm_enabled() && servo.last_duty() == 0,
                 "SIM-02b F1 max_motion_ms timeout stops LEDC PWM to 0");
    }

    // SIM-03: Touch hold (>=600ms) locally cancels active wag & speaking while offline
    {
        mochi::BodyStateMachine sm(make_test_thresholds(true), disp, touch, servo, audio, telem);
        telem.set_sim_override(true, make_nominal_sensors(2000), mochi::BranchFaults{});
        sm.tick(2000, 1, true);
        mochi::AuthContext auth{true, true, 1, 1};
        mochi::Command wag{mochi::Op::WagTail, 1, 1, 3500, 0, -15.0, 1500};
        sm.handle_remote_command(2000, 1, auth, wag);
        touch.set_sim_override(true, true);
        sm.tick(2100, 1, false);
        sm.tick(2750, 1, false);
        touch.set_sim_override(true, false);
        st.check(!servo.pwm_enabled() && sm.local_cancel_count() == 1 && audio.muted() &&
                     sm.state() == mochi::BodyState::Idle,
                 "SIM-03 touch hold locally cancels wag/audio even offline");
    }

    // SIM-04: B4-TH1 thermal & voltage sag derating + critical low-V SafeShutdown
    {
        mochi::BodyStateMachine sm(make_test_thresholds(true), disp, touch, servo, audio, telem);
        auto s = make_nominal_sensors(3000);
        s.battery_C = 39.5;  // above 38C derate threshold, below 45C hard limit
        telem.set_sim_override(true, s, mochi::BranchFaults{});
        sm.tick(3000, 1, true);
        mochi::AuthContext auth{true, true, 1, 0};
        auto r_wag = sm.handle_remote_command(3000, 1, auth, {mochi::Op::WagTail, 1, 1, 4500, 0, 10.0, 500});
        auto r_vol = sm.handle_remote_command(3000, 1, auth, {mochi::Op::SetVolume, 2, 1, 4500, 80, 0, 0});
        st.check(sm.state() == mochi::BodyState::ThermalDerated && !r_wag.accepted &&
                     r_vol.accepted && sm.current_volume() == 40,
                 "SIM-04a B4-TH1 thermal derate blocks servo and caps volume <= 40");

        s.battery_C = 30.0;
        s.cell_V = 2.95;  // below 3.0V sag floor
        telem.set_sim_override(true, s, mochi::BranchFaults{});
        sm.tick(3200, 1, true);
        st.check(sm.state() == mochi::BodyState::SafeShutdown && !servo.pwm_enabled(),
                 "SIM-04b cell_V < 3.0V enters SafeShutdown");
    }

    // SIM-05: PS1/PS2 branch fault latches FaultLatched; remote clear strictly impossible
    {
        mochi::BodyStateMachine sm(make_test_thresholds(true), disp, touch, servo, audio, telem);
        mochi::BranchFaults bf{};
        bf.servo_ok = false;  // TPS2553 UHOST3 fault low
        telem.set_sim_override(true, make_nominal_sensors(4000), bf);
        sm.tick(4000, 1, true);
        mochi::AuthContext auth{true, true, 1, 0};
        auto r_stop = sm.handle_remote_command(4050, 1, auth, {mochi::Op::Stop, 1, 1, 5000, 0, 0, 0});
        st.check(sm.state() == mochi::BodyState::FaultLatched && sm.fault_latched() && !r_stop.accepted &&
                     disp.expression() == mochi::Expression::FaultSafe,
                 "SIM-05 PS2 branch fault latches FaultLatched and blocks remote clear");
    }

    // SIM-06: Off-state charging lockout rejects remote actuation
    {
        mochi::BodyStateMachine sm(make_test_thresholds(true), disp, touch, servo, audio, telem);
        auto s = make_nominal_sensors(5000);
        s.charging = true;
        telem.set_sim_override(true, s, mochi::BranchFaults{});
        sm.tick(5000, 1, true);
        mochi::AuthContext auth{true, true, 1, 0};
        auto r = sm.handle_remote_command(5050, 1, auth, {mochi::Op::WagTail, 1, 1, 6000, 0, 10.0, 500});
        st.check(sm.state() == mochi::BodyState::ChargingLocked && !r.accepted && !servo.pwm_enabled(),
                 "SIM-06 ChargingLocked rejects remote actuation");
    }

    // SIM-07: Standard-Edition NetworkManager refuses 4G/LTE & invalidates session on WS drop
    {
        mochi::NetworkManager nm(false, false);
        mochi::NetworkInputs nin{};
        nin.wifi_ip = false; nin.wifi_service = false;
        nin.lte_ip = true; nin.lte_service = true; nin.cellular_power_permitted = true;
        nm.tick(0, nin);
        auto d = nm.tick(20000, nin);  // >15s Wi-Fi outage
        const uint64_t backoff_ms = nm.wifi_failed(20000, esp_random());
        const uint64_t ep_before = nm.epoch();
        const uint64_t ep_after = nm.websocket_lost();
        st.check(d.transport == mochi::Transport::Offline && !d.modem_power_request &&
                     backoff_ms >= 500 && backoff_ms <= 600 && ep_after == ep_before + 1,
                 "SIM-07 Standard NetworkManager refuses LTE, applies RNG backoff & bumps epoch on WS drop");
    }

    // SIM-08: BLE body-mgmt/0.2-draft framing + strict JSON parser negative security suite
    {
        mochi::ble::StreamReassembler re(mochi::ble::StreamId::ControlRequest, mochi::ble::kMaxControlJsonBytes);
        std::string valid_json =
            std::string("{\"protocol_version\":\"body-mgmt/0.2-draft\",\"boot_nonce\":\"") +
            mochi::wireless::g_wireless.boot_nonce + "\",\"session_nonce\":\"" +
            mochi::wireless::g_wireless.session_nonce +
            "\",\"session_epoch\":1,\"seq\":1,\"expires_at_device_ms\":2500,\"op\":\"wag_tail\","
            "\"payload\":{\"angle_deg\":15,\"duration_ms\":500}}";
        // Split across MTU=23 (12-byte payload chunks)
        const uint8_t chunks = static_cast<uint8_t>((valid_json.size() + 11) / 12);
        mochi::ble::FrameResult fr{};
        for (uint8_t i = 0; i < chunks; ++i) {
            const size_t off = i * 12;
            const size_t n = std::min<size_t>(12, valid_json.size() - off);
            auto f = build_frame(1, 2, i, chunks, static_cast<uint16_t>(valid_json.size()),
                                 reinterpret_cast<const uint8_t*>(valid_json.data() + off), n);
            fr = re.push_chunk(1000 + i * 10, f.data(), f.size());
        }
        auto parsed = mochi::ble::parse_strict_control_json(
            reinterpret_cast<const char*>(re.message().data()), re.message().size(),
            mochi::wireless::g_wireless.boot_nonce, mochi::wireless::g_wireless.session_nonce);
        st.check(fr.complete && parsed.ok && parsed.cmd.op == mochi::Op::WagTail,
                 "SIM-08a MTU23 multi-chunk BLE framing + strict JSON parse valid command");

        // Negative: duplicate key & client-forged authenticated field must be rejected!
        std::string dup_json =
            std::string("{\"protocol_version\":\"body-mgmt/0.2-draft\",\"boot_nonce\":\"") +
            mochi::wireless::g_wireless.boot_nonce + "\",\"session_nonce\":\"" +
            mochi::wireless::g_wireless.session_nonce +
            "\",\"session_epoch\":1,\"seq\":2,\"seq\":3,\"expires_at_device_ms\":2500,\"op\":\"stop\",\"payload\":{}}";
        auto p_dup = mochi::ble::parse_strict_control_json(
            dup_json.c_str(), dup_json.size(),
            mochi::wireless::g_wireless.boot_nonce, mochi::wireless::g_wireless.session_nonce);

        std::string forge_json =
            std::string("{\"protocol_version\":\"body-mgmt/0.2-draft\",\"authenticated\":true,\"boot_nonce\":\"") +
            mochi::wireless::g_wireless.boot_nonce + "\",\"session_nonce\":\"" +
            mochi::wireless::g_wireless.session_nonce +
            "\",\"session_epoch\":1,\"seq\":2,\"expires_at_device_ms\":2500,\"op\":\"stop\",\"payload\":{}}";
        auto p_forge = mochi::ble::parse_strict_control_json(
            forge_json.c_str(), forge_json.size(),
            mochi::wireless::g_wireless.boot_nonce, mochi::wireless::g_wireless.session_nonce);

        // Negative: wrong stream id & oversized control JSON > 512 B
        auto bad_stream = build_frame(2, 1, 0, 1, 2, reinterpret_cast<const uint8_t*>("{}"), 2);
        auto fr_stream = re.push_chunk(2000, bad_stream.data(), bad_stream.size());
        auto bad_size = build_frame(3, 2, 0, 1, 600, reinterpret_cast<const uint8_t*>("{}"), 2);
        auto fr_size = re.push_chunk(2010, bad_size.data(), bad_size.size());

        st.check(!p_dup.ok && !p_forge.ok &&
                     fr_stream.error == mochi::ble::FrameError::WrongStream &&
                     fr_size.error == mochi::ble::FrameError::Oversized,
                 "SIM-08b rejects duplicate JSON keys, forged auth fields, wrong stream & >512B control");
    }

    // SIM-09: Brain mochi-body-v1-draft WSS adapter (TLS endpoint, hello, cancel_ack barrier, action reject)
    {
        auto ep_ok = mochi::brain::parse_wss_endpoint("wss://10.21.33.8:8443/ws/body");
        auto ep_plain = mochi::brain::parse_wss_endpoint("ws://10.21.33.8:8443/ws/body");
        auto ep_query = mochi::brain::parse_wss_endpoint("wss://10.21.33.8:8443/ws/body?token=1");

        mochi::brain::BrainSession bs("body:mochi-001",
                                      mochi::wireless::g_wireless.boot_nonce,
                                      mochi::wireless::g_wireless.session_nonce);
        const bool began = bs.begin_session(mochi::wireless::g_wireless.session_nonce,
                                            "11111111-2222-4333-8444-555555555555");
        const std::string hello_tx = bs.build_hello_json();
        const std::string server_hello =
            std::string("{\"type\":\"hello\",\"protocol_version\":\"0.1-draft\","
                        "\"transport_profile\":\"mochi-body-v1-draft\",\"device_id\":\"body:mochi-001\","
                        "\"session_id\":\"aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee\","
                        "\"body_context\":{\"boot_nonce\":\"") +
            mochi::wireless::g_wireless.boot_nonce + "\",\"session_nonce\":\"" +
            mochi::wireless::g_wireless.session_nonce +
            "\",\"session_epoch\":1},\"server_time\":\"2026-11-30T10:00:00+00:00\","
            "\"simulated\":true,\"hardware_verified\":false,\"provider_mode\":\"mock\","
            "\"heartbeat_s\":20,\"audio_envelope\":null}";
        auto h_res = bs.handle_server_hello(server_hello.c_str(), server_hello.size(), 6000);
        mochi::Sensors unknown_s{};  // valid=false -> must emit JSON null, never fabricated numbers
        const std::string status_tx = bs.build_body_status_json(
            6050, unknown_s, mochi::BranchFaults{}, true,
            "22222222-3333-4444-8555-666666666666", "2026-11-30T10:00:01+00:00");
        st.check(ep_ok.valid && ep_ok.port == 8443 && !ep_plain.valid && !ep_query.valid &&
                     began && h_res.ok && bs.bound() &&
                     hello_tx.find("\"cancel_ack\":true") != std::string::npos &&
                     status_tx.find("\"cell_v\":null") != std::string::npos,
                 "SIM-09a Brain WSS endpoint validation, hello binding & null-unknown body_status");

        // SIM-09b: text_delta -> cancel -> cancel_ack -> late drop + unreviewed action rejected
        mochi::BodyStateMachine sm(make_test_thresholds(false), disp, touch, servo, audio, telem);
        const std::string td =
            "{\"protocol_version\":\"0.1-draft\",\"device_id\":\"body:mochi-001\","
            "\"session_id\":\"aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee\","
            "\"turn_id\":\"33333333-4444-4555-8666-777777777777\","
            "\"message_id\":\"44444444-5555-4666-8777-888888888888\","
            "\"simulated\":true,\"type\":\"text_delta\",\"payload\":{\"sequence\":0,\"text\":\"hi\"}}";
        const std::string cancel_msg =
            "{\"protocol_version\":\"0.1-draft\",\"device_id\":\"body:mochi-001\","
            "\"session_id\":\"aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee\","
            "\"turn_id\":\"33333333-4444-4555-8666-777777777777\","
            "\"message_id\":\"55555555-6666-4777-8888-999999999999\","
            "\"simulated\":true,\"type\":\"cancel\",\"payload\":{\"scope\":\"turn\"}}";
        const std::string late_td =
            "{\"protocol_version\":\"0.1-draft\",\"device_id\":\"body:mochi-001\","
            "\"session_id\":\"aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee\","
            "\"turn_id\":\"33333333-4444-4555-8666-777777777777\","
            "\"message_id\":\"66666666-7777-4888-8999-aaaaaaaaaaaa\","
            "\"simulated\":true,\"type\":\"text_delta\",\"payload\":{\"sequence\":1,\"text\":\"late\"}}";
        const std::string act_msg =
            "{\"protocol_version\":\"0.1-draft\",\"device_id\":\"body:mochi-001\","
            "\"session_id\":\"aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee\","
            "\"turn_id\":\"77777777-8888-4999-8aaa-bbbbbbbbbbbb\","
            "\"message_id\":\"88888888-9999-4aaa-8bbb-cccccccccccc\","
            "\"simulated\":true,\"type\":\"action\",\"payload\":{\"name\":\"wag_tail\",\"duration_ms\":500}}";
        auto r1 = bs.handle_downlink(td.c_str(), td.size(), 6100, &sm,
                                     "99999999-aaaa-4bbb-8ccc-dddddddddddd", "2026-11-30T10:00:02+00:00");
        auto r2 = bs.handle_downlink(cancel_msg.c_str(), cancel_msg.size(), 6110, &sm,
                                     "99999999-aaaa-4bbb-8ccc-ddddddddddde", "2026-11-30T10:00:02+00:00");
        auto r3 = bs.handle_downlink(late_td.c_str(), late_td.size(), 6120, &sm,
                                     "99999999-aaaa-4bbb-8ccc-dddddddddddf", "2026-11-30T10:00:02+00:00");
        auto r4 = bs.handle_downlink(act_msg.c_str(), act_msg.size(), 6130, &sm,
                                     "99999999-aaaa-4bbb-8ccc-dddddddddddf", "2026-11-30T10:00:02+00:00");
        // Exercise EspTlsBrainTransport argument validation on target (rejects plaintext before socket)
        mochi::brain::EspTlsBrainTransport tls_tx;
        const esp_err_t bad_tls = tls_tx.connect_and_upgrade("ws://10.21.33.8:8443/ws/body",
                                                             "body:mochi-001", "", "", nullptr, 0);
        st.check(r1.ok && r2.ok && r2.replies.size() == 1 &&
                     r2.replies[0].find("\"type\":\"cancel_ack\"") != std::string::npos &&
                     bs.queue_size() == 0 && r3.ok && bs.late_cancelled_drops() == 1 &&
                     r4.ok && r4.replies.size() == 1 &&
                     r4.replies[0].find("\"status\":\"rejected\"") != std::string::npos &&
                     !servo.pwm_enabled() && bad_tls == ESP_ERR_INVALID_ARG,
                 "SIM-09b Brain cancel->cancel_ack barrier, late-turn drop, action rejected & TLS guard");
    }

    // Restore hardware reads (sim override OFF)
    touch.set_sim_override(false);
    telem.set_sim_override(false);

    const uint64_t elapsed_us = static_cast<uint64_t>(esp_timer_get_time()) - t_start_us;
    const size_t free_heap = esp_get_free_heap_size();
    const UBaseType_t stack_hwm = uxTaskGetStackHighWaterMark(nullptr);
    ESP_LOGI(TAG,
             "MOCHI_TARGET_RESULT: status=%s passed=%d failed=%d elapsed_us=%llu free_heap=%u stack_hwm=%u ble_gatt=%d wifi_sta=%d",
             st.failed == 0 ? "PASS" : "FAIL",
             st.passed, st.failed,
             static_cast<unsigned long long>(elapsed_us),
             static_cast<unsigned>(free_heap),
             static_cast<unsigned>(stack_hwm),
             mochi::wireless::g_wireless.ble_gatt_registered ? 1 : 0,
             mochi::wireless::g_wireless.wifi_sta_started ? 1 : 0);
}
#endif

}  // namespace

extern "C" void app_main(void) {
    ESP_LOGI(TAG, "Mochi Body ESP32-S3 Firmware (%s) booting...", mochi::wireless::kFirmwareRev);

    esp_err_t ret = nvs_flash_init();
    if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        ret = nvs_flash_init();
    }
    ESP_ERROR_CHECK(ret);

    // Register current main task with 5-second Task Watchdog
    ESP_ERROR_CHECK(esp_task_wdt_add(nullptr));

    // Generate cryptographically random 128-bit boot & initial session nonces
    mochi::wireless::generate_hex_nonce128(mochi::wireless::g_wireless.boot_nonce);
    mochi::wireless::generate_hex_nonce128(mochi::wireless::g_wireless.session_nonce);
    ESP_LOGI(TAG, "CSPRNG boot_nonce initialized (len=32, redacted from untrusted channels)");

    // Initialize real ESP-IDF hardware ports
    static mochi::hw::EspDisplayPort display;
    static mochi::hw::EspTouchPort touch;
    static mochi::hw::EspServoPort servo;
    static mochi::hw::EspAudioPort audio;
    static mochi::hw::EspTelemetryPort telemetry;

    ESP_ERROR_CHECK(servo.init());
    ESP_ERROR_CHECK(touch.init());
    ESP_ERROR_CHECK(telemetry.init());
    ESP_ERROR_CHECK(display.init());
    ESP_LOGI(TAG, "Hardware ports ready (I2C MAX17048 gauge present=%d)", telemetry.hw_gauge_present() ? 1 : 0);

    // Initialize Standard-Edition Wi-Fi STA & NimBLE GATT Host (LTE disabled at compile time)
    ESP_ERROR_CHECK(mochi::wireless::init_wifi_sta());
    const esp_err_t ble_err = mochi::wireless::init_nimble_gatt();
    if (ble_err != ESP_OK) {
        ESP_LOGW(TAG, "NimBLE init returned %d (expected in simulators without BLE radio)", ble_err);
    }

#ifdef CONFIG_MOCHI_WOKWI_SIM_HARNESS
    run_on_target_verification(display, touch, servo, audio, telemetry);
#endif

#ifdef CONFIG_MOCHI_DESKTOP_KIT_MODE
    // USB Desktop Breadboard Kit Mode: ILI9341 animated face + Dual TTP223 + MPU6050 + Clamped MG90S
    // Enforces local physical servo clamps (+/-25 deg, <=1500ms, mandatory cooldown) and never claims LiPo telemetry.
    static mochi::hw::EspMpu6050Driver imu;
    const esp_err_t imu_err = imu.init(telemetry.i2c_bus());
    if (imu_err == ESP_OK) {
        ESP_LOGI(TAG, "DESKTOP_KIT_MODE: MPU6050 detected (addr=0x%02X who_am_i=0x%02X)",
                 imu.address(), imu.who_am_i());
    } else {
        ESP_LOGW(TAG, "DESKTOP_KIT_MODE: MPU6050 not detected yet (optional during step-by-step bring-up)");
    }
    static mochi::audio::DesktopAudioEngine desk_audio;
    (void)desk_audio.init();
    desk_audio.play(mochi::audio::SoundEffect::BootChime);

    // USB Brain Bridge state shared between UART RX callback and main loop
    struct BridgeShared {
        mochi::audio::DesktopAudioEngine* audio = nullptr;
        mochi::bridge::UsbSerialBridge* bridge = nullptr;
        std::atomic<int> remote_mood{-1};
        std::atomic<uint64_t> remote_mood_until_ms{0};
        std::atomic<bool> ping_chirp{false};
    };
    static mochi::bridge::UsbSerialBridge usb_bridge;
    static BridgeShared bshared{};
    bshared.audio = &desk_audio;
    bshared.bridge = &usb_bridge;

    // Stream live INMP441 16kHz PCM chunks over USB bridge while Push-To-Talk is held
    desk_audio.set_mic_callback(
        [](const int16_t* pcm, size_t samples, void* ctx) {
            auto* bs = static_cast<BridgeShared*>(ctx);
            if (!bs || !bs->bridge || !pcm || samples == 0) return;
            const uint16_t bytes = static_cast<uint16_t>(std::min<size_t>(samples * 2, mochi::bridge::kMaxPayload));
            bs->bridge->send_packet(mochi::bridge::PktType::AudioUpPcm,
                                    reinterpret_cast<const uint8_t*>(pcm), bytes);
        },
        &bshared);

    // Silence text logs on UART0 once binary bridge starts so PCM frames stay 100% clean
    esp_log_level_set("*", ESP_LOG_NONE);
    ESP_ERROR_CHECK(usb_bridge.init(
        [](mochi::bridge::PktType type, const uint8_t* payload, uint16_t len, void* ctx) {
            auto* bs = static_cast<BridgeShared*>(ctx);
            if (!bs || !bs->audio) return;
            const uint64_t now_ms = static_cast<uint64_t>(esp_timer_get_time() / 1000ULL);
            switch (type) {
            case mochi::bridge::PktType::CmdPing:
                bs->ping_chirp.store(true, std::memory_order_release);
                break;
            case mochi::bridge::PktType::CmdSetMood:
                if (len >= 1) {
                    const int m = static_cast<int>(payload[0]);
                    if (m >= 0 && m <= static_cast<int>(mochi::hw::DesktopMood::Speaking)) {
                        bs->remote_mood.store(m, std::memory_order_release);
                        bs->remote_mood_until_ms.store(now_ms + 4500ULL, std::memory_order_release);
                    }
                }
                break;
            case mochi::bridge::PktType::AudioDownStart:
                bs->audio->begin_tts_stream();
                bs->remote_mood.store(static_cast<int>(mochi::hw::DesktopMood::Speaking), std::memory_order_release);
                bs->remote_mood_until_ms.store(now_ms + 30000ULL, std::memory_order_release);
                break;
            case mochi::bridge::PktType::AudioDownPcm:
                bs->audio->push_tts_pcm(payload, len);
                break;
            case mochi::bridge::PktType::AudioDownStop:
                bs->audio->end_tts_stream();
                bs->remote_mood.store(static_cast<int>(mochi::hw::DesktopMood::HappyPet), std::memory_order_release);
                bs->remote_mood_until_ms.store(now_ms + 1600ULL, std::memory_order_release);
                break;
            default:
                break;
            }
        },
        &bshared));

    display.set_brightness(85);
    display.set_desktop_mood(mochi::hw::DesktopMood::IdleCalm, false);

    uint64_t last_interaction_ms = static_cast<uint64_t>(esp_timer_get_time() / 1000ULL);
    uint64_t mood_until_ms = 0;
    uint64_t servo_until_ms = 0;
    uint64_t servo_cooldown_until_ms = 0;
    uint64_t head_press_start_ms = 0;
    double servo_amp_deg = 0.0;
    bool prev_head = false;
    bool prev_belly = false;
    bool prev_upside_down = false;
    bool ptt_active = false;
    mochi::hw::DesktopMood active_mood = mochi::hw::DesktopMood::IdleCalm;
    mochi::hw::DesktopMood last_rendered_mood = mochi::hw::DesktopMood::Sleepy;
    uint64_t last_frame_ms = 0;
    uint64_t last_imu_retry_ms = 0;
    uint32_t anim_tick = 0;
    uint32_t kit_loop = 0;

    while (true) {
        esp_task_wdt_reset();
        const uint64_t now_ms = static_cast<uint64_t>(esp_timer_get_time() / 1000ULL);
        // Auto-retry MPU6050 hot-plug every 2s if not yet detected
        if (!imu.present() && (now_ms - last_imu_retry_ms) >= 2000ULL) {
            last_imu_retry_ms = now_ms;
            (void)imu.init(telemetry.i2c_bus());
        }
        if (bshared.ping_chirp.exchange(false, std::memory_order_acq_rel)) {
            desk_audio.play(mochi::audio::SoundEffect::WakeChirp);
            last_interaction_ms = now_ms;
            display.set_brightness(85);
        }

        const bool head = touch.read_raw_pressed();
        const bool belly = touch.read_belly_pressed();
        const mochi::hw::ImuSample s = imu.read(now_ms);

        // Head touch supports BOTH:
        //   - Short tap (<320ms): cute local HappyPet + tail wag + notifies Brain
        //   - Hold (>=320ms): Push-To-Talk! Records INMP441 -> Mac Brain Bridge -> release to reply!
        if (head && !prev_head) {
            head_press_start_ms = now_ms;
            last_interaction_ms = now_ms;
            display.set_brightness(85);
        } else if (head && prev_head && !ptt_active && (now_ms - head_press_start_ms) >= 320ULL) {
            ptt_active = true;
            active_mood = mochi::hw::DesktopMood::Listening;
            mood_until_ms = now_ms + 15000ULL;
            last_interaction_ms = now_ms;
            desk_audio.play(mochi::audio::SoundEffect::WakeChirp);
            desk_audio.set_recording(true);
            usb_bridge.send_packet(mochi::bridge::PktType::EvtPttStart, nullptr, 0);
        } else if (!head && prev_head) {
            if (ptt_active) {
                ptt_active = false;
                desk_audio.set_recording(false);
                active_mood = mochi::hw::DesktopMood::Thinking;
                mood_until_ms = now_ms + 15000ULL;
                last_interaction_ms = now_ms;
                usb_bridge.send_packet(mochi::bridge::PktType::EvtPttStop, nullptr, 0);
            } else {
                // Short tap -> HappyPet!
                active_mood = mochi::hw::DesktopMood::HappyPet;
                mood_until_ms = now_ms + 2200ULL;
                last_interaction_ms = now_ms;
                display.set_brightness(85);
                desk_audio.play(mochi::audio::SoundEffect::HappyChirp);
                const uint8_t area = 0;  // 0 = head
                usb_bridge.send_packet(mochi::bridge::PktType::EvtTouchShort, &area, 1);
                if (now_ms >= servo_cooldown_until_ms) {
                    servo_amp_deg = 20.0;
                    servo_until_ms = now_ms + 1200ULL;
                    servo_cooldown_until_ms = now_ms + 3700ULL;
                }
            }
        }

        // Priority reactions when not holding PTT
        if (!ptt_active) {
            if (s.valid && s.shaken) {
                active_mood = mochi::hw::DesktopMood::Dizzy;
                mood_until_ms = now_ms + 2500ULL;
                last_interaction_ms = now_ms;
                servo_until_ms = 0;
                servo.disable_pwm();
                display.set_brightness(85);
                desk_audio.play(mochi::audio::SoundEffect::DizzyWarble);
            } else if (s.valid && s.upside_down) {
                active_mood = mochi::hw::DesktopMood::Surprised;
                mood_until_ms = now_ms + 800ULL;
                last_interaction_ms = now_ms;
                servo_until_ms = 0;
                servo.disable_pwm();
                display.set_brightness(85);
                if (!prev_upside_down) {
                    desk_audio.play(mochi::audio::SoundEffect::SurprisedPop);
                }
            } else if (belly && !prev_belly) {
                active_mood = mochi::hw::DesktopMood::Tickled;
                mood_until_ms = now_ms + 1800ULL;
                last_interaction_ms = now_ms;
                display.set_brightness(85);
                desk_audio.play(mochi::audio::SoundEffect::TickleGiggle);
                const uint8_t area = 1;  // 1 = belly
                usb_bridge.send_packet(mochi::bridge::PktType::EvtTouchShort, &area, 1);
                if (now_ms >= servo_cooldown_until_ms) {
                    servo_amp_deg = 15.0;
                    servo_until_ms = now_ms + 700ULL;
                    servo_cooldown_until_ms = now_ms + 3000ULL;
                }
            } else if ((s.valid && s.moved) ||
                       (active_mood == mochi::hw::DesktopMood::Sleepy && desk_audio.latest_mic_rms() > 650)) {
                if (active_mood == mochi::hw::DesktopMood::Sleepy) {
                    desk_audio.play(mochi::audio::SoundEffect::WakeChirp);
                }
                last_interaction_ms = now_ms;
                display.set_brightness(85);
            }
        }

        // Apply remote mood from Mac Brain Bridge (Thinking / Speaking / Brain Emotion)
        const int rm = bshared.remote_mood.exchange(-1, std::memory_order_acq_rel);
        if (rm >= 0 && !ptt_active) {
            active_mood = static_cast<mochi::hw::DesktopMood>(rm);
            mood_until_ms = bshared.remote_mood_until_ms.load(std::memory_order_relaxed);
            last_interaction_ms = now_ms;
            display.set_brightness(85);
        }
        if (desk_audio.is_speaking() && !ptt_active) {
            active_mood = mochi::hw::DesktopMood::Speaking;
            mood_until_ms = now_ms + 500ULL;
            last_interaction_ms = now_ms;
        }

        prev_head = head;
        prev_belly = belly;
        prev_upside_down = (s.valid && s.upside_down);

        // Servo bounded wiggle execution + guaranteed PWM cut-off after duration
        if (servo_until_ms > now_ms) {
            const bool phase_pos = (((now_ms / 250ULL) & 1ULL) == 0ULL);
            servo.set_angle_deg(phase_pos ? servo_amp_deg : -servo_amp_deg);
        } else if (servo.pwm_enabled()) {
            servo.disable_pwm();
        }

        // Mood expiration / Idle sleep transition
        if (!ptt_active && !desk_audio.is_speaking() && now_ms >= mood_until_ms) {
            if ((now_ms - last_interaction_ms) >= 45000ULL) {
                active_mood = mochi::hw::DesktopMood::Sleepy;
                display.set_brightness(35);
            } else {
                active_mood = mochi::hw::DesktopMood::IdleCalm;
                display.set_brightness(85);
            }
        }

        // Smooth anti-aliased animated face rendering
        const bool mood_changed = (active_mood != last_rendered_mood);
        const uint64_t frame_interval_ms =
            (active_mood == mochi::hw::DesktopMood::Dizzy ||
             active_mood == mochi::hw::DesktopMood::Tickled ||
             active_mood == mochi::hw::DesktopMood::Speaking)
                ? 85ULL
                : 140ULL;
        if (mood_changed || (now_ms - last_frame_ms) >= frame_interval_ms) {
            last_frame_ms = now_ms;
            last_rendered_mood = active_mood;
            ++anim_tick;

            mochi::face::FrameParams fp{};
            fp.mood = static_cast<mochi::face::Mood>(static_cast<uint8_t>(active_mood));
            fp.anim_tick = anim_tick;

            if (active_mood == mochi::hw::DesktopMood::IdleCalm) {
                const uint64_t cyc = now_ms % 3800ULL;
                if (cyc < 90ULL) fp.blink_amt = 0.55f;
                else if (cyc < 200ULL) fp.blink_amt = 1.0f;
                else if (cyc < 290ULL) fp.blink_amt = 0.45f;
                else fp.blink_amt = 0.0f;

                const uint64_t g_slot = (now_ms / 5000ULL) % 4ULL;
                if (g_slot == 1ULL) { fp.look_x = -0.85f; fp.look_y = -0.15f; }
                else if (g_slot == 2ULL) { fp.look_x = 0.85f; fp.look_y = -0.10f; }
                else if (g_slot == 3ULL) { fp.look_x = 0.0f; fp.look_y = -0.55f; }
            }
            display.render_desktop_frame(fp);
        }

        if ((kit_loop++ % 60) == 0 && !ptt_active) {
            char hb[128]{};
            const int n = std::snprintf(
                hb, sizeof(hb), "mood=%s imu=%d mic=%ld",
                mochi::hw::desktop_mood_name(active_mood),
                s.valid ? 1 : 0,
                static_cast<long>(desk_audio.latest_mic_rms()));
            if (n > 0) {
                usb_bridge.send_packet(mochi::bridge::PktType::EvtHeartbeat,
                                       reinterpret_cast<const uint8_t*>(hb),
                                       static_cast<uint16_t>(n));
            }
        }
        vTaskDelay(pdMS_TO_TICKS(35));
    }
#else
    // Enter interactive local supervision loop (100ms period; real hardware defaults to reviewed=false!)
    mochi::BodyStateMachine sm(make_test_thresholds(false), display, touch, servo, audio, telemetry);
    mochi::NetworkManager net_mgr(false, false);  // Standard edition: LTE permanently unpopulated
    uint32_t loop_count = 0;

    while (true) {
        esp_task_wdt_reset();
        const uint64_t now_ms = static_cast<uint64_t>(esp_timer_get_time() / 1000ULL);
        mochi::NetworkInputs nin{};
        nin.wifi_ip = mochi::wireless::g_wireless.wifi_has_ip;
        nin.wifi_service = false;  // Service reachability requires authenticated Brain WSS
        auto net_dec = net_mgr.tick(now_ms, nin);
        sm.tick(now_ms, net_dec.epoch, net_dec.transport != mochi::Transport::Offline);

        if ((loop_count++ % 20) == 0) {
            ESP_LOGI(TAG, "Heartbeat t=%llums state=%d expr=%s wifi_ip=%d pwm=%d",
                     static_cast<unsigned long long>(now_ms),
                     static_cast<int>(sm.state()),
                     mochi::hw::expr_name(display.expression()),
                     mochi::wireless::g_wireless.wifi_has_ip ? 1 : 0,
                     servo.pwm_enabled() ? 1 : 0);
        }
        vTaskDelay(pdMS_TO_TICKS(100));
    }
#endif
}
