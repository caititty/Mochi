#pragma once
#include <atomic>
#include <cstdint>
#include <cstring>

#include "driver/uart.h"
#include "esp_err.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"

namespace mochi::bridge {

// Minimal, framing-safe binary packet protocol over UART0 (460800 baud) for USB Mac Brain Bridge:
//   [0xAA, 0x55, type(1B), len_lo(1B), len_hi(1B), payload(len bytes)]
inline constexpr uint8_t kMagic0 = 0xAA;
inline constexpr uint8_t kMagic1 = 0x55;
inline constexpr size_t kMaxPayload = 2048;

enum class PktType : uint8_t {
    EvtPttStart   = 0x01,
    AudioUpPcm    = 0x02,
    EvtPttStop    = 0x03,
    EvtTouchShort = 0x04,
    EvtHeartbeat  = 0x05,

    CmdSetMood    = 0x10,
    AudioDownStart = 0x11,
    AudioDownPcm   = 0x12,
    AudioDownStop  = 0x13,
    CmdPing       = 0x14,
};

class UsbSerialBridge {
public:
    using RxCallback = void (*)(PktType type, const uint8_t* payload, uint16_t len, void* ctx);

    esp_err_t init(RxCallback cb, void* ctx) {
        cb_ = cb;
        ctx_ = ctx;
        tx_mutex_ = xSemaphoreCreateMutex();

        uart_config_t ucfg{};
        ucfg.baud_rate = 460800;
        ucfg.data_bits = UART_DATA_8_BITS;
        ucfg.parity = UART_PARITY_DISABLE;
        ucfg.stop_bits = UART_STOP_BITS_1;
        ucfg.flow_ctrl = UART_HW_FLOWCTRL_DISABLE;
        ucfg.source_clk = UART_SCLK_DEFAULT;

        ESP_ERROR_CHECK(uart_driver_install(UART_NUM_0, 8192, 8192, 0, nullptr, 0));
        ESP_ERROR_CHECK(uart_param_config(UART_NUM_0, &ucfg));
        ready_ = true;
        xTaskCreate(&UsbSerialBridge::rx_task_trampoline, "mochi_usb_rx", 4096, this, 6, nullptr);
        return ESP_OK;
    }

    void send_packet(PktType type, const uint8_t* payload, uint16_t len) {
        if (!ready_ || len > kMaxPayload) return;
        const uint8_t hdr[5] = {
            kMagic0, kMagic1,
            static_cast<uint8_t>(type),
            static_cast<uint8_t>(len & 0xFFU),
            static_cast<uint8_t>((len >> 8) & 0xFFU),
        };
        if (xSemaphoreTake(tx_mutex_, pdMS_TO_TICKS(50)) == pdTRUE) {
            uart_write_bytes(UART_NUM_0, hdr, sizeof(hdr));
            if (len > 0 && payload != nullptr) {
                uart_write_bytes(UART_NUM_0, payload, len);
            }
            xSemaphoreGive(tx_mutex_);
        }
    }

    bool host_connected() const { return host_connected_.load(std::memory_order_relaxed); }

private:
    static void rx_task_trampoline(void* arg) {
        static_cast<UsbSerialBridge*>(arg)->rx_task_loop();
    }

    bool read_exact(uint8_t* dst, size_t n) {
        size_t got = 0;
        while (got < n) {
            const int r = uart_read_bytes(UART_NUM_0, dst + got, n - got, pdMS_TO_TICKS(100));
            if (r > 0) got += static_cast<size_t>(r);
            else if (got == 0) return false;  // idle timeout before frame start
        }
        return true;
    }

    void rx_task_loop() {
        static uint8_t payload[kMaxPayload];
        while (true) {
            uint8_t b = 0;
            if (uart_read_bytes(UART_NUM_0, &b, 1, pdMS_TO_TICKS(100)) != 1) continue;
            if (b != kMagic0) continue;
            if (uart_read_bytes(UART_NUM_0, &b, 1, pdMS_TO_TICKS(50)) != 1) continue;
            if (b != kMagic1) continue;

            uint8_t hdr[3]{};
            if (!read_exact(hdr, 3)) continue;
            const PktType type = static_cast<PktType>(hdr[0]);
            const uint16_t len = static_cast<uint16_t>(hdr[1]) | (static_cast<uint16_t>(hdr[2]) << 8);
            if (len > kMaxPayload) continue;
            if (len > 0 && !read_exact(payload, len)) continue;

            host_connected_.store(true, std::memory_order_relaxed);
            if (cb_) cb_(type, payload, len, ctx_);
        }
    }

    SemaphoreHandle_t tx_mutex_ = nullptr;
    RxCallback cb_ = nullptr;
    void* ctx_ = nullptr;
    bool ready_ = false;
    std::atomic<bool> host_connected_{false};
};

}  // namespace mochi::bridge
