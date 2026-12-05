#pragma once
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdint>
#include <cstring>

#include "driver/i2s_std.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/ringbuf.h"
#include "freertos/task.h"

#include "mochi_pins.hpp"

namespace mochi::audio {

enum class SoundEffect : uint8_t {
    None = 0,
    BootChime,
    HappyChirp,
    TickleGiggle,
    DizzyWarble,
    SurprisedPop,
    WakeChirp
};

// Real ESP-IDF v5.4 I2S audio engine for MAX98357A (I2S0 TX) + INMP441 (I2S1 RX).
// Supports:
//   - Local synthesized cute pet sounds (zero-latency offline feedback)
//   - Live streamed 16kHz s16le TTS playback from Mac Brain Bridge via FreeRTOS ring buffer
//   - Live 16kHz s16le Push-To-Talk mic capture from INMP441 -> Mac Brain Bridge
class DesktopAudioEngine {
public:
    static constexpr uint32_t kSampleRate = 16000;
    using MicCallback = void (*)(const int16_t* pcm, size_t samples, void* ctx);

    esp_err_t init() {
        // 1. MAX98357A I2S TX on I2S_NUM_0 (BCLK=18, LRC=38, DIN=39)
        i2s_chan_config_t tx_chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
        tx_chan_cfg.auto_clear = true;
        esp_err_t err = i2s_new_channel(&tx_chan_cfg, &tx_chan_, nullptr);
        if (err == ESP_OK) {
            i2s_std_config_t tx_std_cfg{};
            tx_std_cfg.clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(kSampleRate);
            tx_std_cfg.slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO);
            tx_std_cfg.gpio_cfg.mclk = I2S_GPIO_UNUSED;
            tx_std_cfg.gpio_cfg.bclk = pins::kI2sAmpBclk;
            tx_std_cfg.gpio_cfg.ws   = pins::kI2sAmpLrc;
            tx_std_cfg.gpio_cfg.dout = pins::kI2sAmpDin;
            tx_std_cfg.gpio_cfg.din  = I2S_GPIO_UNUSED;
            err = i2s_channel_init_std_mode(tx_chan_, &tx_std_cfg);
            if (err == ESP_OK) {
                err = i2s_channel_enable(tx_chan_);
            }
        }
        tx_ready_ = (err == ESP_OK);

        // 2. INMP441 I2S RX on I2S_NUM_1 (SCK=15, WS=16, SD=17, L/R tied to GND -> LEFT)
        i2s_chan_config_t rx_chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1, I2S_ROLE_MASTER);
        esp_err_t rx_err = i2s_new_channel(&rx_chan_cfg, nullptr, &rx_chan_);
        if (rx_err == ESP_OK) {
            i2s_std_config_t rx_std_cfg{};
            rx_std_cfg.clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(kSampleRate);
            rx_std_cfg.slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO);
            rx_std_cfg.slot_cfg.slot_mask = I2S_STD_SLOT_LEFT;
            rx_std_cfg.gpio_cfg.mclk = I2S_GPIO_UNUSED;
            rx_std_cfg.gpio_cfg.bclk = pins::kI2sMicSck;
            rx_std_cfg.gpio_cfg.ws   = pins::kI2sMicWs;
            rx_std_cfg.gpio_cfg.dout = I2S_GPIO_UNUSED;
            rx_std_cfg.gpio_cfg.din  = pins::kI2sMicSd;
            rx_err = i2s_channel_init_std_mode(rx_chan_, &rx_std_cfg);
            if (rx_err == ESP_OK) {
                rx_err = i2s_channel_enable(rx_chan_);
            }
        }
        rx_ready_ = (rx_err == ESP_OK);

        // 24 KB byte ring buffer for smooth streamed TTS playback (~0.75s at 16kHz 16-bit)
        tx_rb_ = xRingbufferCreate(24576, RINGBUF_TYPE_BYTEBUF);

        if (tx_ready_) {
            xTaskCreate(&DesktopAudioEngine::tx_task_trampoline, "mochi_tx", 4096, this, 5, nullptr);
        }
        if (rx_ready_) {
            xTaskCreate(&DesktopAudioEngine::rx_task_trampoline, "mochi_rx", 4096, this, 4, nullptr);
        }
        return ESP_OK;
    }

    void play(SoundEffect fx) {
        if (!tx_ready_ || streaming_tts_.load(std::memory_order_relaxed)) return;
        pending_fx_.store(static_cast<uint8_t>(fx), std::memory_order_release);
    }

    void begin_tts_stream() {
        streaming_tts_.store(true, std::memory_order_release);
    }

    void push_tts_pcm(const uint8_t* data, size_t len) {
        if (!tx_ready_ || !tx_rb_ || !data || len == 0) return;
        (void)xRingbufferSend(tx_rb_, data, len, pdMS_TO_TICKS(60));
    }

    void end_tts_stream() {
        streaming_tts_.store(false, std::memory_order_release);
    }

    bool is_speaking() const {
        return streaming_tts_.load(std::memory_order_relaxed) || tx_busy_.load(std::memory_order_relaxed);
    }

    void set_mic_callback(MicCallback cb, void* ctx) {
        mic_cb_ctx_ = ctx;
        mic_cb_ = cb;
    }

    void set_recording(bool enable) {
        recording_.store(enable, std::memory_order_release);
    }

    bool is_recording() const { return recording_.load(std::memory_order_relaxed); }
    int32_t latest_mic_rms() const { return mic_rms_.load(std::memory_order_relaxed); }
    bool tx_ready() const { return tx_ready_; }
    bool rx_ready() const { return rx_ready_; }

