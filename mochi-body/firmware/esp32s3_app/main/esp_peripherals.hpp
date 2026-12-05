#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>

#include "driver/gpio.h"
#include "driver/i2c_master.h"
#include "driver/ledc.h"
#include "driver/spi_master.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#include "mochi_face_renderer.hpp"
#include "mochi_pins.hpp"
#include "peripheral_hal.hpp"

namespace mochi::hw {

inline const char* expr_name(Expression e) {
    switch (e) {
    case Expression::BootNeutral: return "BootNeutral";
    case Expression::IdleCalm: return "IdleCalm";
    case Expression::Listening: return "Listening";
    case Expression::Speaking: return "Speaking";
    case Expression::HappyWag: return "HappyWag";
    case Expression::ChargingLocked: return "ChargingLocked";
    case Expression::ThermalDerated: return "ThermalDerated";
    case Expression::FaultSafe: return "FaultSafe";
    case Expression::Sleeping: return "Sleeping";
    }
    return "Unknown";
}

// Real ESP-IDF LEDC 50Hz SG90 Servo driver with physical PWM cut on disable_pwm()
class EspServoPort : public ServoPort {
public:
    esp_err_t init() {
        ledc_timer_config_t tcfg{};
        tcfg.speed_mode = pins::kLedcMode;
        tcfg.duty_resolution = LEDC_TIMER_14_BIT;
        tcfg.timer_num = pins::kServoTimer;
        tcfg.freq_hz = 50;
        tcfg.clk_cfg = LEDC_AUTO_CLK;
        ESP_ERROR_CHECK(ledc_timer_config(&tcfg));

        ledc_channel_config_t ccfg{};
        ccfg.gpio_num = pins::kServoPwm;
        ccfg.speed_mode = pins::kLedcMode;
        ccfg.channel = pins::kServoChannel;
        ccfg.intr_type = LEDC_INTR_DISABLE;
        ccfg.timer_sel = pins::kServoTimer;
        ccfg.duty = 0;
        ccfg.hpoint = 0;
        ESP_ERROR_CHECK(ledc_channel_config(&ccfg));
        disable_pwm();
        return ESP_OK;
    }

    void set_angle_deg(double angle_deg) override {
        const double clamped = std::clamp(angle_deg, -25.0, 25.0);
        // Center 1500us +/- (angle/90)*1000us over 20000us (50Hz) 14-bit period (16384 ticks)
        const double pulse_us = 1500.0 + (clamped / 90.0) * 1000.0;
        const uint32_t duty = static_cast<uint32_t>((pulse_us / 20000.0) * 16384.0);
        ledc_set_duty(pins::kLedcMode, pins::kServoChannel, duty);
        ledc_update_duty(pins::kLedcMode, pins::kServoChannel);
        last_angle_deg_ = clamped;
        last_duty_ = duty;
        pwm_enabled_ = true;
    }

    void disable_pwm() override {
        ledc_stop(pins::kLedcMode, pins::kServoChannel, 0);
        last_duty_ = 0;
        pwm_enabled_ = false;
    }

