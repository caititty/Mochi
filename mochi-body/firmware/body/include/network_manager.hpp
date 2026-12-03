#pragma once
#include <algorithm>
#include <cstdint>
#include <optional>

namespace mochi {
enum class Transport { Offline, Wifi, Lte };
struct NetworkInputs {
    bool wifi_ip=false, wifi_service=false, lte_ip=false, lte_service=false;
    bool cellular_power_permitted=false, local_shutdown=false, off_charge=false;
};
struct NetworkDecision {
    Transport transport=Transport::Offline;
    bool modem_power_request=false, retry_wifi=false, invalidate_session=false;
    uint64_t epoch=0;
};

// Portable policy core. Actual ESP-IDF drivers must supply IP and authenticated
// service-health events, apply routing, and create fresh TLS/WS sessions.
class NetworkManager {
public:
    explicit NetworkManager(bool lte_populated=false, bool branch_reviewed=false)
        : lte_populated_(lte_populated), branch_reviewed_(branch_reviewed) {}
    NetworkDecision tick(uint64_t now, const NetworkInputs& in) {
        NetworkDecision d;
        const bool wifi=in.wifi_ip && in.wifi_service;
        if (wifi) { if (!wifi_good_since_) wifi_good_since_=now; wifi_bad_since_.reset(); failures_=0; }
        else { if (!wifi_bad_since_) wifi_bad_since_=now; wifi_good_since_.reset(); }
        const bool disabled=in.local_shutdown || in.off_charge;
        const bool fallback_due=wifi_bad_since_ && now>=*wifi_bad_since_ && now-*wifi_bad_since_>=15000;
        const bool cell_allowed=lte_populated_ && branch_reviewed_ && in.cellular_power_permitted && !disabled;
        d.modem_power_request=cell_allowed && (fallback_due || active_==Transport::Lte);
        Transport next=Transport::Offline;
        if (!disabled) {
            const bool return_ready=wifi_good_since_ && now-*wifi_good_since_>=30000 && now-last_switch_>=60000;
            if (wifi && (active_!=Transport::Lte || return_ready || !cell_allowed || !in.lte_ip || !in.lte_service))
                next=Transport::Wifi;
            else if (d.modem_power_request && in.lte_ip && in.lte_service)
                next=Transport::Lte;
            d.retry_wifi=!in.wifi_ip && now>=next_retry_;
        }
        if (next!=active_) { active_=next; ++epoch_; last_switch_=now; d.invalidate_session=true; }
        if (active_==Transport::Wifi) d.modem_power_request=false;
        d.transport=active_; d.epoch=epoch_;
        return d;
    }
    // One call per failed connect attempt, not per polling tick. Adapter supplies
    // jitter from hardware RNG; no credential or password is handled here.
    uint64_t wifi_failed(uint64_t now, uint32_t rng) {
        const uint64_t base=std::min<uint64_t>(60000,500ULL<<std::min<unsigned>(failures_,7));
        ++failures_;
        const uint64_t delay=std::min<uint64_t>(60000,base+(base*(rng%101))/500);
        next_retry_=now+delay;return delay;
    }
    // A dead WebSocket invalidates commands even if the transport has not changed.
    uint64_t websocket_lost() { return ++epoch_; }
    uint64_t epoch() const { return epoch_; }
private:
    const bool lte_populated_, branch_reviewed_;
    Transport active_=Transport::Offline;
    std::optional<uint64_t> wifi_good_since_,wifi_bad_since_;
    uint64_t last_switch_=0,next_retry_=0,epoch_=0;
    unsigned failures_=0;
};
}
