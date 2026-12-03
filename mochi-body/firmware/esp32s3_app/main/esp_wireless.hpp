#pragma once
#include <cstdio>
#include <cstdint>
#include <cstring>

#include "esp_event.h"
#include "esp_log.h"
#include "esp_netif.h"
#include "esp_random.h"
#include "esp_wifi.h"
#include "host/ble_hs.h"
#include "host/ble_uuid.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"

#include "ble_framing_codec.hpp"
#include "network_manager.hpp"

namespace mochi::wireless {

inline constexpr const char* kTag = "mochi_wireless";
inline constexpr const char* kFirmwareRev = "mochi-body-esp32s3/0.2-dev";

// Exact 128-bit UUIDs from protocol/body/gatt.json (LSB-first for NimBLE)
inline const ble_uuid128_t kSvcMgmtUuid = BLE_UUID128_INIT(
    0x20, 0x00, 0x0c, 0xd4, 0x64, 0xa8, 0xf4, 0x9a,
    0x08, 0x4b, 0xe9, 0x6f, 0x00, 0xa1, 0x35, 0x78);

inline const ble_uuid128_t kChrStatusUuid = BLE_UUID128_INIT(
    0x20, 0x00, 0x0c, 0xd4, 0x64, 0xa8, 0xf4, 0x9a,
    0x08, 0x4b, 0xe9, 0x6f, 0x01, 0xa1, 0x35, 0x78);

inline const ble_uuid128_t kChrAppliedSettingsUuid = BLE_UUID128_INIT(
    0x20, 0x00, 0x0c, 0xd4, 0x64, 0xa8, 0xf4, 0x9a,
    0x08, 0x4b, 0xe9, 0x6f, 0x02, 0xa1, 0x35, 0x78);

inline const ble_uuid128_t kChrControlReqUuid = BLE_UUID128_INIT(
    0x20, 0x00, 0x0c, 0xd4, 0x64, 0xa8, 0xf4, 0x9a,
    0x08, 0x4b, 0xe9, 0x6f, 0x03, 0xa1, 0x35, 0x78);

inline const ble_uuid128_t kChrCommandResUuid = BLE_UUID128_INIT(
    0x20, 0x00, 0x0c, 0xd4, 0x64, 0xa8, 0xf4, 0x9a,
    0x08, 0x4b, 0xe9, 0x6f, 0x04, 0xa1, 0x35, 0x78);

inline const ble_uuid128_t kChrSafetyEventsUuid = BLE_UUID128_INIT(
    0x20, 0x00, 0x0c, 0xd4, 0x64, 0xa8, 0xf4, 0x9a,
    0x08, 0x4b, 0xe9, 0x6f, 0x05, 0xa1, 0x35, 0x78);

inline const ble_uuid128_t kChrOwnerStatusUuid = BLE_UUID128_INIT(
    0x20, 0x00, 0x0c, 0xd4, 0x64, 0xa8, 0xf4, 0x9a,
    0x08, 0x4b, 0xe9, 0x6f, 0x06, 0xa1, 0x35, 0x78);

inline const ble_uuid128_t kChrCapabilitiesUuid = BLE_UUID128_INIT(
    0x20, 0x00, 0x0c, 0xd4, 0x64, 0xa8, 0xf4, 0x9a,
    0x08, 0x4b, 0xe9, 0x6f, 0x07, 0xa1, 0x35, 0x78);

inline const ble_uuid16_t kSvcDisUuid = BLE_UUID16_INIT(0x180A);
inline const ble_uuid16_t kChrFwRevUuid = BLE_UUID16_INIT(0x2A26);
inline const ble_uuid16_t kSvcBasUuid = BLE_UUID16_INIT(0x180F);
inline const ble_uuid16_t kChrBattLvlUuid = BLE_UUID16_INIT(0x2A19);

inline void generate_hex_nonce128(char out[33]) {
    uint8_t bytes[16]{};
    esp_fill_random(bytes, sizeof(bytes));
    for (int i = 0; i < 16; ++i) {
        std::snprintf(out + i * 2, 3, "%02x", bytes[i]);
    }
    out[32] = '\0';
}

struct WirelessState {
    bool wifi_sta_started = false;
    bool wifi_has_ip = false;
    bool ble_gatt_registered = false;
    bool owner_bound = false;  // Set only by local physical confirmation + protocomm owner-bind
    char boot_nonce[33]{};
    char session_nonce[33]{};
};

inline WirelessState g_wireless{};

inline int gatt_fw_rev_cb(uint16_t /*conn_handle*/, uint16_t /*attr_handle*/,
                          struct ble_gatt_access_ctxt* ctxt, void* /*arg*/) {
    if (ctxt->op == BLE_GATT_ACCESS_OP_READ_CHR) {
        return os_mbuf_append(ctxt->om, kFirmwareRev, std::strlen(kFirmwareRev)) == 0
                   ? 0
                   : BLE_ATT_ERR_INSUFFICIENT_RES;
    }
    return BLE_ATT_ERR_UNLIKELY;
}

// Battery level: authenticated owner only; unknown telemetry returns ATT error, never false 0%
inline int gatt_batt_cb(uint16_t /*conn_handle*/, uint16_t /*attr_handle*/,
                        struct ble_gatt_access_ctxt* /*ctxt*/, void* /*arg*/) {
    if (!g_wireless.owner_bound) return BLE_ATT_ERR_INSUFFICIENT_AUTHEN;
    return BLE_ATT_ERR_UNLIKELY;  // Real gauge reading pending hardware/B7
}

// Custom management characteristics strictly enforce encrypted + authenticated + bound owner
inline int gatt_mgmt_cb(uint16_t /*conn_handle*/, uint16_t /*attr_handle*/,
                        struct ble_gatt_access_ctxt* ctxt, void* /*arg*/) {
    if (!g_wireless.owner_bound) return BLE_ATT_ERR_INSUFFICIENT_AUTHEN;
    if (ctxt->op == BLE_GATT_ACCESS_OP_READ_CHR) {
        const char* stub = "{\"protocol_version\":\"body-mgmt/0.2-draft\",\"state\":\"READY\"}";
        return os_mbuf_append(ctxt->om, stub, std::strlen(stub)) == 0 ? 0 : BLE_ATT_ERR_INSUFFICIENT_RES;
    }
    return 0;
}

inline const struct ble_gatt_svc_def kGattServices[] = {
    {
        .type = BLE_GATT_SVC_TYPE_PRIMARY,
        .uuid = &kSvcDisUuid.u,
        .characteristics = (struct ble_gatt_chr_def[]){
            {
                .uuid = &kChrFwRevUuid.u,
                .access_cb = gatt_fw_rev_cb,
                .flags = BLE_GATT_CHR_F_READ,
            },
            {0}
        }
    },
    {
        .type = BLE_GATT_SVC_TYPE_PRIMARY,
        .uuid = &kSvcBasUuid.u,
        .characteristics = (struct ble_gatt_chr_def[]){
            {
                .uuid = &kChrBattLvlUuid.u,
                .access_cb = gatt_batt_cb,
                .flags = BLE_GATT_CHR_F_READ | BLE_GATT_CHR_F_READ_ENC | BLE_GATT_CHR_F_READ_AUTHEN,
            },
            {0}
        }
    },
    {
        .type = BLE_GATT_SVC_TYPE_PRIMARY,
        .uuid = &kSvcMgmtUuid.u,
        .characteristics = (struct ble_gatt_chr_def[]){
            {.uuid = &kChrStatusUuid.u, .access_cb = gatt_mgmt_cb,
             .flags = BLE_GATT_CHR_F_READ | BLE_GATT_CHR_F_NOTIFY | BLE_GATT_CHR_F_READ_ENC | BLE_GATT_CHR_F_READ_AUTHEN},
            {.uuid = &kChrAppliedSettingsUuid.u, .access_cb = gatt_mgmt_cb,
             .flags = BLE_GATT_CHR_F_READ | BLE_GATT_CHR_F_NOTIFY | BLE_GATT_CHR_F_READ_ENC | BLE_GATT_CHR_F_READ_AUTHEN},
            {.uuid = &kChrControlReqUuid.u, .access_cb = gatt_mgmt_cb,
             .flags = BLE_GATT_CHR_F_WRITE | BLE_GATT_CHR_F_WRITE_ENC | BLE_GATT_CHR_F_WRITE_AUTHEN},
            {.uuid = &kChrCommandResUuid.u, .access_cb = gatt_mgmt_cb,
             .flags = BLE_GATT_CHR_F_READ | BLE_GATT_CHR_F_INDICATE | BLE_GATT_CHR_F_READ_ENC | BLE_GATT_CHR_F_READ_AUTHEN},
            {.uuid = &kChrSafetyEventsUuid.u, .access_cb = gatt_mgmt_cb,
             .flags = BLE_GATT_CHR_F_READ | BLE_GATT_CHR_F_INDICATE | BLE_GATT_CHR_F_READ_ENC | BLE_GATT_CHR_F_READ_AUTHEN},
            {.uuid = &kChrOwnerStatusUuid.u, .access_cb = gatt_mgmt_cb,
             .flags = BLE_GATT_CHR_F_READ | BLE_GATT_CHR_F_READ_ENC | BLE_GATT_CHR_F_READ_AUTHEN},
            {.uuid = &kChrCapabilitiesUuid.u, .access_cb = gatt_mgmt_cb,
             .flags = BLE_GATT_CHR_F_READ | BLE_GATT_CHR_F_READ_ENC | BLE_GATT_CHR_F_READ_AUTHEN},
            {0}
        }
    },
    {0}
};

inline void wifi_event_handler(void* /*arg*/, esp_event_base_t base, int32_t id, void* /*data*/) {
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        g_wireless.wifi_has_ip = false;
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        g_wireless.wifi_has_ip = true;
        ESP_LOGI(kTag, "Wi-Fi STA obtained IP (service reachability still requires authenticated WSS)");
    }
}

