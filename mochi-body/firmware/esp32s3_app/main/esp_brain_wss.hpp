#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <deque>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <utility>
#include <vector>

#include "cJSON.h"
#include "body_state_machine.hpp"

#ifdef ESP_PLATFORM
#include "esp_log.h"
#include "esp_random.h"
#include "esp_tls.h"
#include "mbedtls/base64.h"
#include "mbedtls/sha1.h"
#endif

namespace mochi::brain {

inline constexpr size_t kMaxJsonBytes = 16384;
inline constexpr int kMaxJsonDepth = 10;
inline constexpr size_t kMaxQueueItems = 32;
inline constexpr size_t kMaxTombstones = 64;
inline constexpr size_t kMaxSeenMessages = 128;
inline constexpr const char* kProtocolVersion = "0.1-draft";
inline constexpr const char* kTransportProfile = "mochi-body-v1-draft";
inline constexpr const char* kBodyStatusVersion = "body-mgmt/0.2-draft";
inline constexpr const char* kFirmwareVersion = "mochi-body-esp32s3/0.3-dev";

struct Endpoint {
    bool valid = false;
    std::string host;
    uint16_t port = 443;
    std::string path;
    const char* error = "OK";
};

inline Endpoint parse_wss_endpoint(const std::string& url) {
    constexpr const char* kPrefix = "wss://";
    if (url.rfind(kPrefix, 0) != 0) {
        return {false, "", 0, "", "endpoint_requires_verified_wss_body"};
    }
    const std::string rest = url.substr(std::strlen(kPrefix));
    if (rest.empty()) {
        return {false, "", 0, "", "endpoint_requires_verified_wss_body"};
    }
    if (rest.find('?') != std::string::npos ||
        rest.find('#') != std::string::npos ||
        rest.find('@') != std::string::npos) {
        return {false, "", 0, "", "endpoint_requires_verified_wss_body"};
    }
    const size_t slash = rest.find('/');
    if (slash == std::string::npos) {
        return {false, "", 0, "", "endpoint_requires_verified_wss_body"};
    }
    const std::string authority = rest.substr(0, slash);
    const std::string path = rest.substr(slash);
    if (path != "/ws/body" || authority.empty()) {
        return {false, "", 0, "", "endpoint_requires_verified_wss_body"};
    }

    std::string host = authority;
    uint16_t port = 443;
    const size_t colon = authority.rfind(':');
    if (colon != std::string::npos && authority.find(']') == std::string::npos) {
        host = authority.substr(0, colon);
        const std::string port_str = authority.substr(colon + 1);
        if (port_str.empty() || port_str.size() > 5) {
            return {false, "", 0, "", "endpoint_requires_verified_wss_body"};
        }
        uint32_t parsed_port = 0;
        for (char c : port_str) {
            if (c < '0' || c > '9') return {false, "", 0, "", "endpoint_requires_verified_wss_body"};
            parsed_port = parsed_port * 10U + static_cast<uint32_t>(c - '0');
        }
        if (parsed_port < 1 || parsed_port > 65535) {
            return {false, "", 0, "", "endpoint_requires_verified_wss_body"};
        }
        port = static_cast<uint16_t>(parsed_port);
    }
    if (host.empty() || host.size() > 253) {
        return {false, "", 0, "", "endpoint_requires_verified_wss_body"};
    }
    for (char c : host) {
        const unsigned char uc = static_cast<unsigned char>(c);
        if (uc <= 0x20 || uc >= 0x7F || c == '/' || c == '\\') {
            return {false, "", 0, "", "endpoint_requires_verified_wss_body"};
        }
    }
    return {true, host, port, path, "OK"};
}

inline bool validate_device_id(const std::string& id) {
    if (id.rfind("body:", 0) != 0 || id.size() <= 5 || id.size() > 64) return false;
    for (size_t i = 5; i < id.size(); ++i) {
        const char c = id[i];
        const bool ok = (c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') ||
                        (c >= '0' && c <= '9') || c == '_' || c == '.' || c == ':' || c == '-';
        if (!ok) return false;
    }
    return true;
}

inline bool validate_device_key(const std::string& key) {
    if (key.size() < 32 || key.size() > 128) return false;
    for (char c : key) {
        const unsigned char uc = static_cast<unsigned char>(c);
        if (uc < 33 || uc > 126) return false;
    }
    return true;
}

inline bool validate_uuid_format(const std::string& s) {
    if (s.size() != 36) return false;
    for (size_t i = 0; i < 36; ++i) {
        const char c = s[i];
        if (i == 8 || i == 13 || i == 18 || i == 23) {
            if (c != '-') return false;
        } else {
            const bool hex = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f') || (c >= 'A' && c <= 'F');
            if (!hex) return false;
        }
    }
    return true;
}

inline std::string format_uuid_v4(const std::array<uint8_t, 16>& raw) {
    std::array<uint8_t, 16> b = raw;
    b[6] = static_cast<uint8_t>((b[6] & 0x0FU) | 0x40U);  // version 4
    b[8] = static_cast<uint8_t>((b[8] & 0x3FU) | 0x80U);  // variant RFC 4122
    char buf[37]{};
    std::snprintf(
        buf, sizeof(buf),
        "%02x%02x%02x%02x-%02x%02x-%02x%02x-%02x%02x-%02x%02x%02x%02x%02x%02x",
        b[0], b[1], b[2], b[3], b[4], b[5], b[6], b[7],
        b[8], b[9], b[10], b[11], b[12], b[13], b[14], b[15]);
    return std::string(buf);
}

inline bool check_json_tree(const cJSON* node, int depth) {
    if (!node || depth > kMaxJsonDepth) return false;
    if (cJSON_IsObject(node)) {
        for (const cJSON* a = node->child; a != nullptr; a = a->next) {
            if (!a->string) return false;
            for (const cJSON* b = a->next; b != nullptr; b = b->next) {
                if (b->string && std::strcmp(a->string, b->string) == 0) {
                    return false;  // duplicate key rejected
                }
            }
            if (!check_json_tree(a, depth + 1)) return false;
        }
    } else if (cJSON_IsArray(node)) {
        for (const cJSON* a = node->child; a != nullptr; a = a->next) {
            if (!check_json_tree(a, depth + 1)) return false;
        }
    } else if (cJSON_IsNumber(node)) {
        if (!std::isfinite(node->valuedouble)) return false;
    }
    return true;
}

// RFC 6455 frame encoder (client -> server MUST set MASK=1) & decoder (server -> client MUST be unmasked)
struct WsFrame {
    bool valid = false;
    bool fin = true;
    uint8_t opcode = 0;
    std::string payload;
    const char* error = "OK";
};

inline std::vector<uint8_t> encode_ws_client_frame(uint8_t opcode,
                                                   const uint8_t* payload,
                                                   size_t len,
                                                   const std::array<uint8_t, 4>& mask_key) {
    std::vector<uint8_t> out;
    out.reserve(len + 14);
    out.push_back(static_cast<uint8_t>(0x80U | (opcode & 0x0FU)));  // FIN=1
    if (len < 126) {
        out.push_back(static_cast<uint8_t>(0x80U | len));
    } else if (len <= 65535) {
        out.push_back(static_cast<uint8_t>(0x80U | 126U));
        out.push_back(static_cast<uint8_t>((len >> 8) & 0xFFU));
        out.push_back(static_cast<uint8_t>(len & 0xFFU));
    } else {
        out.push_back(static_cast<uint8_t>(0x80U | 127U));
        for (int shift = 56; shift >= 0; shift -= 8) {
            out.push_back(static_cast<uint8_t>((static_cast<uint64_t>(len) >> shift) & 0xFFU));
        }
    }
    for (uint8_t m : mask_key) out.push_back(m);
    for (size_t i = 0; i < len; ++i) {
        out.push_back(static_cast<uint8_t>(payload[i] ^ mask_key[i & 3U]));
    }
    return out;
}

inline WsFrame decode_ws_server_frame(const uint8_t* data, size_t len, size_t& consumed) {
    consumed = 0;
    if (!data || len < 2) return {false, false, 0, {}, "incomplete_header"};
    const bool fin = (data[0] & 0x80U) != 0;
    const uint8_t rsv = static_cast<uint8_t>(data[0] & 0x70U);
    const uint8_t opcode = static_cast<uint8_t>(data[0] & 0x0FU);
    const bool masked = (data[1] & 0x80U) != 0;
    if (rsv != 0) return {false, false, 0, {}, "rsv_bits_forbidden"};
    if (masked) return {false, false, 0, {}, "server_frame_must_not_be_masked"};

    uint64_t payload_len = data[1] & 0x7FU;
    size_t offset = 2;
    if (payload_len == 126) {
        if (len < 4) return {false, false, 0, {}, "incomplete_len16"};
        payload_len = (static_cast<uint64_t>(data[2]) << 8) | data[3];
        offset = 4;
    } else if (payload_len == 127) {
        if (len < 10) return {false, false, 0, {}, "incomplete_len64"};
        payload_len = 0;
        for (int i = 0; i < 8; ++i) payload_len = (payload_len << 8) | data[2 + i];
        offset = 10;
    }
    if (payload_len > kMaxJsonBytes) {
        return {false, false, 0, {}, "frame_too_large"};
    }
    if (len < offset + payload_len) {
        return {false, false, 0, {}, "incomplete_payload"};
    }
    consumed = offset + static_cast<size_t>(payload_len);
    std::string body(reinterpret_cast<const char*>(data + offset), static_cast<size_t>(payload_len));
    return {true, fin, opcode, std::move(body), "OK"};
}

struct WorkItem {
    std::string kind;
    std::string turn_id;
    std::string command_id;
    std::string value;
    uint64_t epoch = 0;
};

struct HandleOutcome {
    bool ok = false;
    const char* code = "OK";
    std::vector<std::string> replies;
};

// Pure C++17 Brain session state machine bound to mochi-body-v1-draft + BodyStateMachine.
// Physical actuation remains disabled (actions=[]) and routed strictly through local ControlGate.
class BrainSession {
public:
    explicit BrainSession(std::string device_id,
                          std::string boot_nonce,
                          std::string initial_session_nonce)
        : device_id_(std::move(device_id)),
          boot_nonce_(std::move(boot_nonce)),
          session_nonce_(std::move(initial_session_nonce)) {}

    bool begin_session(const std::string& new_session_nonce, const std::string& new_client_uuid) {
        disconnect();
        if (!validate_device_id(device_id_) || new_session_nonce.size() < 16 || !validate_uuid_format(new_client_uuid)) {
            return false;
        }
        ++epoch_;
        session_nonce_ = new_session_nonce;
        client_id_ = new_client_uuid;
        return true;
    }

    // Disconnect ALWAYS revokes local work queue BEFORE network teardown; never replays old actions.
    void disconnect() {
        bound_ = false;
        session_id_.clear();
        provider_mode_.clear();
        server_time_anchor_.clear();
        mono_anchor_ms_ = 0;
        queue_.clear();
        closed_turns_.clear();
        closed_actions_.clear();
        seen_order_.clear();
        seen_payloads_.clear();
        cancel_cache_.clear();
        text_seq_.clear();
        ++local_stop_all_count_;
    }

    std::string build_hello_json() const {
        cJSON* root = cJSON_CreateObject();
        cJSON_AddStringToObject(root, "type", "hello");
        cJSON_AddStringToObject(root, "protocol_version", kProtocolVersion);
        cJSON_AddStringToObject(root, "transport_profile", kTransportProfile);
        cJSON_AddStringToObject(root, "device_id", device_id_.c_str());
        cJSON_AddStringToObject(root, "firmware_version", kFirmwareVersion);

        cJSON* ctx = cJSON_AddObjectToObject(root, "body_context");
        cJSON_AddStringToObject(ctx, "boot_nonce", boot_nonce_.c_str());
        cJSON_AddStringToObject(ctx, "session_nonce", session_nonce_.c_str());
        cJSON_AddNumberToObject(ctx, "session_epoch", static_cast<double>(epoch_));

        cJSON* caps = cJSON_AddObjectToObject(root, "capabilities");
        cJSON_AddArrayToObject(caps, "actions");  // actions=[] until local_limits reviewed & B7 pass
        cJSON* exprs = cJSON_AddArrayToObject(caps, "expressions");
        cJSON_AddItemToArray(exprs, cJSON_CreateString("neutral"));
        cJSON_AddBoolToObject(caps, "input_text", true);
        cJSON_AddArrayToObject(caps, "touch_areas");
        cJSON_AddNullToObject(caps, "audio_envelope");
        cJSON_AddBoolToObject(caps, "input_pcm", false);
        cJSON_AddArrayToObject(caps, "output_sample_rates");
        cJSON_AddNumberToObject(caps, "max_action_ms", 2000);
        cJSON_AddNumberToObject(caps, "max_intensity", 0);
        cJSON_AddNumberToObject(caps, "max_json_bytes", static_cast<double>(kMaxJsonBytes));
        cJSON_AddNumberToObject(caps, "max_pcm_bytes", 1920);
        cJSON_AddBoolToObject(caps, "cancel_ack", true);

        char* dumped = cJSON_PrintUnformatted(root);
        std::string out = dumped ? dumped : "";
        cJSON_free(dumped);
        cJSON_Delete(root);
        return out;
    }

    HandleOutcome handle_server_hello(const char* raw, size_t len, uint64_t now_ms) {
        if (!raw || len == 0 || len > kMaxJsonBytes) return {false, "json_size", {}};
        cJSON* root = cJSON_ParseWithLength(raw, len);
        if (!root || !cJSON_IsObject(root) || !check_json_tree(root, 0)) {
            cJSON_Delete(root);
            return {false, "invalid_json", {}};
        }
        if (cJSON_GetObjectItemCaseSensitive(root, "library_token") != nullptr) {
            cJSON_Delete(root);
            return {false, "hello_fields", {}};
        }
        const cJSON* type = cJSON_GetObjectItemCaseSensitive(root, "type");
        const cJSON* pv = cJSON_GetObjectItemCaseSensitive(root, "protocol_version");
        const cJSON* tp = cJSON_GetObjectItemCaseSensitive(root, "transport_profile");
        const cJSON* did = cJSON_GetObjectItemCaseSensitive(root, "device_id");
        const cJSON* sid = cJSON_GetObjectItemCaseSensitive(root, "session_id");
        const cJSON* ctx = cJSON_GetObjectItemCaseSensitive(root, "body_context");
        const cJSON* st = cJSON_GetObjectItemCaseSensitive(root, "server_time");
        const cJSON* sim = cJSON_GetObjectItemCaseSensitive(root, "simulated");
        const cJSON* hwv = cJSON_GetObjectItemCaseSensitive(root, "hardware_verified");
        const cJSON* pm = cJSON_GetObjectItemCaseSensitive(root, "provider_mode");
        const cJSON* hb = cJSON_GetObjectItemCaseSensitive(root, "heartbeat_s");
        const cJSON* ae = cJSON_GetObjectItemCaseSensitive(root, "audio_envelope");

        bool ok = cJSON_IsString(type) && std::strcmp(type->valuestring, "hello") == 0 &&
                  cJSON_IsString(pv) && std::strcmp(pv->valuestring, kProtocolVersion) == 0 &&
                  cJSON_IsString(tp) && std::strcmp(tp->valuestring, kTransportProfile) == 0 &&
                  cJSON_IsString(did) && device_id_ == did->valuestring &&
                  cJSON_IsString(sid) && validate_uuid_format(sid->valuestring) &&
                  cJSON_IsObject(ctx) &&
                  cJSON_IsString(st) && std::strlen(st->valuestring) >= 20 &&
                  cJSON_IsTrue(sim) &&
                  cJSON_IsFalse(hwv) &&
                  cJSON_IsString(pm) &&
                  (std::strcmp(pm->valuestring, "mock") == 0 ||
                   std::strcmp(pm->valuestring, "llm") == 0 ||
                   std::strcmp(pm->valuestring, "http") == 0) &&
                  cJSON_IsNumber(hb) && hb->valueint == 20 &&
                  cJSON_IsNull(ae);
        if (ok) {
            const cJSON* bn = cJSON_GetObjectItemCaseSensitive(ctx, "boot_nonce");
            const cJSON* sn = cJSON_GetObjectItemCaseSensitive(ctx, "session_nonce");
            const cJSON* ep = cJSON_GetObjectItemCaseSensitive(ctx, "session_epoch");
            ok = cJSON_IsString(bn) && boot_nonce_ == bn->valuestring &&
                 cJSON_IsString(sn) && session_nonce_ == sn->valuestring &&
                 cJSON_IsNumber(ep) && static_cast<uint64_t>(ep->valuedouble) == epoch_;
        }
        if (!ok) {
            cJSON_Delete(root);
            return {false, "hello_binding", {}};
        }
        session_id_ = sid->valuestring;
        provider_mode_ = pm->valuestring;
        server_time_anchor_ = st->valuestring;
        mono_anchor_ms_ = now_ms;
        bound_ = true;
        cJSON_Delete(root);
        return {true, "OK", {}};
    }

    // Build body_status envelope: unknown hardware readings remain JSON null, NEVER fabricated!
    std::string build_body_status_json(uint64_t uptime_ms,
                                       const mochi::Sensors& sensors,
                                       const mochi::BranchFaults& faults,
                                       bool wifi_connected,
                                       const std::string& msg_uuid,
                                       const std::string& iso_utc_ts) const {
        if (!bound_) return "";
        cJSON* payload = cJSON_CreateObject();
        cJSON_AddStringToObject(payload, "protocol_version", kBodyStatusVersion);
        cJSON_AddStringToObject(payload, "boot_nonce", boot_nonce_.c_str());
        cJSON_AddStringToObject(payload, "session_nonce", session_nonce_.c_str());
        cJSON_AddNumberToObject(payload, "session_epoch", static_cast<double>(epoch_));
        cJSON_AddNumberToObject(payload, "uptime_ms", static_cast<double>(uptime_ms));
        cJSON_AddStringToObject(payload, "firmware_version", kFirmwareVersion);
        cJSON_AddBoolToObject(payload, "simulated", true);
        cJSON_AddStringToObject(payload, "active_transport", wifi_connected ? "wifi" : "offline");

        cJSON* batt = cJSON_AddObjectToObject(payload, "battery");
        if (sensors.valid) {
            cJSON_AddNumberToObject(batt, "cell_v", sensors.cell_V);
            cJSON_AddNumberToObject(batt, "temp_c", sensors.battery_C);
            cJSON_AddBoolToObject(batt, "charging", sensors.charging);
        } else {
            cJSON_AddNullToObject(batt, "cell_v");
            cJSON_AddNullToObject(batt, "temp_c");
            cJSON_AddNullToObject(batt, "charging");
        }
        cJSON_AddNullToObject(batt, "percent");  // Real calibrated SOC pending B7 MAX17048 bench

        cJSON* therm = cJSON_AddObjectToObject(payload, "thermal");
        if (sensors.valid) {
            cJSON_AddNumberToObject(therm, "core_c", sensors.core_C);
            cJSON_AddNumberToObject(therm, "sample_age_ms",
                                    static_cast<double>(uptime_ms >= sensors.sampled_ms ? uptime_ms - sensors.sampled_ms : 0));
        } else {
            cJSON_AddNullToObject(therm, "core_c");
            cJSON_AddNullToObject(therm, "sample_age_ms");
        }

        cJSON* wifi = cJSON_AddObjectToObject(payload, "wifi");
        cJSON_AddStringToObject(wifi, "state", wifi_connected ? "connected" : "disabled");

        cJSON* safety = cJSON_AddObjectToObject(payload, "safety");
        const bool any_branch_fault = !(faults.mcu_ok && faults.audio_ok && faults.servo_ok);
        cJSON_AddBoolToObject(safety, "branch_fault", any_branch_fault);
        cJSON_AddBoolToObject(safety, "local_limits_reviewed", false);

        return wrap_uplink_envelope("body_status", payload, nullptr, msg_uuid, iso_utc_ts);
    }

    HandleOutcome handle_downlink(const char* raw,
                                  size_t len,
                                  uint64_t now_ms,
                                  mochi::BodyStateMachine* sm,
                                  const std::string& reply_msg_uuid,
                                  const std::string& iso_utc_ts) {
        if (!bound_) return {false, "not_connected", {}};
        if (!raw || len == 0 || len > kMaxJsonBytes) {
            disconnect();
            return {false, "json_size", {}};
        }
        cJSON* root = cJSON_ParseWithLength(raw, len);
        if (!root || !cJSON_IsObject(root) || !check_json_tree(root, 0)) {
            cJSON_Delete(root);
            disconnect();
            return {false, "invalid_json", {}};
        }

        const cJSON* pv = cJSON_GetObjectItemCaseSensitive(root, "protocol_version");
        const cJSON* did = cJSON_GetObjectItemCaseSensitive(root, "device_id");
        const cJSON* sid = cJSON_GetObjectItemCaseSensitive(root, "session_id");
        const cJSON* mid = cJSON_GetObjectItemCaseSensitive(root, "message_id");
        const cJSON* tid = cJSON_GetObjectItemCaseSensitive(root, "turn_id");
        const cJSON* sim = cJSON_GetObjectItemCaseSensitive(root, "simulated");
        const cJSON* type = cJSON_GetObjectItemCaseSensitive(root, "type");
        const cJSON* payload = cJSON_GetObjectItemCaseSensitive(root, "payload");

        if (!cJSON_IsString(pv) || std::strcmp(pv->valuestring, kProtocolVersion) != 0 ||
            !cJSON_IsString(did) || device_id_ != did->valuestring ||
            !cJSON_IsString(sid) || session_id_ != sid->valuestring ||
            !cJSON_IsString(mid) || !validate_uuid_format(mid->valuestring) ||
            !cJSON_IsTrue(sim) ||
            !cJSON_IsString(type) || !cJSON_IsObject(payload)) {
            cJSON_Delete(root);
            disconnect();
            return {false, "session_binding", {}};
        }

        const bool has_turn = cJSON_IsString(tid);
        if (tid != nullptr && !cJSON_IsNull(tid) && (!has_turn || !validate_uuid_format(tid->valuestring))) {
            cJSON_Delete(root);
            disconnect();
            return {false, "turn_uuid", {}};
        }
        const std::string message_id = mid->valuestring;
        const std::string turn_id = has_turn ? tid->valuestring : "";
        const std::string kind = type->valuestring;
        const std::string raw_copy(raw, len);

        // Message ID dedup & conflict detection
        auto seen_it = seen_payloads_.find(message_id);
        if (seen_it != seen_payloads_.end()) {
            const bool exact_dup = (seen_it->second == raw_copy);
            cJSON_Delete(root);
            if (!exact_dup) {
                disconnect();
                return {false, "message_id_conflict", {}};
            }
            auto ack_it = cancel_cache_.find(message_id);
            if (ack_it != cancel_cache_.end()) {
                return {true, "OK_DUP_ACK", {ack_it->second}};
            }
            return {true, "OK_DUP", {}};
        }
        seen_payloads_[message_id] = raw_copy;
        seen_order_.push_back(message_id);
        if (seen_order_.size() > kMaxSeenMessages) {
            seen_payloads_.erase(seen_order_.front());
            seen_order_.pop_front();
        }

        // 1. CANCEL barrier: stop local work first, tombstone turn/action, emit exact cancel_ack
        if (kind == "cancel") {
            if (!has_turn) {
                cJSON_Delete(root);
                disconnect();
                return {false, "cancel_turn", {}};
            }
            const cJSON* sc = cJSON_GetObjectItemCaseSensitive(payload, "scope");
            const cJSON* cid = cJSON_GetObjectItemCaseSensitive(payload, "command_id");
            const std::string scope = cJSON_IsString(sc) ? sc->valuestring : "turn";
            const bool has_cid = cJSON_IsString(cid);
            if ((scope != "turn" && scope != "action") ||
                (scope == "turn" && has_cid) ||
                (scope == "action" && (!has_cid || !validate_uuid_format(cid->valuestring)))) {
                cJSON_Delete(root);
                disconnect();
                return {false, "cancel_target", {}};
            }
            if (closed_turns_.size() + closed_actions_.size() >= kMaxTombstones ||
                cancel_cache_.size() >= kMaxTombstones) {
                cJSON_Delete(root);
                disconnect();
                return {false, "tombstone_capacity", {}};
            }

            if (scope == "turn") {
                closed_turns_.insert(turn_id);
                queue_.erase(std::remove_if(queue_.begin(), queue_.end(),
                                            [&](const WorkItem& w) { return w.turn_id == turn_id && w.epoch == epoch_; }),
                             queue_.end());
            } else {
                const std::string cmd_id = cid->valuestring;
                closed_actions_.insert(turn_id + "|" + cmd_id);
                queue_.erase(std::remove_if(queue_.begin(), queue_.end(),
                                            [&](const WorkItem& w) {
                                                return w.kind == "action" && w.turn_id == turn_id &&
                                                       w.command_id == cmd_id && w.epoch == epoch_;
                                            }),
                             queue_.end());
            }
            // Also issue a local Stop through BodyStateMachine if bound (safe, never bypasses FaultLatched)
            if (sm != nullptr) {
                ++local_seq_;
                mochi::AuthContext auth{true, true, epoch_, local_seq_ - 1};
                mochi::Command stop_cmd{mochi::Op::Stop, local_seq_, epoch_, now_ms + 500, 0, 0.0, 0};
                sm->handle_remote_command(now_ms, epoch_, auth, stop_cmd);
            }
            ++cancel_ack_count_;

            cJSON* ack_pl = cJSON_CreateObject();
            cJSON_AddStringToObject(ack_pl, "cancel_id", message_id.c_str());
            cJSON_AddStringToObject(ack_pl, "scope", scope.c_str());
            if (has_cid) {
                cJSON_AddStringToObject(ack_pl, "command_id", cid->valuestring);
            } else {
                cJSON_AddNullToObject(ack_pl, "command_id");
            }
            std::string ack_json = wrap_uplink_envelope("cancel_ack", ack_pl, turn_id.c_str(), reply_msg_uuid, iso_utc_ts);
            cancel_cache_[message_id] = ack_json;
            cJSON_Delete(root);
            return {true, "OK_CANCEL_ACK", {std::move(ack_json)}};
        }

        // Drop any late frame targeting an already cancelled turn
        if (has_turn && closed_turns_.count(turn_id) > 0) {
            ++late_cancelled_drops_;
            cJSON_Delete(root);
            return {true, "DROPPED_LATE_CANCELLED_TURN", {}};
        }

        // 2. ACTION: NEVER bypass ControlGate; unadvertised / unreviewed hardware ALWAYS returns rejected
        if (kind == "action") {
            if (has_turn && closed_actions_.count(turn_id + "|" + message_id) > 0) {
                ++late_cancelled_drops_;
                cJSON_Delete(root);
                return {true, "DROPPED_LATE_CANCELLED_ACTION", {}};
            }
            ++local_seq_;
            ++rejected_actions_count_;
            // Route through BodyStateMachine/ControlGate if attached (still fails closed when unreviewed!)
            if (sm != nullptr) {
                mochi::AuthContext auth{true, true, epoch_, local_seq_ - 1};
                mochi::Command wag{mochi::Op::WagTail, local_seq_, epoch_, now_ms + 500, 0, 10.0, 500};
                (void)sm->handle_remote_command(now_ms, epoch_, auth, wag);
            }
            cJSON* res_pl = cJSON_CreateObject();
            cJSON_AddStringToObject(res_pl, "command_id", message_id.c_str());
            cJSON_AddStringToObject(res_pl, "status", "rejected");
            std::string res_json = wrap_uplink_envelope("action_result", res_pl,
                                                        has_turn ? turn_id.c_str() : nullptr,
                                                        reply_msg_uuid, iso_utc_ts);
            cJSON_Delete(root);
            return {true, "ACTION_REJECTED", {std::move(res_json)}};
        }

        // 3. TEXT_DELTA / EXPRESSION bounded queue
        if (kind == "text_delta" || kind == "expression") {
            if (!has_turn) {
                cJSON_Delete(root);
                disconnect();
                return {false, "work_turn", {}};
            }
            if (kind == "text_delta") {
                const cJSON* seq = cJSON_GetObjectItemCaseSensitive(payload, "sequence");
                const cJSON* txt = cJSON_GetObjectItemCaseSensitive(payload, "text");
                if (!cJSON_IsNumber(seq) || !cJSON_IsString(txt)) {
                    cJSON_Delete(root);
                    disconnect();
                    return {false, "text_payload", {}};
                }
                const int expected = text_seq_.count(turn_id) ? text_seq_[turn_id] : 0;
                if (seq->valueint != expected) {
                    cJSON_Delete(root);
                    disconnect();
                    return {false, "text_sequence", {}};
                }
                text_seq_[turn_id] = expected + 1;
                if (queue_.size() >= kMaxQueueItems) {
                    cJSON_Delete(root);
                    disconnect();
                    return {false, "queue_full", {}};
                }
                queue_.push_back({kind, turn_id, "", txt->valuestring, epoch_});
            } else {
                const cJSON* name = cJSON_GetObjectItemCaseSensitive(payload, "name");
                if (cJSON_IsString(name) && std::strcmp(name->valuestring, "neutral") == 0) {
                    if (queue_.size() < kMaxQueueItems) {
                        queue_.push_back({kind, turn_id, "", name->valuestring, epoch_});
                    }
                }
            }
            cJSON_Delete(root);
            return {true, "OK", {}};
        }

        // 4. SPEECH_AUDIO strictly rejected while audio is not advertised
        if (kind == "speech_audio") {
            cJSON_Delete(root);
            disconnect();
            return {false, "audio_not_advertised", {}};
        }

        cJSON_Delete(root);
        return {true, "OK_IGNORED", {}};
    }

    bool bound() const { return bound_; }
    uint64_t epoch() const { return epoch_; }
    const std::string& session_id() const { return session_id_; }
    const std::string& client_id() const { return client_id_; }
    const std::string& provider_mode() const { return provider_mode_; }
    size_t queue_size() const { return queue_.size(); }
    uint32_t cancel_ack_count() const { return cancel_ack_count_; }
    uint32_t rejected_actions_count() const { return rejected_actions_count_; }
    uint32_t late_cancelled_drops() const { return late_cancelled_drops_; }
    uint32_t local_stop_all_count() const { return local_stop_all_count_; }

private:
    std::string wrap_uplink_envelope(const char* kind,
                                     cJSON* payload_owned,
                                     const char* turn_id_or_null,
                                     const std::string& msg_uuid,
                                     const std::string& iso_utc_ts) const {
        cJSON* env = cJSON_CreateObject();
        cJSON_AddStringToObject(env, "protocol_version", kProtocolVersion);
        cJSON_AddStringToObject(env, "device_id", device_id_.c_str());
        cJSON_AddStringToObject(env, "session_id", session_id_.c_str());
        if (turn_id_or_null != nullptr) {
            cJSON_AddStringToObject(env, "turn_id", turn_id_or_null);
        } else {
            cJSON_AddNullToObject(env, "turn_id");
        }
        cJSON_AddStringToObject(env, "message_id", msg_uuid.c_str());
        cJSON_AddStringToObject(env, "timestamp", iso_utc_ts.c_str());
        cJSON_AddStringToObject(env, "type", kind);
        cJSON_AddItemToObject(env, "payload", payload_owned);

        char* dumped = cJSON_PrintUnformatted(env);
        std::string out = dumped ? dumped : "";
        cJSON_free(dumped);
        cJSON_Delete(env);
        return out;
    }

    std::string device_id_;
    std::string boot_nonce_;
    std::string session_nonce_;
    std::string client_id_;
    std::string session_id_;
    std::string provider_mode_;
    std::string server_time_anchor_;
    uint64_t epoch_ = 0;
    uint64_t mono_anchor_ms_ = 0;
    uint32_t local_seq_ = 0;
    bool bound_ = false;
    std::vector<WorkItem> queue_;
    std::unordered_set<std::string> closed_turns_;
    std::unordered_set<std::string> closed_actions_;
    std::deque<std::string> seen_order_;
    std::unordered_map<std::string, std::string> seen_payloads_;
    std::unordered_map<std::string, std::string> cancel_cache_;
    std::unordered_map<std::string, int> text_seq_;
    uint32_t cancel_ack_count_ = 0;
    uint32_t rejected_actions_count_ = 0;
    uint32_t late_cancelled_drops_ = 0;
    uint32_t local_stop_all_count_ = 0;
};

#ifdef ESP_PLATFORM
// Real ESP-IDF TLS 1.2+ RFC 6455 WebSocket transport for /ws/body.
// Enforces explicit PEM CA verification (skip_common_name=false), Bearer + Device-Id + Client-Id
// headers, zero Origin/query, and CSPRNG client masking. Ready for LAN bench with real ESP32-S3.
class EspTlsBrainTransport {
public:
    EspTlsBrainTransport() = default;
    ~EspTlsBrainTransport() { close(); }

    EspTlsBrainTransport(const EspTlsBrainTransport&) = delete;
    EspTlsBrainTransport& operator=(const EspTlsBrainTransport&) = delete;

    esp_err_t connect_and_upgrade(const std::string& url,
                                  const std::string& device_id,
                                  const std::string& device_key,
                                  const std::string& client_uuid,
                                  const unsigned char* ca_pem,
                                  size_t ca_pem_len) {
        close();
        const Endpoint ep = parse_wss_endpoint(url);
        if (!ep.valid || !validate_device_id(device_id) ||
            !validate_device_key(device_key) || !validate_uuid_format(client_uuid) ||
            !ca_pem || ca_pem_len == 0) {
            return ESP_ERR_INVALID_ARG;
        }

        esp_tls_cfg_t cfg{};
        cfg.cacert_buf = ca_pem;
        cfg.cacert_bytes = ca_pem_len;
        cfg.timeout_ms = 5000;
        cfg.skip_common_name = false;  // Strictly enforce SAN/CN hostname/IP verification!

        tls_ = esp_tls_init();
        if (!tls_) return ESP_ERR_NO_MEM;

        const int rc = esp_tls_conn_new_sync(ep.host.c_str(), static_cast<int>(ep.host.size()),
                                             static_cast<int>(ep.port), &cfg, tls_);
        if (rc != 1) {
            close();
            return ESP_FAIL;
        }

        // Generate RFC 6455 Sec-WebSocket-Key (16 CSPRNG bytes -> Base64)
        uint8_t nonce[16]{};
        esp_fill_random(nonce, sizeof(nonce));
        unsigned char ws_key[32]{};
        size_t ws_key_len = 0;
        if (mbedtls_base64_encode(ws_key, sizeof(ws_key), &ws_key_len, nonce, sizeof(nonce)) != 0) {
            close();
            return ESP_FAIL;
        }

        // Build HTTP/1.1 Upgrade request (strictly no Origin header, no query string)
        std::string req;
        req.reserve(512);
        req += "GET /ws/body HTTP/1.1\r\n";
        req += "Host: " + ep.host + ":" + std::to_string(ep.port) + "\r\n";
        req += "Upgrade: websocket\r\n";
        req += "Connection: Upgrade\r\n";
        req += "Sec-WebSocket-Version: 13\r\n";
        req += "Sec-WebSocket-Key: " + std::string(reinterpret_cast<char*>(ws_key), ws_key_len) + "\r\n";
        req += "Authorization: Bearer " + device_key + "\r\n";
        req += "Device-Id: " + device_id + "\r\n";
        req += "Client-Id: " + client_uuid + "\r\n\r\n";

        if (!write_all(reinterpret_cast<const uint8_t*>(req.data()), req.size())) {
            close();
            return ESP_FAIL;
        }

        // Read HTTP 101 response headers & verify Sec-WebSocket-Accept SHA-1 digest
        std::string resp;
        char ch = 0;
        while (resp.size() < 2048) {
            const ssize_t n = esp_tls_conn_read(tls_, &ch, 1);
            if (n <= 0) {
                close();
                return ESP_FAIL;
            }
            resp.push_back(ch);
            if (resp.size() >= 4 && resp.compare(resp.size() - 4, 4, "\r\n\r\n") == 0) break;
        }
        if (resp.rfind("HTTP/1.1 101", 0) != 0) {
            close();
            return ESP_ERR_INVALID_RESPONSE;
        }

        const std::string accept_src = std::string(reinterpret_cast<char*>(ws_key), ws_key_len) +
                                       "258EAFA5-E914-47DA-95CA-C5AB0DC85B11";
        unsigned char sha1_out[20]{};
        if (mbedtls_sha1(reinterpret_cast<const unsigned char*>(accept_src.data()), accept_src.size(), sha1_out) != 0) {
            close();
            return ESP_FAIL;
        }
        unsigned char expected_b64[40]{};
        size_t expected_len = 0;
        if (mbedtls_base64_encode(expected_b64, sizeof(expected_b64), &expected_len, sha1_out, sizeof(sha1_out)) != 0) {
            close();
            return ESP_FAIL;
        }
        const std::string expected_accept(reinterpret_cast<char*>(expected_b64), expected_len);
        if (resp.find(expected_accept) == std::string::npos) {
            close();
            return ESP_ERR_INVALID_RESPONSE;
        }
        connected_ = true;
        return ESP_OK;
    }

    bool send_text(const std::string& json_text) {
        if (!connected_ || !tls_ || json_text.size() > kMaxJsonBytes) return false;
        std::array<uint8_t, 4> mask{};
        esp_fill_random(mask.data(), mask.size());
        auto frame = encode_ws_client_frame(0x1, reinterpret_cast<const uint8_t*>(json_text.data()),
                                            json_text.size(), mask);
        return write_all(frame.data(), frame.size());
    }

    void close() {
        connected_ = false;
        if (tls_) {
            esp_tls_conn_destroy(tls_);
            tls_ = nullptr;
        }
    }

    bool connected() const { return connected_; }

private:
    bool write_all(const uint8_t* data, size_t len) {
        size_t sent = 0;
        while (sent < len) {
            const ssize_t n = esp_tls_conn_write(tls_, data + sent, len - sent);
            if (n <= 0) return false;
            sent += static_cast<size_t>(n);
        }
        return true;
    }

    esp_tls_t* tls_ = nullptr;
    bool connected_ = false;
};
#endif

}  // namespace mochi::brain