    bool pwm_enabled() const { return pwm_enabled_; }
    uint32_t last_duty() const { return last_duty_; }
    double last_angle_deg() const { return last_angle_deg_; }

private:
    bool pwm_enabled_ = false;
    uint32_t last_duty_ = 0;
    double last_angle_deg_ = 0.0;
};

enum class DesktopMood : uint8_t {
    IdleCalm = 0,
    HappyPet,
    Tickled,
    Dizzy,
    Surprised,
    Sleepy,
    Listening,
    Thinking,
    Speaking
};

inline const char* desktop_mood_name(DesktopMood m) {
    switch (m) {
    case DesktopMood::IdleCalm: return "IdleCalm";
    case DesktopMood::HappyPet: return "HappyPet";
    case DesktopMood::Tickled: return "Tickled";
    case DesktopMood::Dizzy: return "Dizzy";
    case DesktopMood::Surprised: return "Surprised";
    case DesktopMood::Sleepy: return "Sleepy";
    case DesktopMood::Listening: return "Listening";
    case DesktopMood::Thinking: return "Thinking";
    case DesktopMood::Speaking: return "Speaking";
    }
    return "Unknown";
}

// Real ESP-IDF SPI ILI9341 2.4" TFT + LEDC Backlight expression renderer
class EspDisplayPort : public DisplayPort {
public:
    esp_err_t init() {
        gpio_config_t gcfg{};
        gcfg.pin_bit_mask = (1ULL << pins::kDisplayDc) | (1ULL << pins::kDisplayRst);
        gcfg.mode = GPIO_MODE_OUTPUT;
        ESP_ERROR_CHECK(gpio_config(&gcfg));
        gpio_set_level(pins::kDisplayRst, 0);
        vTaskDelay(pdMS_TO_TICKS(10));
        gpio_set_level(pins::kDisplayRst, 1);
        vTaskDelay(pdMS_TO_TICKS(10));

        // Backlight PWM (5 kHz, 10-bit)
        ledc_timer_config_t blt{};
        blt.speed_mode = pins::kLedcMode;
        blt.duty_resolution = LEDC_TIMER_10_BIT;
        blt.timer_num = pins::kBlTimer;
        blt.freq_hz = 5000;
        blt.clk_cfg = LEDC_AUTO_CLK;
        ESP_ERROR_CHECK(ledc_timer_config(&blt));

        ledc_channel_config_t blc{};
        blc.gpio_num = pins::kDisplayBlPwm;
        blc.speed_mode = pins::kLedcMode;
        blc.channel = pins::kBlChannel;
        blc.timer_sel = pins::kBlTimer;
        blc.duty = 512;
        ESP_ERROR_CHECK(ledc_channel_config(&blc));

        spi_bus_config_t buscfg{};
        buscfg.mosi_io_num = pins::kDisplayMosi;
        buscfg.miso_io_num = -1;
        buscfg.sclk_io_num = pins::kDisplaySclk;
        buscfg.quadwp_io_num = -1;
        buscfg.quadhd_io_num = -1;
        buscfg.max_transfer_sz = 320 * 20 * 2;
        ESP_ERROR_CHECK(spi_bus_initialize(pins::kDisplaySpiHost, &buscfg, SPI_DMA_CH_AUTO));

        spi_device_interface_config_t devcfg{};
        devcfg.clock_speed_hz = 26 * 1000 * 1000;
        devcfg.mode = 0;
        devcfg.spics_io_num = pins::kDisplayCs;
        devcfg.queue_size = 4;
        ESP_ERROR_CHECK(spi_bus_add_device(pins::kDisplaySpiHost, &devcfg, &spi_));

        init_ili9341();
        ready_ = true;
        return ESP_OK;
    }

    void set_expression(Expression expr) override {
        if (expr == current_expr_ && rendered_once_) return;
        current_expr_ = expr;
        rendered_once_ = true;
        if (ready_) render_mochi_face(expr);
    }

    void set_desktop_mood(DesktopMood mood, bool blink = false) {
        mochi::face::FrameParams fp{};
        fp.mood = static_cast<mochi::face::Mood>(static_cast<uint8_t>(mood));
        fp.blink_amt = blink ? 1.0f : 0.0f;
        render_desktop_frame(fp);
    }

    void render_desktop_frame(const mochi::face::FrameParams& fp) {
        current_mood_ = static_cast<DesktopMood>(static_cast<uint8_t>(fp.mood));
        rendered_desktop_once_ = true;
        if (!ready_) return;
        const uint8_t col[4] = {0x00, 0x00, 0x01, 0x3F};  // 0..319
        const uint8_t row[4] = {0x00, 0x00, 0x00, 0xEF};  // 0..239
        send_cmd(0x2A); send_data(col, 4);
        send_cmd(0x2B); send_data(row, 4);
        send_cmd(0x2C);
        static uint16_t strip[320 * 16];
        for (int y = 0; y < 240; y += 16) {
            mochi::face::render_strip(strip, y, 16, fp);
            send_data(reinterpret_cast<const uint8_t*>(strip), sizeof(strip));
        }
    }

    void set_brightness(int pct) override {
        brightness_pct_ = std::clamp(pct, 0, 100);
        const uint32_t duty = static_cast<uint32_t>((brightness_pct_ * 1023) / 100);
        ledc_set_duty(pins::kLedcMode, pins::kBlChannel, duty);
        ledc_update_duty(pins::kLedcMode, pins::kBlChannel);
    }

