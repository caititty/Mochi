<div align="center">

# Mochi 麻薯 — 开源桌面 AI 情感陪伴机器人

**Open-Source Desktop AI Companion Robot (ESP32-S3 + 2.4" Animated Eyes + Voice AI + 2-Layer Modular PCB + 3D CAD)**

[![License: MIT](https://img.shields.io/badge/License-MIT-purple.svg)](LICENSE)
[![MCU: ESP32-S3](https://img.shields.io/badge/MCU-ESP32--S3--N16R8-blue.svg)](mochi-body/firmware/esp32s3_app)
[![PCB: KiCad 0 DRC](https://img.shields.io/badge/Carrier%20PCB%20V1-KiCad%20DRC%200%2F0%2F0-brightgreen.svg)](mochi-body/output/electronics/carrier_pcb_V1)

<img src="references/01_Original_Multiangle.png" width="760" alt="Mochi Concept Design"/>

</div>

---

## 项目简介

**Mochi（麻薯）** 是一款开源的桌面情感陪伴小机器人，采用 **大脑（`mochi-brain`）与身体（`mochi-body`）解耦架构**：

- **灵动表情渲染**：ESP32-S3-N16R8 驱动 2.4 寸 320×240 IPS 屏，抗锯齿宝石紫渐变大眼睛、自然眨眼、眼神扫视、摸头开心、摸肚子痒痒、摇晃晕眩、倾听/思考/说话动态口型。
- **实时中文语音互动**：板载 `INMP441` I2S 麦克风 + `MAX98357` 3W I2S 功放，配合 Mac/主机侧离线 Metal GPU `whisper.cpp` 语音识别、`mochi-brain` 情感对话大脑与带情绪语调的神经语音合成（TTS）。
- **多模态触觉与姿态感知**：双路 `TTP223` 电容触摸（摸头 / 摸肚子）、`MPU6050` 六轴 IMU（摇晃晕眩 / 翻转惊讶 / 拿起唤醒）与 `MG90S` 金属齿小尾巴舵机。
- **新手友好 2 层模块化底板（V1.0）**：`80 × 64 × 1.6 mm` 全直插 2.54 mm 大焊盘（无需 SMT 贴片），自带 1.5A 自恢复保险丝 + 总电源开关 + `22.86 / 25.40 mm` 双排距防呆兼容孔位 + V2.0 激光避障/轮子底座扩展口，**KiCad 10.0.8 原生 DRC 实测 0 错误 / 0 警告 / 0 未连接**。

---

## 硬件架构与核心预览

### 1. 实件 3D 整机装配（零碰撞单源建模）

<img src="mochi-body/output/mochi_real_parts_consistent_6views.png" width="840" alt="Mochi Real Parts 6-View CAD"/>

> 离线交互式 360° 装配体查看器（支持旋转 / 爆炸 / 剖切）：打开 [`mochi-body/output/MOCHI_REAL_PARTS_3D_VIEWER.html`](mochi-body/output/MOCHI_REAL_PARTS_3D_VIEWER.html)

### 2. 2 层模块化插接底板 V1.0（嘉立创直接打样）

<img src="mochi-body/output/electronics/carrier_pcb_V1/mochi_carrier_pcb_V1_preview.png" width="840" alt="Mochi Carrier PCB V1 Preview"/>

- **嘉立创 Gerber 生产压缩包（直接上传下单）**：[`jlcpcb_gerber_Mochi_Carrier_V1_2L_80x64mm.zip`](mochi-body/output/electronics/carrier_pcb_V1/jlcpcb_gerber_Mochi_Carrier_V1_2L_80x64mm.zip)
- **KiCad 源码 & 3D STEP**：[`mochi_carrier_pcb_V1.kicad_pcb`](mochi-body/electronics/kicad_carrier_pcb_V1/mochi_carrier_pcb_V1.kicad_pcb) · [`mochi_carrier_pcb_V1_80x64mm.step`](mochi-body/output/electronics/carrier_pcb_V1/mochi_carrier_pcb_V1_80x64mm.step)
- **直插 BOM 与焊接评审页**：[`Mochi_Carrier_V1_BOM.csv`](mochi-body/output/electronics/carrier_pcb_V1/Mochi_Carrier_V1_BOM.csv) · [`MOCHI_CARRIER_PCB_V1_REVIEW.html`](mochi-body/output/MOCHI_CARRIER_PCB_V1_REVIEW.html)
- **KiCad 10.0.8 原生 DRC 报告**：[`carrier_v1_drc.json`](mochi-body/output/electronics/carrier_pcb_V1/carrier_v1_drc.json)（`0 errors / 0 warnings / 0 unconnected`）

---

## 仓库目录结构

| 目录 | 职责 | 入口文档 |
|---|---|---|
| [`mochi-brain/`](mochi-brain) | AI 情感大脑、记忆/RAG、语音会话协议与评测服务 | [Brain 说明](mochi-brain/README.md) |
| [`mochi-body/`](mochi-body) | 身体 3D CAD、2 层插接底板 PCB、ESP32-S3 实机固件、Mac 语音桥接及验证脚本 | [Body 说明](mochi-body/README.md) · [阶段进度](mochi-body/reports/phase_status.md) |
| [`references/`](references) | 原始 Mochi 外观概念图与结构参考基准 | [设计说明](references/README_设计说明.txt) |

> Brain 与 Body 通过明确版本的通信契约解耦对接：Body 负责本地硬件与安全权威，Brain 只下发受约束的行为意图；两边拥有各自独立的环境、配置与测试。

---

## 快速复刻指南（¥160 级桌面硬件套件）

### 核心硬件清单（实机已跑通）

| 模块 | 规格 | 引脚（ESP32-S3-N16R8） |
|---|---|---|
| 主控 | ESP32-S3-N16R8（44-Pin DevKitC-1，16MB Flash + 8MB PSRAM） | 兼容 22.86 / 25.40 mm 排距 |
| 屏幕 | 2.4 寸 SPI ILI9341（320×240 红板） | `CS=10, MOSI=11, SCK=12, DC=13, RST=14, BL=21` |
| 麦克风 | INMP441 I2S 数字麦（L/R 接地左声道） | `SCK=15, WS=16, SD=17` |
| 功放 & 喇叭 | MAX98357A I2S 功放 + 2831 4Ω 3W 腔体喇叭 | `BCLK=18, LRC=38, DIN=39` |
| 触摸传感器 | 2× TTP223 电容触摸（摸头 / 摸肚子） | `HEAD=4, BELLY=40` |
| 姿态传感器 | GY-521 MPU6050 6 轴 IMU | `SDA=1, SCL=2` |
| 动作执行器 | MG90S 180° 金属齿小尾巴舵机 + 2× 470µF 10V 电容 | `TAIL_PWM=5`（V2.0 预留 `SERVO2=6`） |

详细面包板接线与避坑说明请看：[`mochi-body/docs/MOCHI_DESKTOP_KIT_WIRING_GUIDE.md`](mochi-body/docs/MOCHI_DESKTOP_KIT_WIRING_GUIDE.md)

### 编译刷写固件 & 启动语音对话

```bash
# 1. 编译并烧录 ESP32-S3 桌面实机固件（需先安装 ESP-IDF v5.4+）
cd mochi-body
./scripts/flash_desktop_kit.sh /dev/cu.usbmodemXXXX

# 2. 启动 Brain 服务端（先按 mochi-brain/.env.example 配置你自己的 API Key）
# 详见 mochi-brain/README.md

# 3. 启动 USB 实时语音对话桥接（本地 Whisper ASR + Brain LLM + 情感 TTS）
./scripts/talk_to_mochi.sh
```

---

## 当前工程进度与诚实声明

- **已完成并在桌面实机验证**：ESP32-S3 动画大眼睛、双路触摸交互、MPU6050 姿态感应、INMP441 录音 + Whisper 离线中文识别 + Brain 实时对话 + MAX98357 流式语音播报、2 层模块化插接底板 V1.0（KiCad 原生 DRC 0/0/0）。
- **持续推进中**：适配 80×64 mm V1.0 底板的量产级 3D 打印分体外壳（前壳/后壳/尾巴/底座）、锂电池充放电与整机热安全实测验证。正式量产安全签核状态见 [`mochi-body/reports/phase_status.md`](mochi-body/reports/phase_status.md)。

---

## 开源协议

本项目基于 [MIT License](LICENSE) 开源，欢迎 Star、Fork、提 Issue 与二次创作！
