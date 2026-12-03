#include <cassert>
#include <cstdio>
#include <cstring>
#include <iostream>
#include <string>
#include <vector>

#include "ble_framing_codec.hpp"

namespace {

int g_passed = 0;
int g_failed = 0;

void check(bool cond, const char* name) {
    if (cond) {
        ++g_passed;
    } else {
        ++g_failed;
        std::cerr << "FAIL: " << name << "\n";
    }
}

std::vector<uint8_t> mk_frame(uint16_t mid, uint16_t stream, uint8_t idx, uint8_t cnt,
                              uint16_t total, const std::string& payload) {
    std::vector<uint8_t> out(mochi::ble::kHeaderBytes + payload.size());
    out[0] = static_cast<uint8_t>(mid & 0xFF);
    out[1] = static_cast<uint8_t>(mid >> 8);
    out[2] = static_cast<uint8_t>(stream & 0xFF);
    out[3] = static_cast<uint8_t>(stream >> 8);
    out[4] = idx;
    out[5] = cnt;
    out[6] = static_cast<uint8_t>(total & 0xFF);
    out[7] = static_cast<uint8_t>(total >> 8);
    std::memcpy(out.data() + mochi::ble::kHeaderBytes, payload.data(), payload.size());
    return out;
}

}  // namespace