    Expression expression() const { return current_expr_; }
    int brightness() const { return brightness_pct_; }

private:
    static uint16_t rgb565_be(uint8_t r, uint8_t g, uint8_t b) {
        const uint16_t c = static_cast<uint16_t>(((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3));
        return static_cast<uint16_t>((c >> 8) | (c << 8));
    }

    void send_cmd(uint8_t cmd) {
        gpio_set_level(pins::kDisplayDc, 0);
        spi_transaction_t t{};
        t.length = 8;
        t.tx_buffer = &cmd;
        spi_device_polling_transmit(spi_, &t);
    }

    void send_data(const uint8_t* data, size_t len) {
        if (!len) return;
        gpio_set_level(pins::kDisplayDc, 1);
        spi_transaction_t t{};
        t.length = len * 8;
        t.tx_buffer = data;
        spi_device_polling_transmit(spi_, &t);
    }

    void init_ili9341() {
        send_cmd(0x01);  // SWRESET
        vTaskDelay(pdMS_TO_TICKS(5));
        send_cmd(0x11);  // SLPOUT
        vTaskDelay(pdMS_TO_TICKS(5));
        const uint8_t pixfmt = 0x55;  // RGB565
        send_cmd(0x3A);
        send_data(&pixfmt, 1);
        const uint8_t madctl = 0x28;  // Landscape 320x240 BGR
        send_cmd(0x36);
        send_data(&madctl, 1);
        send_cmd(0x29);  // DISPON
    }

    void fill_rect(uint16_t x, uint16_t y, uint16_t w, uint16_t h, uint16_t color_be) {
        const uint8_t col[4] = {
            static_cast<uint8_t>(x >> 8), static_cast<uint8_t>(x & 0xFF),
            static_cast<uint8_t>((x + w - 1) >> 8), static_cast<uint8_t>((x + w - 1) & 0xFF)
        };
        const uint8_t row[4] = {
            static_cast<uint8_t>(y >> 8), static_cast<uint8_t>(y & 0xFF),
            static_cast<uint8_t>((y + h - 1) >> 8), static_cast<uint8_t>((y + h - 1) & 0xFF)
        };
        send_cmd(0x2A); send_data(col, 4);
        send_cmd(0x2B); send_data(row, 4);
        send_cmd(0x2C);
        uint16_t line[64];
        for (auto& px : line) px = color_be;
        size_t remaining = static_cast<size_t>(w) * h;
        while (remaining > 0) {
            const size_t chunk = std::min<size_t>(remaining, 64);
            send_data(reinterpret_cast<const uint8_t*>(line), chunk * 2);
            remaining -= chunk;
        }
    }

    void render_mochi_face(Expression expr) {
        // Glossy dark visor background matching B6-AP1 palette (#17141d)
        const uint16_t bg = rgb565_be(0x17, 0x14, 0x1D);
        const uint16_t purple = rgb565_be(0x8C, 0x57, 0xE0);
        const uint16_t lavender = rgb565_be(0xCF, 0xAE, 0xFF);
        const uint16_t white = rgb565_be(0xFF, 0xFF, 0xFF);
        const uint16_t coral = rgb565_be(0xF2, 0x78, 0x80);
        const uint16_t amber = rgb565_be(0xF0, 0xA8, 0x30);
        const uint16_t red = rgb565_be(0xE0, 0x38, 0x38);
        const uint16_t mint = rgb565_be(0x7D, 0xAE, 0x8D);

        fill_rect(0, 0, 320, 240, bg);
        uint16_t eye_color = purple;
        uint16_t mouth_color = coral;
        if (expr == Expression::ThermalDerated) eye_color = amber;
        else if (expr == Expression::FaultSafe) { eye_color = red; mouth_color = red; }
        else if (expr == Expression::ChargingLocked) eye_color = mint;
        else if (expr == Expression::Sleeping) eye_color = rgb565_be(0x4A, 0x3A, 0x6A);

        // Left & right Mochi purple eyes + lavender core + white highlight
        const uint16_t eye_h = (expr == Expression::Sleeping) ? 10 : 64;
        const uint16_t eye_y = (expr == Expression::Sleeping) ? 104 : 72;
        fill_rect(64, eye_y, 56, eye_h, eye_color);
        fill_rect(200, eye_y, 56, eye_h, eye_color);
        if (expr != Expression::Sleeping) {
            fill_rect(76, eye_y + 14, 32, 36, lavender);
            fill_rect(212, eye_y + 14, 32, 36, lavender);
            fill_rect(74, eye_y + 10, 12, 12, white);
            fill_rect(210, eye_y + 10, 12, 12, white);
        }
        // Happy coral mouth (wider when HappyWag or Speaking)
        const uint16_t mw = (expr == Expression::HappyWag || expr == Expression::Speaking) ? 52 : 34;
        fill_rect(160 - mw / 2, 162, mw, 18, mouth_color);
    }

    spi_device_handle_t spi_ = nullptr;
    bool ready_ = false;
    bool rendered_once_ = false;
    bool rendered_desktop_once_ = false;
    Expression current_expr_ = Expression::BootNeutral;
    DesktopMood current_mood_ = DesktopMood::IdleCalm;
    int brightness_pct_ = 70;
};

// Real ESP-IDF GPIO touch input (TTP223 / DFR0030 active-high) with optional belly touch & local sim override
class EspTouchPort : public TouchPort {
public:
    esp_err_t init() {
        gpio_config_t cfg{};
        cfg.pin_bit_mask = (1ULL << pins::kTouchInput) | (1ULL << pins::kTouchBellyInput);
        cfg.mode = GPIO_MODE_INPUT;
        cfg.pull_down_en = GPIO_PULLDOWN_ENABLE;
        return gpio_config(&cfg);
    }

