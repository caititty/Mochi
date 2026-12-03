#include <array>
#include <cstdio>
#include <cstring>
#include <string>

#include "esp_brain_wss.hpp"

namespace {

struct FakeDisplay : mochi::DisplayPort {
    mochi::Expression expr = mochi::Expression::BootNeutral;
    void set_expression(mochi::Expression e) override { expr = e; }
    void set_brightness(int) override {}
};
struct FakeTouch : mochi::TouchPort {
    bool read_raw_pressed() override { return false; }
};
struct FakeServo : mochi::ServoPort {
    bool enabled = false;
    void set_angle_deg(double) override { enabled = true; }
    void disable_pwm() override { enabled = false; }
};
struct FakeAudio : mochi::AudioPort {
    bool muted = true;
    void set_volume(int) override {}
    void set_mic_enabled(bool) override {}
    void mute_speaker() override { muted = true; }
};
struct FakeTelemetry : mochi::TelemetryPort {
    mochi::Sensors s{};
    mochi::BranchFaults f{};
    mochi::Sensors read_sensors() override { return s; }
    mochi::BranchFaults read_branch_faults() override { return f; }
};

int g_pass = 0;
int g_fail = 0;

void expect(bool cond, const char* name) {
    if (cond) {
        ++g_pass;
    } else {
        ++g_fail;
        std::fprintf(stderr, "FAIL: %s\n", name);
    }
}

}  // namespace

