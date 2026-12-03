#pragma once
#include <cmath>
#include <cstdint>

#include "driver/i2c_master.h"
#include "esp_err.h"
#include "esp_log.h"

namespace mochi::hw {

struct ImuSample {
    bool valid = false;
    float ax_g = 0.0f;
    float ay_g = 0.0f;
    float az_g = 1.0f;
    float mag_g = 1.0f;
    bool shaken = false;
    bool upside_down = false;
    bool moved = false;
};

// Lightweight GY-521 MPU6050 6-axis IMU reader sharing the existing ESP-IDF I2C0 master bus.
// Gracefully stays disabled if no MPU6050 is wired yet (safe for step-by-step breadboard bring-up).
class EspMpu6050Driver {
public:
    static constexpr uint8_t kAddrLow  = 0x68;
    static constexpr uint8_t kAddrHigh = 0x69;
    static constexpr uint8_t kRegPwrMgmt1   = 0x6B;
    static constexpr uint8_t kRegAccelCfg   = 0x1C;
    static constexpr uint8_t kRegAccelXoutH = 0x3B;
    static constexpr uint8_t kRegWhoAmI     = 0x75;

    esp_err_t init(i2c_master_bus_handle_t bus) {
        if (!bus) return ESP_ERR_INVALID_ARG;
        bus_ = bus;

        uint8_t found_addr = 0;
        if (i2c_master_probe(bus_, kAddrLow, 25) == ESP_OK) {
            found_addr = kAddrLow;
        } else if (i2c_master_probe(bus_, kAddrHigh, 25) == ESP_OK) {
            found_addr = kAddrHigh;
        } else {
            present_ = false;
            return ESP_ERR_NOT_FOUND;
        }

        i2c_device_config_t dcfg{};
        dcfg.dev_addr_length = I2C_ADDR_BIT_LEN_7;
        dcfg.device_address = found_addr;
        dcfg.scl_speed_hz = 100000;
        esp_err_t err = i2c_master_bus_add_device(bus_, &dcfg, &dev_);
        if (err != ESP_OK) {
            present_ = false;
            return err;
        }

        // Verify WHO_AM_I (MPU6050 = 0x68, MPU6500/clone variants may return 0x68/0x70/0x71/0x98)
        uint8_t who = 0;
        if (read_regs(kRegWhoAmI, &who, 1) != ESP_OK) {
            present_ = false;
            return ESP_FAIL;
        }
        who_am_i_ = who;

        // Wake device from sleep (PWR_MGMT_1 = 0x00) and set accel +/-2g (ACCEL_CONFIG = 0x00)
        if (write_reg(kRegPwrMgmt1, 0x00) != ESP_OK) {
            present_ = false;
            return ESP_FAIL;
        }
        (void)write_reg(kRegAccelCfg, 0x00);

        addr_ = found_addr;
        present_ = true;
        return ESP_OK;
    }

    bool present() const { return present_; }
    uint8_t address() const { return addr_; }
    uint8_t who_am_i() const { return who_am_i_; }

    ImuSample read(uint64_t now_ms) {
        ImuSample out{};
        if (!present_ || !dev_) return out;

        uint8_t raw[6] = {};
        if (read_regs(kRegAccelXoutH, raw, sizeof(raw)) != ESP_OK) {
            return out;
        }
        const int16_t rx = static_cast<int16_t>((static_cast<uint16_t>(raw[0]) << 8) | raw[1]);
        const int16_t ry = static_cast<int16_t>((static_cast<uint16_t>(raw[2]) << 8) | raw[3]);
        const int16_t rz = static_cast<int16_t>((static_cast<uint16_t>(raw[4]) << 8) | raw[5]);

        out.ax_g = static_cast<float>(rx) / 16384.0f;
        out.ay_g = static_cast<float>(ry) / 16384.0f;
        out.az_g = static_cast<float>(rz) / 16384.0f;
        out.mag_g = std::sqrt(out.ax_g * out.ax_g + out.ay_g * out.ay_g + out.az_g * out.az_g);
        out.valid = true;

        const float delta_g = std::fabs(out.mag_g - 1.0f);
        const float tilt_diff = std::fabs(out.ax_g - prev_ax_) +
                                std::fabs(out.ay_g - prev_ay_) +
                                std::fabs(out.az_g - prev_az_);
        prev_ax_ = out.ax_g;
        prev_ay_ = out.ay_g;
        prev_az_ = out.az_g;

        out.moved = (delta_g > 0.22f) || (tilt_diff > 0.28f);
        out.upside_down = (out.az_g < -0.65f);

        // Two vigorous acceleration spikes within 500ms trigger Shake/Dizzy
        if (delta_g > 0.85f) {
            if (last_spike_ms_ != 0 && (now_ms - last_spike_ms_) <= 500ULL) {
                ++shake_hits_;
            } else {
                shake_hits_ = 1;
            }
            last_spike_ms_ = now_ms;
            if (shake_hits_ >= 2) {
                out.shaken = true;
                shake_hits_ = 0;
            }
        } else if (last_spike_ms_ != 0 && (now_ms - last_spike_ms_) > 600ULL) {
            shake_hits_ = 0;
        }
        return out;
    }

private:
    esp_err_t write_reg(uint8_t reg, uint8_t val) {
        const uint8_t buf[2] = {reg, val};
        return i2c_master_transmit(dev_, buf, sizeof(buf), 25);
    }

    esp_err_t read_regs(uint8_t reg, uint8_t* out, size_t len) {
        return i2c_master_transmit_receive(dev_, &reg, 1, out, len, 25);
    }

    i2c_master_bus_handle_t bus_ = nullptr;
    i2c_master_dev_handle_t dev_ = nullptr;
    bool present_ = false;
    uint8_t addr_ = 0;
    uint8_t who_am_i_ = 0;
    float prev_ax_ = 0.0f;
    float prev_ay_ = 0.0f;
    float prev_az_ = 1.0f;
    uint64_t last_spike_ms_ = 0;
    int shake_hits_ = 0;
};

}  // namespace mochi::hw