    bool read_raw_pressed() override {
        if (sim_override_active_) return sim_pressed_;
        return gpio_get_level(pins::kTouchInput) != 0;
    }

    bool read_belly_pressed() const {
        if (sim_override_active_) return false;
        return gpio_get_level(pins::kTouchBellyInput) != 0;
    }

    void set_sim_override(bool enable, bool pressed = false) {
        sim_override_active_ = enable;
        sim_pressed_ = pressed;
    }

private:
    bool sim_override_active_ = false;
    bool sim_pressed_ = false;
};

// Audio port adapter (tracks mute/gain/mic gate; real MAX98357A/INMP441 acoustics remain B7)
class EspAudioPort : public AudioPort {
public:
    void set_volume(int pct) override {
        volume_pct_ = std::clamp(pct, 0, 100);
        muted_ = (volume_pct_ == 0);
    }
    void set_mic_enabled(bool enabled) override { mic_enabled_ = enabled; }
    void mute_speaker() override { muted_ = true; }

    int volume() const { return volume_pct_; }
    bool muted() const { return muted_; }
    bool mic_enabled() const { return mic_enabled_; }

private:
    int volume_pct_ = 0;
    bool muted_ = true;
    bool mic_enabled_ = false;
};

// Real ESP-IDF GPIO branch-fault + I2C bus probe adapter.
// Hardware mode NEVER fabricates valid battery/temp when MAX17048/NTC is absent.
class EspTelemetryPort : public TelemetryPort {
public:
    esp_err_t init() {
        gpio_config_t cfg{};
        cfg.pin_bit_mask = (1ULL << pins::kFaultMcuN) |
                           (1ULL << pins::kFaultAudioN) |
                           (1ULL << pins::kFaultServoN) |
                           (1ULL << pins::kChargePresentN);
        cfg.mode = GPIO_MODE_INPUT;
        cfg.pull_up_en = GPIO_PULLUP_ENABLE;
        ESP_ERROR_CHECK(gpio_config(&cfg));

        i2c_master_bus_config_t bus_cfg{};
        bus_cfg.i2c_port = I2C_NUM_0;
        bus_cfg.sda_io_num = pins::kI2cSda;
        bus_cfg.scl_io_num = pins::kI2cScl;
        bus_cfg.clk_source = I2C_CLK_SRC_DEFAULT;
        bus_cfg.glitch_ignore_cnt = 7;
        bus_cfg.flags.enable_internal_pullup = true;
        const esp_err_t err = i2c_new_master_bus(&bus_cfg, &i2c_bus_);
        if (err == ESP_OK) {
            // Probe MAX17048 (0x36); if absent, hw_i2c_gauge_present_ stays false
            hw_i2c_gauge_present_ = (i2c_master_probe(i2c_bus_, 0x36, 20) == ESP_OK);
        }
        return ESP_OK;
    }

    Sensors read_sensors() override {
        if (sim_override_active_) return sim_sensors_;
        Sensors s{};
        s.sampled_ms = static_cast<uint64_t>(esp_timer_get_time() / 1000ULL);
        s.charging = (gpio_get_level(pins::kChargePresentN) == 0);
        // Without real verified I2C MAX17048 + NTC hardware, valid stays false (fail-safe!).
        s.valid = hw_i2c_gauge_present_;
        return s;
    }

    BranchFaults read_branch_faults() override {
        if (sim_override_active_) return sim_faults_;
        BranchFaults bf{};
        bf.mcu_ok = (gpio_get_level(pins::kFaultMcuN) != 0);
        bf.audio_ok = (gpio_get_level(pins::kFaultAudioN) != 0);
        bf.servo_ok = (gpio_get_level(pins::kFaultServoN) != 0);
        return bf;
    }

    void set_sim_override(bool enable, const Sensors& s = {}, const BranchFaults& bf = {}) {
        sim_override_active_ = enable;
        sim_sensors_ = s;
        sim_faults_ = bf;
    }

    bool hw_gauge_present() const { return hw_i2c_gauge_present_; }
    i2c_master_bus_handle_t i2c_bus() const { return i2c_bus_; }

private:
    i2c_master_bus_handle_t i2c_bus_ = nullptr;
    bool hw_i2c_gauge_present_ = false;
    bool sim_override_active_ = false;
    Sensors sim_sensors_{};
    BranchFaults sim_faults_{};
};

}  // namespace mochi::hw