private:
    static void tx_task_trampoline(void* arg) {
        static_cast<DesktopAudioEngine*>(arg)->tx_task_loop();
    }
    static void rx_task_trampoline(void* arg) {
        static_cast<DesktopAudioEngine*>(arg)->rx_task_loop();
    }

    void write_glide(float f_start, float f_end, int duration_ms, float vol = 0.24f) {
        if (!tx_ready_ || !tx_chan_) return;
        const int total_samples = (static_cast<int>(kSampleRate) * duration_ms) / 1000;
        int16_t buf[256];
        double phase = 0.0;
        constexpr double kTwoPi = 6.283185307179586;

        int done = 0;
        while (done < total_samples) {
            const int n = std::min(256, total_samples - done);
            for (int i = 0; i < n; ++i) {
                const float t = static_cast<float>(done + i) / static_cast<float>(total_samples);
                float env = 1.0f;
                if (t < 0.08f) env = t / 0.08f;
                else if (t > 0.82f) env = (1.0f - t) / 0.18f;
                const float freq = f_start + (f_end - f_start) * t;
                phase += (kTwoPi * static_cast<double>(freq)) / static_cast<double>(kSampleRate);
                const float s = 0.80f * std::sin(static_cast<float>(phase)) +
                                0.20f * std::sin(static_cast<float>(phase * 2.0));
                buf[i] = static_cast<int16_t>(s * env * vol * 32000.0f);
            }
            size_t written = 0;
            i2s_channel_write(tx_chan_, buf, static_cast<size_t>(n) * sizeof(int16_t), &written, pdMS_TO_TICKS(100));
            done += n;
        }
    }

    void write_silence(int duration_ms) {
        if (!tx_ready_ || !tx_chan_) return;
        const int total_samples = (static_cast<int>(kSampleRate) * duration_ms) / 1000;
        static const int16_t zeros[256] = {};
        int done = 0;
        while (done < total_samples) {
            const int n = std::min(256, total_samples - done);
            size_t written = 0;
            i2s_channel_write(tx_chan_, zeros, static_cast<size_t>(n) * sizeof(int16_t), &written, pdMS_TO_TICKS(100));
            done += n;
        }
    }

    void render_effect(SoundEffect fx) {
        switch (fx) {
        case SoundEffect::BootChime:
            write_glide(523.25f, 523.25f, 95, 0.22f);
            write_silence(20);
            write_glide(659.25f, 659.25f, 95, 0.22f);
            write_silence(20);
            write_glide(783.99f, 783.99f, 95, 0.22f);
            write_silence(20);
            write_glide(1046.5f, 1046.5f, 180, 0.24f);
            break;
        case SoundEffect::HappyChirp:
            write_glide(620.0f, 980.0f, 130, 0.25f);
            write_silence(35);
            write_glide(840.0f, 1320.0f, 160, 0.25f);
            break;
        case SoundEffect::TickleGiggle:
            write_glide(880.0f, 1180.0f, 80, 0.24f);
            write_silence(25);
            write_glide(960.0f, 1320.0f, 80, 0.24f);
            write_silence(25);
            write_glide(1080.0f, 1520.0f, 110, 0.25f);
            break;
        case SoundEffect::DizzyWarble:
            write_glide(920.0f, 520.0f, 110, 0.24f);
            write_glide(640.0f, 380.0f, 120, 0.24f);
            write_glide(480.0f, 280.0f, 150, 0.22f);
            break;
        case SoundEffect::SurprisedPop:
            write_glide(420.0f, 1150.0f, 120, 0.24f);
            break;
        case SoundEffect::WakeChirp:
            write_glide(580.0f, 880.0f, 120, 0.20f);
            break;
        case SoundEffect::None:
            break;
        }
        write_silence(30);
    }

    void tx_task_loop() {
        int16_t scaled[512];
        while (true) {
            // Drain streamed TTS PCM from ring buffer first (smooth continuous speech!)
            if (tx_rb_) {
                size_t item_size = 0;
                uint8_t* data = static_cast<uint8_t*>(
                    xRingbufferReceiveUpTo(tx_rb_, &item_size, pdMS_TO_TICKS(15), sizeof(scaled)));
                if (data && item_size >= 2) {
                    tx_busy_.store(true, std::memory_order_relaxed);
                    const size_t n_samples = item_size / 2;
                    for (size_t i = 0; i < n_samples; ++i) {
                        const int16_t raw = static_cast<int16_t>(
                            static_cast<uint16_t>(data[2 * i]) |
                            (static_cast<uint16_t>(data[2 * i + 1]) << 8));
                        // Gentle 60% gain so 3.3V MAX98357A is crisp & never clips or browns out USB
                        scaled[i] = static_cast<int16_t>((static_cast<int32_t>(raw) * 60) / 100);
                    }
                    vRingbufferReturnItem(tx_rb_, data);
                    size_t written = 0;
                    i2s_channel_write(tx_chan_, scaled, n_samples * sizeof(int16_t), &written, pdMS_TO_TICKS(100));
                    continue;
                }
                if (data) vRingbufferReturnItem(tx_rb_, data);
            }
            tx_busy_.store(false, std::memory_order_relaxed);

            const uint8_t fx = pending_fx_.exchange(0, std::memory_order_acq_rel);
            if (fx != 0) {
                render_effect(static_cast<SoundEffect>(fx));
            }
        }
    }

    void rx_task_loop() {
        int32_t raw[128];     // 8 ms at 16 kHz (proven reliable chunk size on INMP441 I2S1)
        int16_t pcm16[128];
        while (true) {
            size_t bytes_read = 0;
            const esp_err_t r = i2s_channel_read(rx_chan_, raw, sizeof(raw), &bytes_read, pdMS_TO_TICKS(150));
            if ((r == ESP_OK || r == ESP_ERR_TIMEOUT) && bytes_read >= sizeof(int32_t) * 16) {
                const size_t count = bytes_read / sizeof(int32_t);
                int64_t mean = 0;
                for (size_t i = 0; i < count; ++i) mean += (raw[i] >> 14);
                mean /= static_cast<int64_t>(count);

                uint64_t acc = 0;
                for (size_t i = 0; i < count; ++i) {
                    const int64_t centered = (raw[i] >> 14) - mean;
                    acc += static_cast<uint64_t>(centered * centered);
                    const int64_t boosted = std::clamp<int64_t>(centered * 6, -32767, 32767);
                    pcm16[i] = static_cast<int16_t>(boosted);
                }
                const int32_t rms = static_cast<int32_t>(std::sqrt(static_cast<double>(acc) / static_cast<double>(count)));
                mic_rms_.store(rms, std::memory_order_relaxed);

                if (recording_.load(std::memory_order_relaxed) &&
                    !streaming_tts_.load(std::memory_order_relaxed) &&
                    mic_cb_ != nullptr) {
                    mic_cb_(pcm16, count, mic_cb_ctx_);
                }
            } else {
                vTaskDelay(pdMS_TO_TICKS(10));
            }
        }
    }

    i2s_chan_handle_t tx_chan_ = nullptr;
    i2s_chan_handle_t rx_chan_ = nullptr;
    RingbufHandle_t tx_rb_ = nullptr;
    bool tx_ready_ = false;
    bool rx_ready_ = false;
    std::atomic<uint8_t> pending_fx_{0};
    std::atomic<bool> streaming_tts_{false};
    std::atomic<bool> tx_busy_{false};
    std::atomic<bool> recording_{false};
    std::atomic<int32_t> mic_rms_{0};
    MicCallback mic_cb_ = nullptr;
    void* mic_cb_ctx_ = nullptr;
};

}  // namespace mochi::audio