int main() {
    constexpr const char* kBoot = "0123456789abcdef0123456789abcdef";
    constexpr const char* kSess = "fedcba9876543210fedcba9876543210";

    // 1. MTU23 (12-byte payload) multi-chunk reassembly + valid wag_tail
    {
        mochi::ble::StreamReassembler re(mochi::ble::StreamId::ControlRequest, mochi::ble::kMaxControlJsonBytes);
        std::string msg =
            std::string("{\"protocol_version\":\"body-mgmt/0.2-draft\",\"boot_nonce\":\"") + kBoot +
            "\",\"session_nonce\":\"" + kSess +
            "\",\"session_epoch\":3,\"seq\":7,\"expires_at_device_ms\":5000,\"op\":\"wag_tail\","
            "\"payload\":{\"angle_deg\":18.5,\"duration_ms\":900}}";
        const uint8_t cnt = static_cast<uint8_t>((msg.size() + 11) / 12);
        mochi::ble::FrameResult fr{};
        for (uint8_t i = 0; i < cnt; ++i) {
            auto f = mk_frame(11, 2, i, cnt, static_cast<uint16_t>(msg.size()), msg.substr(i * 12, 12));
            fr = re.push_chunk(1000 + i * 20, f.data(), f.size());
        }
        auto pr = mochi::ble::parse_strict_control_json(
            reinterpret_cast<const char*>(re.message().data()), re.message().size(), kBoot, kSess);
        check(fr.complete && fr.error == mochi::ble::FrameError::None, "MTU23 multi-chunk completes");
        check(pr.ok && pr.cmd.op == mochi::Op::WagTail && pr.cmd.seq == 7 &&
                  pr.cmd.session_epoch == 3 && pr.cmd.duration_ms == 900,
              "Valid wag_tail parsed accurately");
    }

    // 2. Valid set_volume, set_brightness, stop, sleep
    {
        std::string v = std::string("{\"protocol_version\":\"body-mgmt/0.2-draft\",\"boot_nonce\":\"") + kBoot +
                        "\",\"session_nonce\":\"" + kSess +
                        "\",\"session_epoch\":1,\"seq\":1,\"expires_at_device_ms\":2000,\"op\":\"set_volume\",\"payload\":{\"percent\":65}}";
        auto pv = mochi::ble::parse_strict_control_json(v.c_str(), v.size(), kBoot, kSess);
        check(pv.ok && pv.cmd.op == mochi::Op::SetVolume && pv.cmd.value == 65, "set_volume parsed");

        std::string b = std::string("{\"protocol_version\":\"body-mgmt/0.2-draft\",\"boot_nonce\":\"") + kBoot +
                        "\",\"session_nonce\":\"" + kSess +
                        "\",\"session_epoch\":1,\"seq\":2,\"expires_at_device_ms\":2000,\"op\":\"set_brightness\",\"payload\":{\"percent\":40}}";
        auto pb = mochi::ble::parse_strict_control_json(b.c_str(), b.size(), kBoot, kSess);
        check(pb.ok && pb.cmd.op == mochi::Op::SetBrightness && pb.cmd.value == 40, "set_brightness parsed");

        std::string s = std::string("{\"protocol_version\":\"body-mgmt/0.2-draft\",\"boot_nonce\":\"") + kBoot +
                        "\",\"session_nonce\":\"" + kSess +
                        "\",\"session_epoch\":1,\"seq\":3,\"expires_at_device_ms\":2000,\"op\":\"stop\",\"payload\":{}}";
        auto ps = mochi::ble::parse_strict_control_json(s.c_str(), s.size(), kBoot, kSess);
        check(ps.ok && ps.cmd.op == mochi::Op::Stop, "stop parsed");

        std::string sl = std::string("{\"protocol_version\":\"body-mgmt/0.2-draft\",\"boot_nonce\":\"") + kBoot +
                         "\",\"session_nonce\":\"" + kSess +
                         "\",\"session_epoch\":1,\"seq\":4,\"expires_at_device_ms\":2000,\"op\":\"sleep\",\"payload\":{}}";
        auto psl = mochi::ble::parse_strict_control_json(sl.c_str(), sl.size(), kBoot, kSess);
        check(psl.ok && psl.cmd.op == mochi::Op::Sleep, "sleep parsed");
    }

    // 3. Framing negative tests: wrong stream, oversized, out-of-order, duplicate, interleave, timeout, length mismatch
    {
        mochi::ble::StreamReassembler re(mochi::ble::StreamId::ControlRequest, mochi::ble::kMaxControlJsonBytes);
        auto ws = mk_frame(1, 1, 0, 1, 2, "{}");
        check(re.push_chunk(100, ws.data(), ws.size()).error == mochi::ble::FrameError::WrongStream, "Rejects wrong stream");

        auto ov = mk_frame(2, 2, 0, 1, 513, "{}");
        check(re.push_chunk(100, ov.data(), ov.size()).error == mochi::ble::FrameError::Oversized, "Rejects >512B control");

        auto oo = mk_frame(3, 2, 1, 2, 4, "ab");
        check(re.push_chunk(100, oo.data(), oo.size()).error == mochi::ble::FrameError::OutOfOrderOrDuplicate, "Rejects idx!=0 start");

        auto c0 = mk_frame(4, 2, 0, 2, 4, "ab");
        check(re.push_chunk(100, c0.data(), c0.size()).error == mochi::ble::FrameError::None, "Accepts chunk 0");
        auto dup = mk_frame(4, 2, 0, 2, 4, "ab");
        check(re.push_chunk(120, dup.data(), dup.size()).error == mochi::ble::FrameError::OutOfOrderOrDuplicate, "Rejects duplicate chunk");

        re.push_chunk(200, c0.data(), c0.size());
        auto inter = mk_frame(5, 2, 0, 1, 2, "{}");
        check(re.push_chunk(210, inter.data(), inter.size()).error == mochi::ble::FrameError::InterleavedMessage, "Rejects interleaved msg_id");

        re.push_chunk(300, c0.data(), c0.size());
        auto late = mk_frame(4, 2, 1, 2, 4, "cd");
        check(re.push_chunk(2500, late.data(), late.size()).error == mochi::ble::FrameError::Timeout, "Rejects >2000ms timeout");

        auto lm = mk_frame(6, 2, 0, 1, 10, "ab");
        check(re.push_chunk(3000, lm.data(), lm.size()).error == mochi::ble::FrameError::LengthMismatch, "Rejects total length mismatch");
    }

    // 4. JSON security negative tests
    {
        auto neg = [&](const std::string& raw, const char* label) {
            auto r = mochi::ble::parse_strict_control_json(raw.c_str(), raw.size(), kBoot, kSess);
            check(!r.ok, label);
        };
        const std::string base = std::string("{\"protocol_version\":\"body-mgmt/0.2-draft\",\"boot_nonce\":\"") +
                                 kBoot + "\",\"session_nonce\":\"" + kSess +
                                 "\",\"session_epoch\":1,\"seq\":1,\"expires_at_device_ms\":2000,";
        neg(base + "\"seq\":2,\"op\":\"stop\",\"payload\":{}}", "Rejects duplicate top-level key");
        neg(base + "\"authenticated\":true,\"op\":\"stop\",\"payload\":{}}", "Rejects forged authenticated field");
        neg(base + "\"op\":\"clear_fault\",\"payload\":{}}", "Rejects unknown/forbidden op");
        neg(base + "\"op\":\"stop\",\"payload\":{\"extra\":1}}", "Rejects extra payload field on stop");
        neg(base + "\"op\":\"wag_tail\",\"payload\":{\"angle_deg\":10,\"duration_ms\":500,\"bypass\":true}}", "Rejects extra field on wag");
        neg(std::string("{\"protocol_version\":\"body-mgmt/0.2-draft\",\"boot_nonce\":\"wrong\",\"session_nonce\":\"") +
                kSess + "\",\"session_epoch\":1,\"seq\":1,\"expires_at_device_ms\":2000,\"op\":\"stop\",\"payload\":{}}",
            "Rejects wrong boot_nonce");
        neg("{\"a\":{\"b\":{\"c\":{\"d\":{\"e\":{\"f\":{\"g\":1}}}}}}}", "Rejects excessive JSON depth > 6");
        neg(base + "\"op\":\"wag_tail\",\"payload\":{\"angle_deg\":1e400,\"duration_ms\":500}}", "Rejects Inf number");
        std::string non_ascii = base + "\"op\":\"stop\",\"payload\":{}}";
        non_ascii[5] = static_cast<char>(0xFF);
        neg(non_ascii, "Rejects invalid non-ASCII byte");
        neg(std::string(600, ' '), "Rejects oversized >512B raw JSON");
    }

    std::cout << "{\"passed\":" << g_passed << ",\"failed\":" << g_failed << "}\n";
    return g_failed == 0 ? 0 : 1;
}
