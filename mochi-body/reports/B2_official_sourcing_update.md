# B2 大厂官方手册与开源 PCB 资料归档核验 · B2-SRC1 · 2026-11-30

**直接从 TI、Vishay、Bourns 与 Adafruit 官方站点/GitHub 归档 7 份一手原厂手册与 Eagle `.brd` 源文件（全部落盘并校验 SHA256），在不依赖电商二手参数的前提下，收拢 PS2 电源最后三项核心器件选型及三块关键模块的精确 PCB 尺寸与孔位，同时如实记录 5000 mAh 软包电池为何仍需定向原厂询价单。**

## 一、PS2 电源遗留器件闭环候选（原厂 PDF 已归档）

| 遗留缺口 | 原厂选型候选 | 一手手册实测关键参数 | 结论 |
|---|---|---|---|
| `TLV70433` 4.48 V/35 °C 压差不足 | **TI `TPS7B8133QDGNRQ1`**（[ti_tps7b81_q1.pdf](../research/b2_sourcing/sources/ti_tps7b81_q1.pdf)） | `VIN 3–40 V`（45 V 瞬态）、150 mA、Iq `2.7 µA`、`VOUT=3.3 V @ 150 mA / -40..150 °C` **最大压差 650 mV** | 4.48 V 跌落下仍有 **+530 mV 裕量**，全面替代 `TLV704` |
| `VBUS_TVS` 具体料号 | **Vishay `SMBJ12A`**（[vishay_smbj.pdf](../research/b2_sourcing/sources/vishay_smbj.pdf)） / 备选 **TI `TVS1400DRV`**（[ti_tvs1400.pdf](../research/b2_sourcing/sources/ti_tvs1400.pdf)） | `SMBJ12A`：12 V 截止、VBR 13.3–14.7 V、**最大钳位 19.9 V @ 30.2 A**；`TVS1400`：14 V 截止、**平坦钳位 ≤ 18.8 V** | 两者均严守 `TPS259470`（23 V）与 `TPS7B81`（40 V）耐压下 |
| 20 V 持续滥用熔断保护 | **Bourns `SF-1206F300-2`**（[bourns_sf1206f.pdf](../research/b2_sourcing/sources/bourns_sf1206f.pdf)） | 1206 快断、3.0 A / 32 VDC / 50 A 分断、典型内阻 `23.25 mΩ`、`I²t = 0.501 A²s` | 2 A 充电仅压降 **46.5 mV / 0.093 W**；20 V 滥用配合 TVS 迅速熔断 |

## 二、开源模块原厂 `.brd` 精确尺寸与孔位（XML 直接解析）

| BOM 项 | 模块 | 原厂 `.brd` 实测板框 | 安装孔坐标（mm） | 说明 |
|---|---|---|---|---|
| **E03 替代候选** | **Adafruit `#3421`**（`SPH0645LM4H` I2S 麦） | **16.51 × 12.7 mm** | 2×Ø2.5 mm：`(3.556, 10.16)`、`(14.986, 10.16)` | 在产开源，可替代 NRND 且无原厂板的 `INMP441` |
| **E04** | **Adafruit `#3006`**（`MAX98357A` 功放） | **17.78 × 19.05 mm** | 2×Ø2.5 mm：`(2.54, 16.51)`、`(15.24, 16.51)` | 2024 预焊端子版总高需按端子型号叠加复核 |
| **E10** | **Adafruit `#5580`**（`MAX17048` 电量计） | **25.4 × 20.32 mm** | 4×Ø2.5 mm：`(2.54/22.86, 2.54/17.78)` | 完整 4 孔与原厂开源文件一致 |

- 同时确认官网一手公开参数：**DFRobot `DFR0030`** 为 `22 × 30 mm`、双 `Ø3 mm` 孔（5 mm 倍数孔距）；**EastRising `ER-TFTM024IPS-3`** 为 `56.00 × 72.70 mm`（`ST7789`，3.3 V，4-wire SPI 无触摸可选）；**Waveshare `ESP32-S3-DEV-KIT-N16R8`** 与官方 DevKitC-1 排针封装一致。

## 三、5000 mAh 电池官网普查结论（诚实保留的外部门槛）

- 已横查 **LiPol、Jauch、EEMB、DigiKey、Mouser、Adafruit** 官方目录：消费级 5000 mAh 1S 软包电池（如 `LP954896`）带完整 **NTC R-T 表 + B 值公差 + PCM 勘误** 的正式规格书均不直接在公开零售页放出，而是按实际订货批次/询价单（RFQ）签发。
- 工业级认证标准包（如德国 **RRC Power Solutions `RRC1130`**，`83.95×61.23×6.73 mm`，IEC62133/UL2054，内置 I2C 电量计）资料完整，但容量为 **3810 mAh** 且为 **3.8 V / 4.35 V 高压体系**，未擅自替代原 5000 mAh / 4.2 V 方案，仅作备选记录。
- **结论**：若维持 5000 mAh 软包 `LP954896`，仍需在淘宝/1688/厂家下单打样前直接向卖家索要 **同批次规格书（含 NTC R-T 表与 PCM 恢复电压确认）**；淘宝因登录与反爬验证码限制，未做自动化抓取。

## 归档清单与校验

- 原始下载 SHA256 清单：[download_manifest.json](../research/b2_sourcing/download_manifest.json)
- 原厂 `.brd` 孔位解析：[pcb_geometry_audit.json](../research/b2_sourcing/pcb_geometry_audit.json)
- 量化核验记录：[sourcing_verification.json](b2_sourcing/sourcing_verification.json)
