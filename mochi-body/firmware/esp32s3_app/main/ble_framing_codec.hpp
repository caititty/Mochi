#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <string>
#include <vector>

#include "cJSON.h"
#include "control_gate.hpp"

namespace mochi::ble {

// Matches protocol/body/gatt.json framing contract (<HHBBH, 8-byte header)
inline constexpr size_t kHeaderBytes = 8;
inline constexpr size_t kMaxMessageBytes = 2048;
inline constexpr size_t kMaxControlJsonBytes = 512;
inline constexpr uint64_t kAssemblyTimeoutMs = 2000;
inline constexpr int kMaxJsonDepth = 6;

enum class StreamId : uint16_t {
    Status = 1,
    ControlRequest = 2,
    CommandResult = 3,
    SafetyEvents = 4,
    OtherReads = 5
};

enum class FrameError {
    None,
    TooShort,
    WrongStream,
    InvalidCounts,
    Oversized,
    InterleavedMessage,
    OutOfOrderOrDuplicate,
    Timeout,
    LengthMismatch
};

struct FrameResult {
    FrameError error = FrameError::None;
    bool complete = false;
};

class StreamReassembler {
public:
    explicit StreamReassembler(StreamId expected_stream, size_t max_bytes = kMaxMessageBytes)
        : expected_stream_(static_cast<uint16_t>(expected_stream)),
          max_bytes_(std::min(max_bytes, kMaxMessageBytes)) {}

    void reset() {
        active_ = false;
        msg_id_ = 0;
        expected_index_ = 0;
        chunk_count_ = 0;
        total_bytes_ = 0;
        started_ms_ = 0;
        buf_.clear();
    }

    FrameResult push_chunk(uint64_t now_ms, const uint8_t* data, size_t len) {
        if (!data || len < kHeaderBytes) return {FrameError::TooShort, false};

        const uint16_t msg_id = static_cast<uint16_t>(data[0] | (static_cast<uint16_t>(data[1]) << 8));
        const uint16_t stream = static_cast<uint16_t>(data[2] | (static_cast<uint16_t>(data[3]) << 8));
        const uint8_t idx = data[4];
        const uint8_t count = data[5];
        const uint16_t total = static_cast<uint16_t>(data[6] | (static_cast<uint16_t>(data[7]) << 8));
        const size_t payload_len = len - kHeaderBytes;

        if (stream != expected_stream_) return {FrameError::WrongStream, false};
        if (count == 0 || idx >= count || total == 0) return {FrameError::InvalidCounts, false};
        if (total > max_bytes_) return {FrameError::Oversized, false};

        if (active_) {
            if (now_ms >= started_ms_ && (now_ms - started_ms_) > kAssemblyTimeoutMs) {
                reset();
                return {FrameError::Timeout, false};
            }
            if (msg_id != msg_id_) {
                reset();
                return {FrameError::InterleavedMessage, false};
            }
            if (idx != expected_index_ || count != chunk_count_ || total != total_bytes_) {
                reset();
                return {FrameError::OutOfOrderOrDuplicate, false};
            }
        } else {
            if (idx != 0) return {FrameError::OutOfOrderOrDuplicate, false};
            active_ = true;
            msg_id_ = msg_id;
            expected_index_ = 0;
            chunk_count_ = count;
            total_bytes_ = total;
            started_ms_ = now_ms;
            buf_.clear();
            buf_.reserve(total);
        }

        if (buf_.size() + payload_len > total_bytes_) {
            reset();
            return {FrameError::LengthMismatch, false};
        }
        buf_.insert(buf_.end(), data + kHeaderBytes, data + len);
        expected_index_++;

        if (expected_index_ == chunk_count_) {
            if (buf_.size() != total_bytes_) {
                reset();
                return {FrameError::LengthMismatch, false};
            }
            active_ = false;
            return {FrameError::None, true};
        }
        return {FrameError::None, false};
    }

