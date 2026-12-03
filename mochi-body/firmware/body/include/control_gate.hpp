#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>

namespace mochi {
enum class Op { Sleep, Stop, SetVolume, SetBrightness, WagTail, Unsupported };
enum class Reject { None, Unauthenticated, WrongSession, Replay, Expired, UnknownOperation, Range, Safety, Busy };
struct LocalLimits {
    bool reviewed=false; // Production/default refuses actuation until local limits are reviewed.
    double min_battery_C=0,max_battery_C=0,min_core_C=0,max_core_C=0,min_cell_V=0,max_cell_V=0,max_angle_deg=0;
    uint32_t max_motion_ms=0,max_sensor_age_ms=0;
    int max_volume=0,max_brightness=0;
};
struct Sensors {
    // valid covers every mandatory local input, including charge/fault status.
    bool valid=false,hardware_trip=false,charging=false,jammed=false;
    double battery_C=0,core_C=0,cell_V=0;
    uint64_t sampled_ms=0;
};
struct AuthContext {
    bool encrypted_authenticated=false,owner_bound=false;
    uint64_t session_epoch=0;
    unsigned source=0; // Trusted adapter: 0=BLE management, 1=authenticated WSS.
    // Driver also verifies the unpredictable boot/session nonce. This struct is
    // trusted adapter output, NEVER a client-supplied JSON boolean.
};
struct Command {
    Op op=Op::Unsupported;
    uint32_t seq=0;
    uint64_t session_epoch=0,expires_at_device_ms=0;
    int value=0;
    double angle_deg=0;
    uint32_t duration_ms=0;
};
struct Result { Reject rejection=Reject::None; int applied_value=0; bool accepted() const {return rejection==Reject::None;} };

class ControlGate {
public:
    explicit ControlGate(LocalLimits local): limits_(local) {}
    bool motion_allowed(uint64_t now,const Sensors& s) const {
        return limits_.reviewed && s.valid && !s.hardware_trip && !s.charging && !s.jammed &&
            now>=s.sampled_ms && now-s.sampled_ms<=limits_.max_sensor_age_ms &&
            std::isfinite(s.battery_C) && std::isfinite(s.core_C) && std::isfinite(s.cell_V) &&
            s.battery_C>=limits_.min_battery_C && s.battery_C<limits_.max_battery_C &&
            s.core_C>=limits_.min_core_C && s.core_C<limits_.max_core_C &&
            s.cell_V>=limits_.min_cell_V && s.cell_V<=limits_.max_cell_V;
    }
    Result request(uint64_t now,uint64_t local_epoch,const AuthContext& auth,const Command& c,const Sensors& s) {
        if (!auth.encrypted_authenticated || !auth.owner_bound) return {Reject::Unauthenticated};
        if (auth.source>=last_seq_.size() || auth.session_epoch!=local_epoch || c.session_epoch!=local_epoch) return {Reject::WrongSession};
        if (epoch_!=local_epoch) {epoch_=local_epoch;last_seq_.fill(0);}
        if (!c.seq || c.seq<=last_seq_[auth.source]) return {Reject::Replay};
        last_seq_[auth.source]=c.seq; // Rejections consume sequence, no later motion replay.
        if (c.expires_at_device_ms<=now || c.expires_at_device_ms-now>2000) return {Reject::Expired};
        switch(c.op) {
        case Op::Sleep: case Op::Stop: active_=false;return {}; // Cannot clear hardware trips.
        case Op::SetVolume: case Op::SetBrightness:
            if (c.value<0 || c.value>100) return {Reject::Range};
            if (!motion_allowed(now,s)) return {Reject::Safety};
            return {Reject::None,std::min(c.value,c.op==Op::SetVolume?limits_.max_volume:limits_.max_brightness)};
        case Op::WagTail:
            if (!std::isfinite(c.angle_deg) || std::abs(c.angle_deg)>limits_.max_angle_deg ||
                c.duration_ms==0 || c.duration_ms>limits_.max_motion_ms) return {Reject::Range};
            if (!motion_allowed(now,s)) return {Reject::Safety};
            if (active_) return {Reject::Busy};
            active_=true;ends_=now+c.duration_ms;action_epoch_=local_epoch;return {};
        default:return {Reject::UnknownOperation};
        }
    }
    // Called by local scheduler continuously. Loss of permission/session stops an
    // already accepted action. No network handler writes PWM or clears a trip.
    bool tick(uint64_t now,uint64_t epoch,const Sensors& s) {
        if (active_ && (now>=ends_ || epoch!=action_epoch_ || !motion_allowed(now,s))) active_=false;
        return active_;
    }
    void local_stop() {active_=false;}
    bool active() const {return active_;}
private:
    const LocalLimits limits_; // No remotely callable setter.
    uint64_t epoch_=0,ends_=0,action_epoch_=0;
    std::array<uint32_t,2> last_seq_{{0,0}};
    bool active_=false;
};
}
