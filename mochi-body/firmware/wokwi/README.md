# Mochi Body Wokwi ESP32-S3 仿真工程

本目录提供与 [esp32s3_app](../esp32s3_app/) 真实编译镜像直接绑定的 Wokwi 仿真工程（[wokwi.toml](wokwi.toml)、[diagram.json](diagram.json)、[scenario.yaml](scenario.yaml)）。

## 仿真外设与引脚映射

| 外设 | Wokwi 元件 | ESP32-S3 引脚 | 说明 |
|---|---|---|---|
| 2.4" 彩色面罩屏 | `wokwi-ili9341` | CS=`10`, MOSI=`11`, SCK=`12`, D/C=`13`, RST=`14`, BL=`21` | SPI 20 MHz + LEDC 背光 PWM；绘制奶油团子紫眼/表情状态 |
| 尾巴微舵机 | `wokwi-servo` | PWM=`5` | 真实 ESP-IDF 50 Hz LEDC；超时/故障时调用 `ledc_stop()` 硬拉低 |
| 触摸按键（DFR0030） | `wokwi-pushbutton` | IN=`4` | 高电平触发；长按 ≥600 ms 本地取消动作与语音 |
| PS2 舵机分支故障 | `wokwi-slide-switch` | IN=`8` (`SRV_FLT_N`) | 低电平触发 `FaultLatched`，远程命令不可清除 |
| 充电锁定检测 | `wokwi-slide-switch` | IN=`9` (`CHG_PRESENT_N`) | 低电平触发 `ChargingLocked`，拒绝远程动作 |
| 2.4 GHz Wi-Fi | `Wokwi-GUEST` | 内置 Wi-Fi STA | 仅验证 STA 关联与 `NetworkManager` 策略；标准版 LTE 编译期禁用 |

## 明确未覆盖（Mock / 物理限制）

1. **BLE 射频与手机配对**：Wokwi 官方 ESP32-S3 外设表未实现 Bluetooth 射频，NimBLE GATT 服务已真实编译进固件，但手机端 LESC/MITM/绑定与射频吞吐仍保留至 B7 实机测试。
2. **MAX17048 / NTC / TMP390 真实硬件传感与 I2S 音频**：Wokwi 缺少真实锂电池电量计与功放声学模型；主循环在未探测到真实 I2C 器件时保持 `valid=false`（安全停机），启动阶段通过编译期受控测试夹具（`CONFIG_MOCHI_WOKWI_SIM_HARNESS`）注入电热/跌落/故障情景。
3. **4G/LTE 支路**：标准版保持 `CONFIG_MOCHI_ENABLE_LTE_4G=n`，不装配、不启用。

## 运行命令

需要先在 [Wokwi CI Dashboard](https://wokwi.com/dashboard/ci) 获取免费个人 `WOKWI_CLI_TOKEN` 后执行：

```sh
cd mochi-body
WOKWI_CLI_TOKEN=<your-token> tools/wokwi/wokwi-cli firmware/wokwi --timeout 45000 --scenario scenario.yaml --serial-log-file reports/body_firmware_B5/wokwi_run.log
```
