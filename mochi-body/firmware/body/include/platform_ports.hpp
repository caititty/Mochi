#pragma once
#include <cstddef>
#include <cstdint>
#include "network_manager.hpp"
#include "control_gate.hpp"

namespace mochi {
// Interfaces only. There is no stub that returns successful Wi-Fi/BLE/PPP I/O.
struct WifiPort {
    virtual ~WifiPort()=default;
    virtual bool connect_saved_profile(std::size_t profile_index)=0;
    virtual void disconnect()=0;
};
struct CellularPort {
    virtual ~CellularPort()=default;
    virtual bool request_power(bool enabled)=0; // hardware AND gate has final authority
    virtual bool start_ppp_with_flow_control()=0;
    virtual void orderly_shutdown()=0;
};
struct SecureWebSocketPort {
    virtual ~SecureWebSocketPort()=default;
    virtual bool connect_verified_wss(Transport transport)=0;
    virtual void close_and_drop_audio_and_commands()=0;
};
struct SafetyPort {
    virtual ~SafetyPort()=default;
    virtual Sensors read_local_sensors()=0;
    virtual void disable_actuator_hardware()=0;
};
}
