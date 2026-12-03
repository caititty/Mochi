# B5 ESP-IDF ESP32-S3 真目标固件编译与 Wokwi 仿真验证 · B5-IDF1 · 2026-11-30

**按用户授权在 `mochi-body/tools/` 内完成隔离版 ESP-IDF v5.4.5 与 Wokwi CLI v0.29.1 部署，复用现有 `firmware/body` C++17 策略核心并集成 `esp_brain_wss.hpp`（`esp-tls` + RFC 6455 + `cancel_ack` 屏障），完成真实 ESP32-S3 目标固件编译（`-Wall -Wextra -Werror` 零警告），并通过 Wokwi ESP32-S3 云端仿真完成 13/13 片上场景、Wi-Fi STA 联网、NimBLE GATT 注册与触摸交互验证。**

首次 Wokwi 实跑即捕获一处真实的 FreeRTOS 栈溢出（ESP-IDF 默认 `main` 任务栈 3584 B 在 Wi-Fi + NimBLE + C++17 校验下溢出）；将 `CONFIG_ESP_MAIN_TASK_STACK_SIZE` 调至 **8192 B** 后，集成 `esp-tls` + `esp_brain_wss.hpp` 复测实得剩余栈高水位 `3420 B`、剩余堆 `176,148 B`、看门狗零复位。

## 隔离工具链核验（见 [toolchain_environment.json](body_firmware_B5/toolchain_environment.json)）

- **ESP-IDF**：`ESP-IDF v5.4.5`（`tools/esp-idf/esp-idf-v5.4.5/`）
- **交叉编译器**：`xtensa-esp-elf-g++ (crosstool-NG esp-14.2.0_20260121) 14.2.0`
- **构建工具**：`cmake version 3.30.2` · `ninja 1.12.1`（隔离于 `tools/espressif/`）
- **Wokwi CLI**：`0.29.1 (0aa185144b92)`（`tools/wokwi/wokwi-cli`，SHA256 `94da96ee53af9225...`）

## ESP32-S3 目标固件编译产物与 Wokwi 实跑指标

| 指标 | 实测值 | 说明 |
|---|---|---|
| 应用镜像 `mochi_body_esp32s3.bin` | **1,092,656 字节** | 1.5 MB app 分区剩余约 36% |
| Wokwi 合并镜像 `mochi_body_esp32s3_merged.bin` | **1,158,192 字节** | 含 bootloader + 分区表 + app（0x0 偏移） |
| 标准版 4G/LTE 编译期防护 | `CONFIG_MOCHI_ENABLE_LTE_4G` **未启用** | `#error` + `NetworkManager(false, false)` 双重禁止 |
| NimBLE GATT（`body-mgmt/0.2-draft`） | **LE Secure Connections + MITM + Bonding** | 禁用 Legacy 配对；片上注册成功（`ble_gatt=1`） |
| Wi-Fi / mbedTLS / 看门狗 | **已启用** | Wokwi 关联 `Wokwi-GUEST` 获 IP `10.13.37.2`；5 秒 WDT 正常 |
| 目标端 BLE 分片 & 严格 cJSON 编解码测试 | **24/24 PASS** | 复用 ESP-IDF 原生 `cJSON.c`，拦截重复键/伪造鉴权/超长/错序/超时 |
| 目标端 Brain WSS 适配测试（`esp_brain_wss.hpp`） | **32/32 PASS** | `esp-tls` + RFC 6455 帧 + `hello` / `cancel_ack` 屏障 / `ControlGate` 拒绝 |
| Wokwi ESP32-S3 云端仿真实跑 | **`PASS`** | 实跑 **PASS**（见 [wokwi_run.log](body_firmware_B5/wokwi_run.log)，`I (5327) mochi_body_app: MOCHI_TARGET_RESULT: status=PASS passed=13 failed=0 elapsed_us=4357827 free_heap=176148 stack_hwm=3420 ble_gatt=1 wifi_sta=1`） |

## 工程入口与复现命令

- ESP-IDF 工程：[CMakeLists.txt](../firmware/esp32s3_app/CMakeLists.txt) · [sdkconfig.defaults](../firmware/esp32s3_app/sdkconfig.defaults) · [main.cpp](../firmware/esp32s3_app/main/main.cpp)
- 真实外设与无线/Brain 适配：[mochi_pins.hpp](../firmware/esp32s3_app/main/mochi_pins.hpp) · [esp_peripherals.hpp](../firmware/esp32s3_app/main/esp_peripherals.hpp) · [esp_wireless.hpp](../firmware/esp32s3_app/main/esp_wireless.hpp) · [ble_framing_codec.hpp](../firmware/esp32s3_app/main/ble_framing_codec.hpp) · [esp_brain_wss.hpp](../firmware/esp32s3_app/main/esp_brain_wss.hpp)
- Wokwi 仿真工程与实跑日志：[wokwi.toml](../firmware/wokwi/wokwi.toml) · [diagram.json](../firmware/wokwi/diagram.json) · [scenario.yaml](../firmware/wokwi/scenario.yaml) · [wokwi_run.log](body_firmware_B5/wokwi_run.log)

```sh
# 离线重编 ESP32-S3 目标镜像 + 运行目标 BLE/cJSON 编解码测试
.venv/bin/python scripts/build_and_check_esp32s3_B5.py

# 配置个人 WOKWI_CLI_TOKEN 重跑 Wokwi 云端仿真并刷新串口日志
WOKWI_CLI_TOKEN=<your-token> .venv/bin/python scripts/build_and_check_esp32s3_B5.py
```

## 显式边界与剩余未闭合项

- Wokwi ESP32-S3 does not emulate BLE radio or mobile LESC/MITM pairing; NimBLE GATT registration is verified on-target (ble_gatt=1) while mobile pairing/RF remain B7.
- Real I2S speaker/mic acoustics, MAX17048/NTC I2C calibration (hardware probe returns present=0 -> fail-safe BootNeutral in main loop), Wi-Fi/BLE RF coexistence throughput, and physical safety protection remain B7.
- Host-side Body x Brain 0.8.0 live WSS integration passed 8/8 (reports/B5_body_brain_joint_review.md) and ESP32-S3 target firmware now compiles esp_brain_wss.hpp (esp-tls + RFC 6455 + cancel_ack); real ESP32-S3 LAN WSS bench over Mac Wi-Fi (SNTP + ECDSA P-256 CA) remains B7 because Wokwi-GUEST cannot route to host LAN.