    const std::vector<uint8_t>& message() const { return buf_; }

private:
    uint16_t expected_stream_;
    size_t max_bytes_;
    bool active_ = false;
    uint16_t msg_id_ = 0;
    uint8_t expected_index_ = 0;
    uint8_t chunk_count_ = 0;
    uint16_t total_bytes_ = 0;
    uint64_t started_ms_ = 0;
    std::vector<uint8_t> buf_;
};

// Rejects duplicate JSON keys, excess nesting depth, and non-ASCII/invalid control bytes
// before handing to cJSON and ControlGate.
struct ParseResult {
    bool ok = false;
    const char* reason = "OK";
    Command cmd{};
};

inline bool check_json_depth_and_dup_keys(const cJSON* node, int depth) {
    if (!node || depth > kMaxJsonDepth) return false;
    if (cJSON_IsObject(node)) {
        for (const cJSON* a = node->child; a != nullptr; a = a->next) {
            if (!a->string) return false;
            for (const cJSON* b = a->next; b != nullptr; b = b->next) {
                if (b->string && std::strcmp(a->string, b->string) == 0) {
                    return false;  // Duplicate key strictly rejected
                }
            }
            if (!check_json_depth_and_dup_keys(a, depth + 1)) return false;
        }
    } else if (cJSON_IsArray(node)) {
        for (const cJSON* a = node->child; a != nullptr; a = a->next) {
            if (!check_json_depth_and_dup_keys(a, depth + 1)) return false;
        }
    } else if (cJSON_IsNumber(node)) {
        if (!std::isfinite(node->valuedouble)) return false;
    }
    return true;
}

inline ParseResult parse_strict_control_json(const char* raw, size_t len,
                                             const char* expected_boot_nonce,
                                             const char* expected_session_nonce) {
    if (!raw || len == 0 || len > kMaxControlJsonBytes) {
        return {false, "SIZE_OUT_OF_RANGE", {}};
    }
    for (size_t i = 0; i < len; ++i) {
        const unsigned char ch = static_cast<unsigned char>(raw[i]);
        if (ch == 0 || ch >= 0x80) return {false, "INVALID_ENCODING", {}};
    }
    std::string copy(raw, len);
    cJSON* root = cJSON_ParseWithLength(copy.c_str(), copy.size());
    if (!root || !cJSON_IsObject(root)) {
        cJSON_Delete(root);
        return {false, "MALFORMED_JSON", {}};
    }
    if (!check_json_depth_and_dup_keys(root, 0)) {
        cJSON_Delete(root);
        return {false, "DUPLICATE_KEY_OR_DEPTH_EXCEEDED", {}};
    }

    // Strict top-level key allowlist (rejects unknown fields or client-forged auth booleans!)
    static constexpr const char* kAllowedTop[] = {
        "protocol_version", "boot_nonce", "session_nonce",
        "session_epoch", "seq", "expires_at_device_ms", "op", "payload"
    };
    for (const cJSON* f = root->child; f != nullptr; f = f->next) {
        bool allowed = false;
        for (const char* k : kAllowedTop) {
            if (f->string && std::strcmp(f->string, k) == 0) {
                allowed = true;
                break;
            }
        }
        if (!allowed) {
            cJSON_Delete(root);
            return {false, "UNKNOWN_TOP_LEVEL_FIELD", {}};
        }
    }

    const cJSON* pv = cJSON_GetObjectItemCaseSensitive(root, "protocol_version");
    const cJSON* bn = cJSON_GetObjectItemCaseSensitive(root, "boot_nonce");
    const cJSON* sn = cJSON_GetObjectItemCaseSensitive(root, "session_nonce");
    const cJSON* ep = cJSON_GetObjectItemCaseSensitive(root, "session_epoch");
    const cJSON* sq = cJSON_GetObjectItemCaseSensitive(root, "seq");
    const cJSON* ex = cJSON_GetObjectItemCaseSensitive(root, "expires_at_device_ms");
    const cJSON* op = cJSON_GetObjectItemCaseSensitive(root, "op");
    const cJSON* pl = cJSON_GetObjectItemCaseSensitive(root, "payload");

    if (!cJSON_IsString(pv) || std::strcmp(pv->valuestring, "body-mgmt/0.2-draft") != 0 ||
        !cJSON_IsString(bn) || !cJSON_IsString(sn) ||
        !cJSON_IsNumber(ep) || !cJSON_IsNumber(sq) || !cJSON_IsNumber(ex) ||
        !cJSON_IsString(op) || !cJSON_IsObject(pl)) {
        cJSON_Delete(root);
        return {false, "MISSING_OR_INVALID_REQUIRED_FIELD", {}};
    }
    if (std::strcmp(bn->valuestring, expected_boot_nonce) != 0 ||
        std::strcmp(sn->valuestring, expected_session_nonce) != 0) {
        cJSON_Delete(root);
        return {false, "NONCE_MISMATCH", {}};
    }
    if (ep->valuedouble < 0 || sq->valuedouble <= 0 || ex->valuedouble <= 0) {
        cJSON_Delete(root);
        return {false, "NEGATIVE_NUMERIC_FIELD", {}};
    }

    Command cmd{};
    cmd.session_epoch = static_cast<uint64_t>(ep->valuedouble);
    cmd.seq = static_cast<uint32_t>(sq->valuedouble);
    cmd.expires_at_device_ms = static_cast<uint64_t>(ex->valuedouble);

    if (std::strcmp(op->valuestring, "stop") == 0) {
        if (pl->child != nullptr) { cJSON_Delete(root); return {false, "UNEXPECTED_PAYLOAD", {}}; }
        cmd.op = Op::Stop;
    } else if (std::strcmp(op->valuestring, "sleep") == 0) {
        if (pl->child != nullptr) { cJSON_Delete(root); return {false, "UNEXPECTED_PAYLOAD", {}}; }
        cmd.op = Op::Sleep;
    } else if (std::strcmp(op->valuestring, "set_volume") == 0 ||
               std::strcmp(op->valuestring, "set_brightness") == 0) {
        const cJSON* pct = cJSON_GetObjectItemCaseSensitive(pl, "percent");
        if (!cJSON_IsNumber(pct) || pl->child != pct || pct->next != nullptr) {
            cJSON_Delete(root);
            return {false, "INVALID_PERCENT_PAYLOAD", {}};
        }
        cmd.op = (std::strcmp(op->valuestring, "set_volume") == 0) ? Op::SetVolume : Op::SetBrightness;
        cmd.value = pct->valueint;
    } else if (std::strcmp(op->valuestring, "wag_tail") == 0) {
        const cJSON* ang = cJSON_GetObjectItemCaseSensitive(pl, "angle_deg");
        const cJSON* dur = cJSON_GetObjectItemCaseSensitive(pl, "duration_ms");
        int count = 0;
        for (const cJSON* f = pl->child; f != nullptr; f = f->next) ++count;
        if (count != 2 || !cJSON_IsNumber(ang) || !cJSON_IsNumber(dur) || dur->valuedouble < 0) {
            cJSON_Delete(root);
            return {false, "INVALID_WAG_PAYLOAD", {}};
        }
        cmd.op = Op::WagTail;
        cmd.angle_deg = ang->valuedouble;
        cmd.duration_ms = static_cast<uint32_t>(dur->valuedouble);
    } else {
        cJSON_Delete(root);
        return {false, "UNKNOWN_OPERATION", {}};
    }

    cJSON_Delete(root);
    return {true, "OK", cmd};
}

}  // namespace mochi::ble
