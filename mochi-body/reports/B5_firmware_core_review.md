# B5 Body本地状态机、外设HAL与安全权威宿主机验证 · B5-FW1 · 2026-11-30

**在未安装 ESP-IDF / Wokwi 工具链的前提下，使用现有 `/usr/bin/clang++`（`-std=c++17 -Wall -Wextra -Werror`）完成了 Body 本地状态机（`BodyStateMachine`）与五类外设纯虚接口（`peripheral_hal.hpp`）的零警告编译与 26 项宿主机故障注入断言验证。**

## 已落实的 B4/PS1 联锁策略

- Unreviewed LocalLimits boot fail-safe refusal
- ControlGate auth/session/replay/expiry/range enforcement
- B4-TH1 thermal derating (52C core / 38C battery -> servo veto & volume/brightness cap)
- B4-TH1 low-battery sag protection (3.45V servo veto / 3.20V SafeShutdown)
- B4-TH1 F1 servo max_motion_ms automatic PWM cutoff
- PS1 UHOST3 branch fault -> FaultLatched (no remote clear; local reset only)
- V1 off-state charging lockout (ChargingLocked)
- Local TTP223 hold cancel preemption & offline Idle fallback
- Stale sensor timeout protection

## 新增源码与复现

- [peripheral_hal.hpp](../firmware/body/include/peripheral_hal.hpp)：ST7789 显示、TTP223 触摸、SG90 舵机、MAX98357A/INMP441 音频、MAX17048/TMP117/PS1 分支故障纯虚接口（零虚假成功 Stub）
- [body_state_machine.hpp](../firmware/body/include/body_state_machine.hpp)：组合既有 `ControlGate` 的本地安全状态机
- [body_state_machine_checks.cpp](../firmware/body/tests/body_state_machine_checks.cpp) · [checks.json](body_firmware_B5/checks.json)

```sh
.venv/bin/python scripts/test_body_firmware_B5.py
```

## 诚实保留的 B5 未完成项

- Actual ESP-IDF target compilation (ESP32-S3-N16R8) awaits user authorization to install ESP-IDF.
- Concrete ST7789/TTP223/SG90/MAX98357A/INMP441/MAX17048/TMP117 ESP-IDF drivers remain to be implemented against peripheral_hal.hpp.
- Wokwi project & simulation log (BODY-010) await user authorization to install wokwi-cli.
- Real BLE LESC/SRP pairing & WSS mutual TLS deployment against live Brain await Brain deployment parameters.