int main() {
    using namespace mochi::brain;

    // 1. Endpoint validation
    expect(parse_wss_endpoint("wss://10.21.33.8:8443/ws/body").valid, "valid LAN IP wss endpoint");
    expect(parse_wss_endpoint("wss://kkiedeMac-mini.local:8443/ws/body").valid, "valid mDNS wss endpoint");
    expect(parse_wss_endpoint("wss://brain.example.com/ws/body").port == 443, "default port 443");
    expect(!parse_wss_endpoint("ws://10.21.33.8:8443/ws/body").valid, "reject plaintext ws://");
    expect(!parse_wss_endpoint("wss://10.21.33.8:8443/ws/device").valid, "reject /ws/device path");
    expect(!parse_wss_endpoint("wss://10.21.33.8:8443/ws/body?k=1").valid, "reject query string");
    expect(!parse_wss_endpoint("wss://user:pass@10.21.33.8:8443/ws/body").valid, "reject userinfo");
    expect(!parse_wss_endpoint("wss://10.21.33.8:99999/ws/body").valid, "reject out-of-range port");

    // 2. Identity & credential hygiene
    expect(validate_device_id("body:mochi-001"), "valid device_id");
    expect(!validate_device_id("sim:mochi-001"), "reject non-body prefix");
    expect(!validate_device_id("body:"), "reject empty body suffix");
    expect(validate_device_key("mk_1234567890abcdef1234567890abcdef"), "valid 35-char key");
    expect(!validate_device_key("short_key"), "reject <32-char key");
    expect(!validate_device_key("mk_1234567890abcdef1234567890abc def"), "reject whitespace in key");

    // 3. UUID v4 & RFC 6455 client masking / server decoding
    std::array<uint8_t, 16> raw_id{1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16};
    expect(validate_uuid_format(format_uuid_v4(raw_id)), "uuid v4 format");

    const std::string sample = "{\"hello\":true}";
    std::array<uint8_t, 4> mask{0x37, 0xFA, 0x21, 0x3D};
    auto client_frame = encode_ws_client_frame(0x1, reinterpret_cast<const uint8_t*>(sample.data()),
                                               sample.size(), mask);
    expect(client_frame.size() == 2 + 4 + sample.size(), "client frame size");
    expect((client_frame[0] == 0x81) && ((client_frame[1] & 0x80) != 0), "FIN=1 opcode=1 MASK=1");

    // Server frame decode (unmasked valid, masked rejected, oversized rejected)
    std::vector<uint8_t> srv_frame{0x81, static_cast<uint8_t>(sample.size())};
    srv_frame.insert(srv_frame.end(), sample.begin(), sample.end());
    size_t consumed = 0;
    auto dec_ok = decode_ws_server_frame(srv_frame.data(), srv_frame.size(), consumed);
    expect(dec_ok.valid && dec_ok.payload == sample && consumed == srv_frame.size(), "decode server text frame");
    auto dec_masked = decode_ws_server_frame(client_frame.data(), client_frame.size(), consumed);
    expect(!dec_masked.valid, "reject masked server frame");

    // 4. Full BrainSession handshake, null-unknown status, cancel_ack barrier, action reject & reconnect
    const std::string boot_n = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa";
    const std::string sess_n1 = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb";
    const std::string sess_n2 = "cccccccccccccccccccccccccccccccc";
    BrainSession bs("body:mochi-001", boot_n, sess_n1);
    expect(bs.begin_session(sess_n1, "11111111-2222-4333-8444-555555555555"), "begin session 1");
    expect(bs.epoch() == 1, "epoch starts at 1");
    const std::string hello_json = bs.build_hello_json();
    expect(hello_json.find("\"actions\":[]") != std::string::npos &&
               hello_json.find("\"cancel_ack\":true") != std::string::npos,
           "hello advertises actions=[] and cancel_ack=true");

    // Reject forged hardware_verified=true or library_token
    const std::string bad_hello =
        "{\"type\":\"hello\",\"protocol_version\":\"0.1-draft\",\"transport_profile\":\"mochi-body-v1-draft\","
        "\"device_id\":\"body:mochi-001\",\"session_id\":\"aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee\","
        "\"body_context\":{\"boot_nonce\":\"" + boot_n + "\",\"session_nonce\":\"" + sess_n1 +
        "\",\"session_epoch\":1},\"server_time\":\"2026-11-30T10:00:00+00:00\","
        "\"simulated\":true,\"hardware_verified\":true,\"provider_mode\":\"mock\","
        "\"heartbeat_s\":20,\"audio_envelope\":null}";
    expect(!bs.handle_server_hello(bad_hello.c_str(), bad_hello.size(), 1000).ok,
           "reject hardware_verified=true in hello");

    const std::string good_hello =
        "{\"type\":\"hello\",\"protocol_version\":\"0.1-draft\",\"transport_profile\":\"mochi-body-v1-draft\","
        "\"device_id\":\"body:mochi-001\",\"session_id\":\"aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee\","
        "\"body_context\":{\"boot_nonce\":\"" + boot_n + "\",\"session_nonce\":\"" + sess_n1 +
        "\",\"session_epoch\":1},\"server_time\":\"2026-11-30T10:00:00+00:00\","
        "\"simulated\":true,\"hardware_verified\":false,\"provider_mode\":\"mock\","
        "\"heartbeat_s\":20,\"audio_envelope\":null}";
    expect(bs.handle_server_hello(good_hello.c_str(), good_hello.size(), 1000).ok && bs.bound(),
           "accept valid server hello");

    // Unknown telemetry must be null
    mochi::Sensors unknown{};
    const std::string st_json = bs.build_body_status_json(
        1050, unknown, mochi::BranchFaults{}, true,
        "22222222-3333-4444-8555-666666666666", "2026-11-30T10:00:01+00:00");
    expect(st_json.find("\"cell_v\":null") != std::string::npos &&
               st_json.find("\"core_c\":null") != std::string::npos &&
               st_json.find("\"percent\":null") != std::string::npos,
           "unknown sensors stay JSON null");

    FakeDisplay disp;
    FakeTouch touch;
    FakeServo servo;
    FakeAudio audio;
    FakeTelemetry telem;
    mochi::PolicyThresholds thr{};  // reviewed=false by default!
    mochi::BodyStateMachine sm(thr, disp, touch, servo, audio, telem);

    // Enqueue text_delta, cancel turn, verify cancel_ack, duplicate cancel idempotency & late drop
    const std::string td0 =
        "{\"protocol_version\":\"0.1-draft\",\"device_id\":\"body:mochi-001\","
        "\"session_id\":\"aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee\","
        "\"turn_id\":\"33333333-4444-4555-8666-777777777777\","
        "\"message_id\":\"44444444-5555-4666-8777-888888888888\","
        "\"simulated\":true,\"type\":\"text_delta\",\"payload\":{\"sequence\":0,\"text\":\"hello\"}}";
    expect(bs.handle_downlink(td0.c_str(), td0.size(), 1100, &sm,
                              "99999999-aaaa-4bbb-8ccc-dddddddddd01", "2026-11-30T10:00:02+00:00").ok &&
               bs.queue_size() == 1,
           "enqueue valid text_delta");

    const std::string cancel1 =
        "{\"protocol_version\":\"0.1-draft\",\"device_id\":\"body:mochi-001\","
        "\"session_id\":\"aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee\","
        "\"turn_id\":\"33333333-4444-4555-8666-777777777777\","
        "\"message_id\":\"55555555-6666-4777-8888-999999999999\","
        "\"simulated\":true,\"type\":\"cancel\",\"payload\":{\"scope\":\"turn\"}}";
    auto r_c1 = bs.handle_downlink(cancel1.c_str(), cancel1.size(), 1110, &sm,
                                   "99999999-aaaa-4bbb-8ccc-dddddddddd02", "2026-11-30T10:00:02+00:00");
    expect(r_c1.ok && r_c1.replies.size() == 1 && bs.queue_size() == 0 &&
               r_c1.replies[0].find("\"cancel_id\":\"55555555-6666-4777-8888-999999999999\"") != std::string::npos,
           "cancel stops queue and emits matching cancel_ack");

    // Exact duplicate cancel returns cached cancel_ack without faulting
    auto r_c1_dup = bs.handle_downlink(cancel1.c_str(), cancel1.size(), 1115, &sm,
                                       "99999999-aaaa-4bbb-8ccc-dddddddddd03", "2026-11-30T10:00:02+00:00");
    expect(r_c1_dup.ok && r_c1_dup.replies.size() == 1 && r_c1_dup.replies[0] == r_c1.replies[0],
           "duplicate cancel returns cached cancel_ack");

    // Late text_delta for cancelled turn dropped cleanly
    const std::string td1 =
        "{\"protocol_version\":\"0.1-draft\",\"device_id\":\"body:mochi-001\","
        "\"session_id\":\"aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee\","
        "\"turn_id\":\"33333333-4444-4555-8666-777777777777\","
        "\"message_id\":\"66666666-7777-4888-8999-aaaaaaaaaaaa\","
        "\"simulated\":true,\"type\":\"text_delta\",\"payload\":{\"sequence\":1,\"text\":\"late\"}}";
    auto r_late = bs.handle_downlink(td1.c_str(), td1.size(), 1120, &sm,
                                     "99999999-aaaa-4bbb-8ccc-dddddddddd04", "2026-11-30T10:00:02+00:00");
    expect(r_late.ok && bs.queue_size() == 0 && bs.late_cancelled_drops() == 1,
           "late frame on cancelled turn dropped");

    // Action rejected & servo stays off
    const std::string act =
        "{\"protocol_version\":\"0.1-draft\",\"device_id\":\"body:mochi-001\","
        "\"session_id\":\"aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee\","
        "\"turn_id\":\"77777777-8888-4999-8aaa-bbbbbbbbbbbb\","
        "\"message_id\":\"88888888-9999-4aaa-8bbb-cccccccccccc\","
        "\"simulated\":true,\"type\":\"action\",\"payload\":{\"name\":\"wag_tail\",\"duration_ms\":500}}";
    auto r_act = bs.handle_downlink(act.c_str(), act.size(), 1130, &sm,
                                    "99999999-aaaa-4bbb-8ccc-dddddddddd05", "2026-11-30T10:00:02+00:00");
    expect(r_act.ok && r_act.replies.size() == 1 && !servo.enabled &&
               r_act.replies[0].find("\"status\":\"rejected\"") != std::string::npos,
           "unreviewed action returns rejected without enabling servo");

    // Speech audio rejected & disconnects session
    const std::string audio_msg =
        "{\"protocol_version\":\"0.1-draft\",\"device_id\":\"body:mochi-001\","
        "\"session_id\":\"aaaaaaaa-bbbb-4ccc-8ddd-eeeeeeeeeeee\","
        "\"turn_id\":\"77777777-8888-4999-8aaa-bbbbbbbbbbbb\","
        "\"message_id\":\"88888888-9999-4aaa-8bbb-cccccccccccd\","
        "\"simulated\":true,\"type\":\"speech_audio\",\"payload\":{}}";
    auto r_aud = bs.handle_downlink(audio_msg.c_str(), audio_msg.size(), 1140, &sm,
                                    "99999999-aaaa-4bbb-8ccc-dddddddddd06", "2026-11-30T10:00:02+00:00");
    expect(!r_aud.ok && !bs.bound(), "unadvertised speech_audio disconnects session");

    // Reconnect increments epoch
    expect(bs.begin_session(sess_n2, "11111111-2222-4333-8444-555555555556") && bs.epoch() == 2,
           "reconnect increments session_epoch to 2");

    std::printf("{\"passed\":%d,\"failed\":%d}\n", g_pass, g_fail);
    return g_fail == 0 ? 0 : 1;
}