inline esp_err_t init_wifi_sta() {
    ESP_ERROR_CHECK(esp_netif_init());
    ESP_ERROR_CHECK(esp_event_loop_create_default());
    esp_netif_create_default_wifi_sta();

    wifi_init_config_t wcfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_ERROR_CHECK(esp_wifi_init(&wcfg));
    ESP_ERROR_CHECK(esp_event_handler_register(WIFI_EVENT, ESP_EVENT_ANY_ID, &wifi_event_handler, nullptr));
    ESP_ERROR_CHECK(esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, &wifi_event_handler, nullptr));

    wifi_config_t sta_cfg{};
    std::strncpy(reinterpret_cast<char*>(sta_cfg.sta.ssid), CONFIG_MOCHI_WIFI_SSID, sizeof(sta_cfg.sta.ssid) - 1);
    std::strncpy(reinterpret_cast<char*>(sta_cfg.sta.password), CONFIG_MOCHI_WIFI_PASSWORD, sizeof(sta_cfg.sta.password) - 1);
    sta_cfg.sta.threshold.authmode = (std::strlen(CONFIG_MOCHI_WIFI_PASSWORD) == 0) ? WIFI_AUTH_OPEN : WIFI_AUTH_WPA2_PSK;

    ESP_ERROR_CHECK(esp_wifi_set_mode(WIFI_MODE_STA));
    ESP_ERROR_CHECK(esp_wifi_set_config(WIFI_IF_STA, &sta_cfg));
    ESP_ERROR_CHECK(esp_wifi_start());
    g_wireless.wifi_sta_started = true;
    return ESP_OK;
}

inline void nimble_host_task(void* /*param*/) {
    nimble_port_run();
    nimble_port_freertos_deinit();
}

inline esp_err_t init_nimble_gatt() {
    const esp_err_t err = nimble_port_init();
    if (err != ESP_OK) return err;

    // Enforce LE Secure Connections + MITM + Bonding (no silent Just Works downgrade)
    ble_hs_cfg.sm_sc = 1;
    ble_hs_cfg.sm_mitm = 1;
    ble_hs_cfg.sm_bonding = 1;
    ble_hs_cfg.sm_io_cap = BLE_SM_IO_CAP_DISP_YES_NO;

    ble_svc_gap_init();
    ble_svc_gatt_init();
    ble_svc_gap_device_name_set("Mochi-Body");
    if (ble_gatts_count_cfg(kGattServices) == 0 && ble_gatts_add_svcs(kGattServices) == 0) {
        g_wireless.ble_gatt_registered = true;
    }
    nimble_port_freertos_init(nimble_host_task);
    return ESP_OK;
}

}  // namespace mochi::wireless
