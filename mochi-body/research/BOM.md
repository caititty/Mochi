# Mochi B2-PS1 统一 BOM 与来源

汇总日期：2026-11-30；每项核对日期见JSON。只有本轮实际重核项目更新日期，其余保留原记录。这是调研 BOM，未冻结为采购清单。空价格、未定数量和未确定型号保持空值，不汇总虚假整机成本。

## 状态含义

CANDIDATE：真实产品候选，尚未完成整机适配。MODULE_NOT_SELECTED：芯片资料不代表模块资料。ALLOCATION：CAD空间预算。BLOCKED：不满足一项已明确要求。

| ID | 标准版/4G虚拟评估数量 | 项目/候选型号 | 状态 | 已核对 | 待核对 | 采购/询价入口 | 来源 |
|---|---:|---|---|---|---|---|---|
| E01 | 1 / 1 | 主控开发板 / Waveshare ESP32-S3-DEV-KIT-N16R8 / SKU28409 | CANDIDATE_REVISION_TO_MATCH | 原厂2026-01-10族板图：PCB63.3×25.4×1.6mm；4×Ø2孔，孔距59.7×21.8mm；族STEP含排针约25.421×63.600×13.350mm | N16R8 SKU与族STEP装配修订匹配、插头外形/供电回灌和3.3V稳压热评估；族模型不能作为每个订货变体的确认 | [厂家入口](https://www.waveshare.com/product/mcu-tools/esp32-s3-dev-kit-n8r8.htm) | S01, S02, B203, B204 |
| E02 | 1 / 1 | 2.4 英寸 IPS 彩屏 / EastRising ER-TFTM024IPS-3 | CANDIDATE_OPTIONS_OPEN | ST7789，240×320；PCB56×72.70；AA36.72×48.96 mm；IDD85/100mA typ/max（手册条件） | 确认无触摸、3.3V、4-wire SPI 的准确订货选项与插接方案；孔细节和层叠厚度未冻结 | [厂家入口](https://www.buydisplay.com/chinese/2-4-inch-ips-tft-lcd-display-module-240x320-optl-touch-screen) | S03 |
| E03 | 1 / 1 | I2S 麦克风模块 / INMP441 IC; breakout TBD | MODULE_NOT_SELECTED | 芯片4.72×3.76×1mm；3.3V正常2.2mA典型/2.5mA最大；底部声孔 | 实际模块厂商、PCB尺寸、接口/孔位、声学通道；TDK 产品页标注 NRND | [厂家入口](https://product.tdk.com/en/search/sw_piezo/mic/mems-mic/info?part_no=INMP441) | S04 |
| E04 | 1 / 1 | I2S 功放模块 / Adafruit MAX98357A #3006 | CANDIDATE_REVISION_UNMATCHED | 原厂Eagle单声道板框17.78×19.05mm，无安装通孔；原厂STEP包络17.78×19.05×2.5701mm | 商品页19.4×17.8mm及2024预焊端子与已归档开源模型不完全一致；禁止将旧STEP高度用于当前端子版；功耗/声学/EMI仍待测 | [厂家入口](https://www.adafruit.com/product/3006) | S05, S14, B205, B207 |
| E05 | 1 / 1 | 28mm 扬声器 / Same Sky CMS-28588N-L152 | CANDIDATE | 直径28±0.2mm，厚5.5±0.2mm，8Ω，额定2W | 精确引线/接头后缀、声腔、声压/失真与毛绒衰减；选定 L152 不代表其他接头版本 | [厂家入口](https://www.sameskydevices.com/product/audio/speakers/miniature-(10-mm~40-mm)/cms-28588n-l152) | S06 |
| E06 | 1 / 1 | 尾巴舵机 / TowerPro SG90 Analog | CANDIDATE | 本体23×12.2×29mm，4.8V，9g，1.8kgf·cm@4.8V | 堵转/峰值电流、5V容差、真实行程、轴/舵盘/耳片/孔位；本轮±25°是机构假设 | [厂家入口](https://towerpro.com.tw/product/sg90-analog/) | S07 |
| E07 | 1 / 1 | 5000mAh 保护锂电池组（必须 PCM+NTC） / LiPol LP954896, drawing FD_2532_70 index3; procurement revision TBD | PCM_NTC_DOCUMENTED_CONDITIONAL | PDF明确1S/3.7V/5000mAh最小、PCM、10kΩ±1%/B3380 NTC；本体96±1×48±0.5×9.5±0.3mm；持续放电3A | 网页/图纸线规和充电电流不一致；NTC B容差/R-T表、PCM恢复电压疑点、脉冲能力、膨胀/老化外形、接头及批次需厂家闭合；不沿用旧DNK尺寸；NTC内部参考节点与B值测温区间未明确 | [厂家入口](https://www.lipoly-battery.com/lipoly-battery-lp954896-3-7v-5000mah-18-5wh-with-pcm-10k-ntc/) | B201, B202 |
| E08 | 1 / 1 | USB-C 开关型充电管理模块 / BQ25895RTWR + independent input/path/CE gate drivers; IP1 integrated reference | INTEGRATED_REFERENCE_CHARGE_AUTH_DNP_NOT_RELEASED | IP1将B2.4主电源、CM1检测及CS1锁存合图；加入记忆请求、轨资格、阶段超时、健康聚合和实际三路门驱动；RIP1充电授权及R39运行授权保持DNP | 非产品定稿；79IC参考架构的面积/成本/静态功耗未闭合；公共故障、实际限流瞬态、BQ/NTC行为、电池版本及电气时序待专业与实物验证 | [厂家入口](https://www.ti.com/product/BQ25895) | B209, B211, B224, B232 |
| E09 | 1 / 1 | 5V 升压模块 / Pololu U3V70F5 #2891 | CANDIDATE_GEOMETRY_CROSS_CHECKED_REVISION_OPEN | 原厂PDF/DXF/STEP交叉核对：PCB40.64×15.24×1.5748mm；2×Ø2.1844安装孔，中心(2.159,13.081)/(38.481,2.159)mm；另4电源孔+9排针孔；孔位置±0.1mm、板边±0.3mm；族STEP总高5.4848mm含电位器 | 族STEP包含调节电位器，与固定输出F5标称4.6mm需匹配；排针/插头/线材、使能高阈值、SG90电压匹配、低压峰值及毛绒环境热降额未闭合；原P0.2装配未更新 | [厂家入口](https://www.pololu.com/product/2891) | S09, B234, BC01, BC02, BC03 |
| E10 | 1 / 1 | 电量监测（不是保护板） / Adafruit MAX17048 #5580 | CANDIDATE_OPTIONAL | 原厂Eagle PCB25.40×20.32mm；2×Ø2.54孔，中心(2.54,17.78)/(22.86,17.78)；STEP高度6.37mm | 商品页25.7×20.3×7.2mm与开源文件修订/公差待匹配；JST-PH回路额定值不能由PCM3A阈值推定；不可未经核算让全部功率经过检测板 | [厂家入口](https://www.adafruit.com/product/5580) | S10, B206, B208 |
| E11 | 1 / 1 | 头部触摸传感器 / DFRobot DFR0030 / TTP223-BA6 candidate | MODULE_IDENTIFIED_MECHANICS_OPEN | 厂家原理图确认TTP223-BA6；板框22×30mm，3.3–5V数字输出 | 准确孔位、接口高度、板修订/LED电流及隔毛绒触摸仍待核验；比原16×12mm预算大，B3需重新布局 | [厂家入口](https://www.dfrobot.com/product-78.html/) | S12, B221, B223 |
| E12 | 1 / 1 | 底面 USB-C 充电入口 / GCT USB4105-GF-A / TUSB320LAIRWBR candidate; daughterboard TBD | PIN_NETWORK_CANDIDATE_ENTRY_NOT_FROZEN | USB4105-GF-A/TUSB320LAIRWBR候选；增加TPD2E2U06DCKR并联CC ESD候选，同一CC直流网络 | CC只作并联保护候选，未验证端口ESD/持续故障；VBUS TVS与熔断/限流协调、屏蔽与源资格未闭合 | [厂家入口](https://gct.co/connector/usb4105) | B220, B211, B238 |
| E13 | 1 / 1 | 电源开关、负载隔离及保险/限流 / TPS259470LRPWR + SN74LVC1G74DCUR + TLV7044PWR + TPS3808G30DBVR + LVC gates candidates | SUPERVISED_LOOPS_CONDITIONAL_NOT_RELEASED | B2.3b电阻编码开关、窗口及恢复资格候选；16类指定线缆/整板失电/温度报警场景在条件模型中撤销运行，48次恢复场景不自动重启；R39 DNP | 半导体卡正常/单芯片掉电、阻性桥接、触点/编码电阻故障、低压电平/实际时序仍未闭合；ERC0错4警告不是安全结论 | [厂家入口](https://www.ti.com/product/TPS25947/part-details/TPS259470LRPWR) | B212, B225, B226, B227, B229, B231, B237, B240 |
| E14 | 1 / 1 | 电池 NTC 与独立硬件温控链 / Matched pack NTC + TMP390A2DRLR remote-board energized-loop candidates | REMOTE_LOOP_STATIC_MODEL_CANDIDATE | 包内NTC仍独立接充电TS；额外两路温控各用欠压监控+逻辑门+NPN形成有源终端；指定模块外部断线/失电在声明假设下离开窗口 | TMP390单独失电但辅助电路仍供电、输出开路/卡正常、NPN短路可能伪装正常；动态证明测试未实现；测点热偏差与远端自热/尺寸未冻结 | 未选型，暂无链接 | B201, B209, B213, B225, B229, B237, B240 |
| E15 | 1 / 1 | 线束、接头、应力释放与退耦器件 / TBD | NOT_SELECTED | B2.3b定义8条诊断导体契约：开关2线、包表面温控板3线、机芯温控板3线；不含原电池NTC/其他负载线束 | 导体/连接器/开关准确MPN、额定值、布局/应力与替代回流未知；0.01/1/10Ω是压力假设，不能当成线缆规格 | 未选型，暂无链接 |  |
| M01 | 9 / 9 | 骨架、电池仓/盖、屏幕框、舵机座、扬声器压环、黑面罩框 / Mochi P0.1 custom CAD | CONCEPT_PRINT_FILES_ONLY | CAD 参数可编辑并生成STL；几何有效性检查另见报告 | 材料阻燃/蠕变、打印方向、强度、公差、螺纹/锁固、锐边及电池防压未验证；部分固定结构未完成 | 未选型，暂无链接 |  |
| M02 | 1 / 1 | 毛绒套、填充、蝴蝶结、可拆闭合结构 / custom, match references 01/02 | MATERIAL_NOT_SELECTED | 奶油白身体、焦糖垂耳、薄荷绿蝴蝶结、黑面罩紫眼睛；不改风格 | 纸样、绒长/密度、填充厚度、导热/透气、可洗脱机芯结构；8/12/16mm仅敏感性情景 | 未选型，暂无链接 |  |
| M03 | 1 / 1 | 防毛绒进出气网、导流件、声学密封、缓冲件 / TBD | NOT_SELECTED | 低进高排是设计要求，不等于通风有效 | 透气率、堵塞后热阻、填充是否贯通、声学损耗、导热与老化 | 未选型，暂无链接 |  |
| M04 | 待定 / 待定 | M2级固定件/嵌件/电池软垫 / TBD | QUANTITY_AND_LENGTH_NOT_RELEASED | 底盖暂用2.4mm设计通孔 | 长度、材料、安装扭矩、柱厚、工具路径；禁止螺钉进入电池软包；本轮未发布可采购数量 | 未选型，暂无链接 |  |
| E16 | 1 / 1 | 机芯温度传感器 / TMP117 WSON telemetry sensor candidate; board TBD | IC_IDENTIFIED_BOARD_RESERVATION | 原厂WSON本体2×2mm；-20～50℃芯片温度准确度±0.1℃，1Hz典型3.5µA | 6×6×2mm仍为自定义板预算；整机测温误差包含贴附/温差/滞后，不等于IC准确度；电池测点及总线/关机隔离待设计 | [厂家入口](https://www.ti.com/product/TMP117) | B222 |
| X01 | 0 / 1 | LTE Cat.1 bis模块 / Quectel EC200U family; regional SKU TBD | RESERVATION_ONLY_NOT_PURCHASE_RELEASE | 裸件28×31×2.4mm；VBAT3.3–4.3V；UART1.8V | 地区/运营商/频段、LTE-only或GSM版本、AT/PPP固件、实际功耗与认证未冻结 | [厂家入口](https://www.quectel.com/product/lte-ec200u-series/) | W01, W02 |
| X02 | 0 / 1 | 4G自定义载板 / Mochi carrier space budget, not an existing board | RESERVATION_ONLY_NOT_PURCHASE_RELEASE | 45×44×1.6mm预算；项目自定4个2.4mm通孔 | 完整PCB/原理图、SI/PI/EMI、可制造性、板厚及完整最大装配未定 | 未选型，暂无链接 | W02 |
| X03 | 0 / 1 | Nano SIM卡座 / TBD | RESERVATION_ONLY_NOT_PURCHASE_RELEASE | 15×17×2.5mm空间预算；SIM接EC200U USIM接口 | 真实卡座型号、触点/卡检测、弹出机构、插拔公差、ESD与卡运动路线 | 未选型，暂无链接 | W02 |
| X04 | 0 / 1 | LTE FPC天线 / TBD | RESERVATION_ONLY_NOT_PURCHASE_RELEASE | 仅预留55×18×0.5mm辐射体预算 | 覆盖频段/地平面/贴附/人体/毛绒影响与真实厂商净空、匹配、TRP/TIS均未核实；预算不是已选天线 | 未选型，暂无链接 |  |
| X05 | 0 / 1 | 独立3.8V电源与负载开关 / Buck-boost + switch/current/temperature inhibit TBD | RESERVATION_ONLY_NOT_PURCHASE_RELEASE | 独立可关闭；LTE-only供电能力至少2A，GSM版本至少3A | 具体IC/磁件/去耦、低电压输入、瞬态、限流、硬件关断与热布局；不引用额定值作持续能力承诺 | 未选型，暂无链接 | W02 |
| X06 | 0 / 1 | UART电平转换及控制 / 1.8↔3.3V translators, open-drain controls TBD | RESERVATION_ONLY_NOT_PURCHASE_RELEASE | TX/RX/RTS/CTS/DTR/RI/STATUS、PWRKEY/RESET接口预留 | Ioff/OE/反向供电、1.8V参考上电时序、真实GPIO与逻辑接头未选 | 未选型，暂无链接 | W02 |
| X07 | 0 / 1 | SIM/RF接口与保护 / SIM ESD, 50-ohm RF matching/connector TBD | RESERVATION_ONLY_NOT_PURCHASE_RELEASE | 按模块硬件手册预留保护和射频链路 | 器件、PCB堆叠/阻抗、RF连接器型号与损耗未定 | 未选型，暂无链接 | W02 |
| X08 | 0 / 1 | LTE同轴线及天线固定 / TBD | RESERVATION_ONLY_NOT_PURCHASE_RELEASE | 初始左侧路由与麦克风/功放/触摸部件冲突；另建右前路由预算复核 | 弯曲半径、线长、连接器高度、应力释放与隔离距离需真实天线资料 | 未选型，暂无链接 |  |
| X09 | 0 / 1 | 可断开扩展服务线束 / Logic/power harness TBD | RESERVATION_ONLY_NOT_PURCHASE_RELEASE | UART与控制分组；电源与逻辑线束分开预留 | 接头型号/电流/极性/工具路径/盲插防错未冻结 | 未选型，暂无链接 |  |
| X10 | 0 / 1 | 载板支架及固定件 / Mochi P0.2 LTE bracket concept | RESERVATION_ONLY_NOT_PURCHASE_RELEASE | 支架CAD/STL及四孔方案已生成 | 与主骨架连接、螺钉长度/插入深度、强度与装配扭矩未发布 | 未选型，暂无链接 |  |
| E17 | 1 / 1 | 电池表面温度遥测组件（不替代包内NTC） / TMP117 WSON candidate; custom sensor board TBD | IC_CANDIDATE_BOARD_AND_ATTACHMENT_OPEN | 独立温度测量候选；用不同I2C地址与机芯测点区分，避免直接加载充电TS网络 | 实际PCB/固定位置/热滞后/开短路与失联检测/断电回灌待设计；尚未加入P0.2装配，不能以IC精度当整包温度精度 | [厂家入口](https://www.ti.com/product/TMP117) | B222 |
| E18 | 1 / 1 | 关机充电资格与电压检测前端（候选电路分组，非现成模块） / 4x TI TLV6700DDCR + TPS3808G30DBVR; passive MPNs/PCB TBD | CM1_INTEGRATED_IN_IP1_REFERENCE_NOT_RELEASED | 独立7页KiCad子电路，5个IC、21个阻值候选和5个电容候选，另1个逻辑边界符号；检测VBUS_RAW/VBUS_PROTECTED/CHG_IN及CC/USB控制电源；固定资格延时180/300/420ms min/typ/max | CM1已合入IP1参考图，接口扇出使上拉改10k；13组伪正常观察反例、器件/线束故障、精确无源MPN、布局及实测电热继续开放 | [厂家入口](https://www.ti.com/product/TLV6700/part-details/TLV6700DDCR) | BM01, B225, B211 |
| E19 | 1 / 1 | 本地确认恢复的充电会话锁存（候选电路分组，非现成模块） / TLV6700DDCR x2; TPS3808G30DBVR x3; SN74LVC1G74DCUR; LVC2G08 x3 / 2G32 / 2G14 / 2G00; passive MPNs/PCB TBD | CS1_INTEGRATED_IN_IP1_REFERENCE_NOT_RELEASED | 43个候选/逻辑边界实例、12IC、独立7页原理图；低压/请求撤销资格后需现有本地开关OFF→ON；异常恢复或电源恢复本身不重新授权（理想器件图模型范围） | 已合入IP1、健康与阶段节点已有门电路来源；特定健康线卡高反例有旁路处理，公共健康/传感故障、异步竞争、精确无源MPN、PCB/电热及恢复策略定稿仍开放 | [厂家入口](https://www.ti.com/product/SN74LVC1G74/part-details/SN74LVC1G74DCUR) | BM01, B225, B226, B229, B230, B231, B235 |
| E20 | 1 / 1 | IP1新增阶段时序与健康逻辑（验证参考分组，非现成模块） / UIP1-UIP30: LVC gates/phase DFFs/TPS3808 qualification and timeout candidates; does not duplicate E08/E18/E19 source parts | REFERENCE_IMPLEMENTATION_SIZE_COST_OPEN | 新增30IC及对应CIP/RIP候选；完整参考合图302实例/79IC，原先JCM/JCS逻辑边界已移除；输入/通路/CE请求独立记忆；固定最低1.5A Rp预算候选 | 79IC参考不等于产品选型；330nF延时及电源建立条件为敏感性假设，真实Ceff/时序/热待验证；实际PCB、成本、紧凑控制替代、精确MPN及封装未定 | [厂家入口](https://www.ti.com/product/TPS3808) | B225, B226, B229, B230, B231, B235, B224 |
| E21 | 0 / 0 | RC1独立USB优先控制供电评估（未接入标准版） / TPS2116DRLR + LTC2937IUHE#PBF + split TLV704/TPS2553 aux + TCA9406 I2C + 3x TPS2553 host branches (PS1 bench); passive/connector MPNs TBD | RC1_SUPPLY_IN_CB1_UNPOWERED_BENCH_NOT_PRODUCT_RELEASED | PS1在CSQ1(50IC)上拆分独立辅助供电(U5专供CC<20mA；UAUX1 TLV704+UAUX2 TPS2553 RILIM=210kΩ将控制域浪涌硬钳位至110-150mA，两路启动超150mA均降至0/135)、新增TCA9406(VCCA=3.3V<=VCCB=5.0V，关机高阻Ioff<=2uA)及3路TPS2553主机分支(MCU 1.2-1.375A/音频0.475-0.565A/舵机0.475-0.565A)；总计56IC/32页，MAIN_5V两项ERC警告合法消除（ERC 1错/2警告）；R39/RIP1/RRC4/RRC5均DNP，标准版装配数量仍为0 | PS1为独立收敛分支，当前主电源仍为IP1；TLV704在4.48V/35℃/150mA压差与毛绒温升、VBUS TVS、机壳屏蔽(CHASSIS_TBD)、LTC2937烧录工装、LP954896电池恢复许可及三路同时满载电池电流预算仍待闭合 | [厂家入口](https://www.ti.com/product/TPS2116/part-details/TPS2116DRLR) | BR01, BR02, B224, B225, B226, B228, B229, B230, B231, B232, B235, B236, BM01 |

标准版的4G相关件数量为0；评估版的1仅表示虚拟装配。Wi-Fi/BLE均使用E01主控内置能力，不新增独立无线模块。所有预留体尺寸均不是未定厂家产品的已确认尺寸。

## 价格记录

仅 #3006 官网单件页面显示 USD 5.95（未含运输/税费，非订单报价）。其他项目本轮未录入可靠的选项报价，统一留空。Pololu 两个页面曾出现不同价格，未将其写成已确认价格。

## 原始资料与定位

### S01 · [Espressif ESP32-S3-WROOM-1 datasheet](https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf)

Manufacturer PDF, archived; module dimensions/order code; see model selection and mechanical drawing

- N16R8 is 16 MB Flash + 8 MB PSRAM; this is a module option, not a unique development-board outline.
- Module outline 18x25.5x3.1 mm; no mounting screw holes on the bare module.

### S02 · [Waveshare ESP32-S3-DEV-KIT documentation](https://docs.waveshare.com/ESP32-S3-DEV-KIT-N8R8)

Manufacturer documentation and dimension image, image archived

- N16R8 board SKU 28409 is listed in the family comparison.
- Dimension image: 63.30x25.40 mm, corner centre offsets 1.80 mm, transverse centre span 21.80 mm. PCB thickness/height and hole diameters not frozen.

### S03 · [EastRising ER-TFTM024IPS-3](https://www.buydisplay.com/download/manual/ER-TFTM024IPS-3_Datasheet.pdf)

Manufacturer PDF archived; p6 specification, p7 mechanical variant, p13 electrical table

- IPS, ST7789, 240x320; PCB 56.00x72.70 mm; active area 36.72x48.96 mm.
- Module current 85 mA typical/100 mA maximum at listed 3.3 V or 5 V conditions; backlight setting and test configuration must be confirmed.
- Drawings show touch/connection variants. No-touch ordering, connector population, stack and holes remain to be matched.

### S04 · [TDK InvenSense INMP441](https://product.tdk.com/system/files/dam/doc/product/sw_piezo/mic/mems-mic/data_sheet/inmp441.pdf)

Manufacturer datasheet via web; local download not yet obtained

- IC nominal 4.72x3.76x1.00 mm, bottom sound port; these are not breakout-board dimensions.
- At 3.3 V: normal current 2.2 mA typical, 2.5 mA maximum. At 1.8 V: 1.4/1.6 mA. Do not budget 1.4 mA for 3.3 V.

### S05 · [Adafruit MAX98357A breakout #3006](https://www.adafruit.com/product/3006)

Manufacturer product page read; PCB CAD linked from guide

- Listed product outline 19.4x17.8x3.0 mm; June 2024 revision added a terminal block, so 3.0 mm must not be assumed to include current populated terminal height.
- 5 V output rating 1.8 W into 8 ohm at 10% THD; this is output power, not board heat.

### S06 · [Same Sky CMS-28588N-L152](https://www.sameskydevices.com/product/resource/cms-28588n-l152.pdf)

Manufacturer PDF archived; p1 ratings, p2 mechanical drawing visually reviewed

- Round 28 +/-0.2 mm, depth 5.5 +/-0.2 mm, 8 ohm, rated 2 W.
- L152 drawing has 152 +/-5 mm leads. Connector variants differ; no screw holes inferred from drawing circles.

### S07 · [TowerPro SG90 Analog](https://towerpro.com.tw/product/sg90-analog/)

Manufacturer product page, no certified stall-current or complete mounting drawing found

- Body 23x12.2x29 mm, nominal supply 4.8 V, mass 9 g; 25 cm lead.
- Stall torque 1.8 kgf cm at 4.8 V. Page has conflicting 0.12 and 0.1 s/60deg figures. Travel, spline, tabs, hole centres and stall current need exact-unit confirmation.

### S08 · [DNK806090 5000mAh battery with PCM](https://www.dnkpower.com/wp-content/uploads/2023/11/DNK806090-3.7V-5000mAh-Lipo-Battery-Specification.pdf)

Manufacturer PDF read through web; local download returned non-PDF and was discarded

- 1S 3.7 V 5000 mAh, 4.2 V charging, PCM, nominal 92x60x8 mm. NTC is not confirmed by this sheet.
- Recommended charge 0.2C, maximum 0.5C; charge temperature 0-45 C. These apply to this candidate only, not to an unidentified pack.

### S09 · [Pololu U3V70F5 #2891](https://www.pololu.com/product/2891)

Manufacturer product page read; purchase-ready candidate, thermal performance in plush remains unknown

- Input 2.9-5 V, output 5 V; 40.6x15.2x4.6 mm excluding headers/terminal blocks; two M2-class mounting holes.
- Typical efficiency 80-95% depends on conditions. 10 A is switch input-current limit, not a 5 V output guarantee.

### S10 · [Adafruit MAX17048 #5580](https://www.adafruit.com/product/5580)

Manufacturer product page and open PCB repository

- Listed populated outline 25.7x20.3x7.2 mm; I2C fuel gauge; not a PCM or hardware overcurrent protector.

### S11 · [Espressif ESP32-S3 PCB layout guidelines](https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html)

Manufacturer documentation, module positioning section

- Recommends at least 15 mm antenna clearance in all directions inside housing and final throughput/range testing.

### S12 · [Tontek TTP223-BA6 V2.1](https://www.tontek.com.tw/uploads/product/243/TTP223-BA6_V2.1_EN.pdf)

Manufacturer PDF archived; IC only

- Operating range 2.0-5.5 V; low-power no-load current 1.5 uA typical, 3 uA max at 3 V. Module LEDs can dominate.
- Cover thickness/electrode/lead capacitance affect sensitivity; performance through plush is unverified.

### S13 · [TI BQ25895](https://www.ti.com/product/BQ25895)

Manufacturer product page and archived datasheet; IC candidate only

- 1S switch-mode buck charger with thermistor sensing, I2C and power path. 5 A capability is not this project's selected charge current.
- No assembled USB-C board was selected. Need schematic, real TS/NTC circuit, input default, watchdog, host-off behavior and CC handling review.

### S14 · [Analog Devices MAX98357A/B datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/max98357a-max98357b.pdf)

Manufacturer PDF through web; separate from breakout-board geometry

- 2.4 mA quiescent typical; 92% efficiency at 8 ohm/1 W test condition. I2S for A, left-justified for B; BTL output must not be tied to ground.

### S15 · [CadQuery import/export documentation](https://cadquery.readthedocs.io/en/latest/importexport.html)

Official tool documentation

- CadQuery Python is editable parametric source; STEP is geometry interchange and does not preserve the script's parametric history.

### W01 · [Quectel EC200U product family](https://www.quectel.com/product/lte-ec200u-series/)

Official manufacturer family page; regional SKU remains open

- Cat.1 bis family; no independent BLE/Wi-Fi module is added to Mochi.

### W02 · [Quectel EC200U Hardware Design V1.3 CN](https://images.quectel.com/python/2023/04/Quectel_EC200U%E7%B3%BB%E5%88%97_%E7%A1%AC%E4%BB%B6%E8%AE%BE%E8%AE%A1%E6%89%8B%E5%86%8C_V1.3.pdf)

Official PDF archived; printed pp14,35-40,45,70,83-85; archive manifest includes SHA-256

- Module 28x31x2.4 mm nominal; tolerances +/-0.15,+/-0.15,+/-0.2 mm. LCC/LGA, no mounting screws.
- VBAT 3.3-4.3V, nominal 3.8V. Section5.2: supply capability >=2A for LTE-only, >=3A for GSM-capable version.
- Main UART 1.8V; PWRKEY requires its own open-drain/domain review. Recommended 3mm repair spacing to neighbours.
- Regional/firmware-specific current, bands and boot/shutdown must be matched before selection.

### W03 · [ESP-IDF Unified Provisioning](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/provisioning/provisioning.html)

Official docs resolved to v6.1.1; inspected 2026-11-27

- Security2 uses SRP6a and AES-GCM; credential bootstrap and phone SDK integration not implemented.

### W04 · [ESP-IDF6.0 provisioning migration](https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/migration-guides/release-6.x/6.0/provisioning.html)

Official migration guide

- wifi_provisioning moved out of IDF and renamed network_provisioning, with API changes.

### W05 · [ESP-IDF protocomm](https://docs.espressif.com/projects/esp-idf/en/v6.1.1/esp32s3/api-reference/provisioning/protocomm.html)

Official API docs

- Application-level secure sessions; do not confuse them with BLE bonding or ownership.

### W06 · [ESP-IDF NimBLE APIs](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/bluetooth/nimble/index.html)

Official host API documentation

- Reference for persistent management GATT; target build and real BLE tests outstanding.

### W07 · [ESP32-S3 RF coexistence](https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/coexist.html)

Official RF coexistence guide

- Wi-Fi/BLE share the radio; concurrent operation is scheduled and does not guarantee voice latency.

### W08 · [ESP WebSocket Client](https://docs.espressif.com/projects/esp-protocols/esp_websocket_client/docs/latest/index.html)

Official ESP-Protocols API

- WSS/TLS support; certificate/hostname validation and explicit reconnection policy required.

### W09 · [Espressif esp_modem](https://components.espressif.com/components/espressif/esp_modem)

Official component registry; v2.1.0 observed

- AT/PPP component with hardware flow-control examples. EC200U-specific DCE/firmware support is not assumed.

### W10 · [Wokwi ESP32 Simulation](https://docs.wokwi.com/guides/esp32)

Official supported-peripheral table

- Wi-Fi supported in simulator, Bluetooth marked not implemented; this cannot certify BLE or LTE radio behavior.

### B201 · [LiPol LP954896 published pack drawing](https://www.lipolbattery.com/LiPo-Battery-Datahseet/LiPo_Battery_LP954896_3.7V_5000mAh.pdf)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B202 · [LiPol LP954896 product page](https://www.lipoly-battery.com/lipoly-battery-lp954896-3-7v-5000mah-18-5wh-with-pcm-10k-ntc/)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B203 · [Waveshare DEV-KIT official mechanical archive](https://files.waveshare.com/wiki/ESP32-S3-DEV-KIT-N8R8/ESP32-S3-DEV-KIT-N8R8_20260110.zip)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B204 · [Waveshare DEV-KIT schematic](https://files.waveshare.com/wiki/ESP32-S3-DEV-KIT-N8R8/ESP32-S3-DEV-KIT-N8R8-schematic.pdf)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B205 · [Adafruit MAX98357A mono PCB](https://raw.githubusercontent.com/adafruit/Adafruit-MAX98357-I2S-Amp-Breakout/master/Adafruit%20MAX98357%20Breakout.brd)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B206 · [Adafruit MAX17048 PCB](https://raw.githubusercontent.com/adafruit/Adafruit-MAX17048-PCB/main/Adafruit-MAX17048-STEMMA.brd)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B207 · [Adafruit MAX98357A vendor STEP](https://raw.githubusercontent.com/adafruit/Adafruit_CAD_Parts/main/3006%20MAX98357/3006%20MAX98357.step)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B208 · [Adafruit MAX17048 vendor STEP](https://raw.githubusercontent.com/adafruit/Adafruit_CAD_Parts/main/5580%20MAX17048/5580%20MAX17048.step)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B209 · [TI BQ25895 datasheet](https://www.ti.com/lit/ds/symlink/bq25895.pdf)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B210 · [TI BQ25895 EVM schematic and board reference](https://www.ti.com/lit/ug/sluuba2b/sluuba2b.pdf)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B211 · [TI TUSB320LAI CC controller](https://www.ti.com/lit/ds/symlink/tusb320lai.pdf)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B212 · [TI TPS25947 eFuse](https://www.ti.com/lit/ds/symlink/tps25947.pdf)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B213 · [TI TMP390 hardware thermal switch](https://www.ti.com/lit/ds/symlink/tmp390.pdf)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B214 · [Adafruit MAX98357 PCB license](https://raw.githubusercontent.com/adafruit/Adafruit-MAX98357-I2S-Amp-Breakout/master/license.txt)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B215 · [Adafruit MAX98357 attribution](https://raw.githubusercontent.com/adafruit/Adafruit-MAX98357-I2S-Amp-Breakout/master/README.md)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B216 · [Adafruit MAX17048 PCB license](https://raw.githubusercontent.com/adafruit/Adafruit-MAX17048-PCB/main/license.txt)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B217 · [Adafruit MAX17048 attribution](https://raw.githubusercontent.com/adafruit/Adafruit-MAX17048-PCB/main/README.md)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B218 · [GlobTek alternate 5000mAh protected pack](https://spec.globtek.info/spec/pdf/BL5000C21701S1PFTM104IBC1NN)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B219 · [TI BQ25606 autonomous charger candidate](https://www.ti.com/lit/ds/symlink/bq25606.pdf)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B220 · [GCT USB4105 manufacturer drawing](https://gct.co/files/drawings/usb4105.pdf)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B221 · [DFRobot DFR0030 manufacturer wiki](https://wiki.dfrobot.com/dfr0030/)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B222 · [TI TMP117 telemetry sensor candidate](https://www.ti.com/lit/ds/symlink/tmp117.pdf)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B223 · [DFRobot DFR0030 TTP223 schematic](https://dfimg.dfrobot.com/wiki/17370/DFR0030_capacitive-touch-sensor_schematics_V1.0.pdf)

Public manufacturer document; archive/hash in research/b2/download_manifest.json


### B224 · [TPS2553 input current limit switch](https://www.ti.com/lit/ds/symlink/tps2553.pdf)

Manufacturer archive and hash in research/b22/download_manifest.json


### B225 · [TPS3808 supervisory reset](https://www.ti.com/lit/ds/symlink/tps3808.pdf)

Manufacturer archive and hash in research/b22/download_manifest.json


### B226 · [SN74LVC1G74 hardware arm latch](https://www.ti.com/lit/ds/symlink/sn74lvc1g74.pdf)

Manufacturer archive and hash in research/b22/download_manifest.json


### B227 · [SN74LVC1G17 switch Schmitt buffer](https://www.ti.com/lit/ds/symlink/sn74lvc1g17.pdf)

Manufacturer archive and hash in research/b22/download_manifest.json


### B228 · [TLV704 high input voltage CC-domain LDO](https://www.ti.com/lit/ds/symlink/tlv704.pdf)

Manufacturer archive and hash in research/b22/download_manifest.json


### B229 · [SN74LVC2G08 hardware AND gate](https://www.ti.com/lit/ds/symlink/sn74lvc2g08.pdf)

Manufacturer archive and hash in research/b22/download_manifest.json


### B230 · [SN74LVC2G32 hardware OR gate](https://www.ti.com/lit/ds/symlink/sn74lvc2g32.pdf)

Manufacturer archive and hash in research/b22/download_manifest.json


### B231 · [SN74LVC2G14 Schmitt inverter](https://www.ti.com/lit/ds/symlink/sn74lvc2g14.pdf)

Manufacturer archive and hash in research/b22/download_manifest.json


### B232 · [TI SN74LVC1G06](https://www.ti.com/lit/ds/symlink/sn74lvc1g06.pdf)

Manufacturer archive and hash in research/b22/download_manifest.json


### B233 · [TI SN74LVC1G11](https://www.ti.com/lit/ds/symlink/sn74lvc1g11.pdf)

Manufacturer archive and hash in research/b22/download_manifest.json


### B234 · [Pololu U3V70F5 enable bias and output accuracy](https://www.pololu.com/product/2891)

Manufacturer archive and hash in research/b22/download_manifest.json


### B235 · [TI dual NAND gate](https://www.ti.com/lit/ds/symlink/sn74lvc2g00.pdf)

Manufacturer archive and hash in research/b23/download_manifest.json; use does not imply final selection


### B236 · [TI powered-off I2C translator](https://www.ti.com/lit/ds/symlink/tca9406.pdf)

Manufacturer archive and hash in research/b23/download_manifest.json; use does not imply final selection


### B237 · [onsemi USB presence NPN candidate](https://www.onsemi.com/pdf/datasheet/mmbt3904lt1-d.pdf)

Manufacturer archive and hash in research/b23/download_manifest.json; use does not imply final selection


### B238 · [TI CC shunt ESD candidate](https://www.ti.com/lit/ds/symlink/tpd2e2u06.pdf)

Manufacturer archive and hash in research/b23/download_manifest.json; use does not imply final selection


### B239 · [TI TLV1704 quad rail-to-rail comparator](https://www.ti.com/lit/ds/symlink/tlv1704.pdf)

Manufacturer archive/hash in research/b23b/download_manifest.json; B239 evaluated but not selected, B240 candidate only


### B240 · [TI TLV703x/TLV704x nanopower comparators](https://www.ti.com/lit/ds/symlink/tlv7044.pdf)

Manufacturer archive/hash in research/b23b/download_manifest.json; B239 evaluated but not selected, B240 candidate only


### BC01 · [Pololu U3V70x dimension diagram](https://www.pololu.com/file/0J1560/step-up-voltage-regulator-u3v70x-dimensions.pdf)

Archived technical document/hash in research/b2_completion/download_manifest.json. BC04 is manufacturer-authored but hosted by a TI forum user; not current order confirmation.


### BC02 · [Pololu U3V70x family STEP](https://www.pololu.com/file/0J1561/step-up-voltage-regulator-u3v70x.step)

Archived technical document/hash in research/b2_completion/download_manifest.json. BC04 is manufacturer-authored but hosted by a TI forum user; not current order confirmation.


### BC03 · [Pololu U3V70x drill guide](https://www.pololu.com/file/0J1559/reg21a-drill.dxf)

Archived technical document/hash in research/b2_completion/download_manifest.json. BC04 is manufacturer-authored but hosted by a TI forum user; not current order confirmation.


### BC04 · [Huawen INP905590P5000D1 pack sheet hosted on TI forum](https://e2e.ti.com/cfs-file/__key/communityserver-discussions-components-files/196/LiPo-905590P5000_2D002D002D00_0611-2020.pdf)

Archived technical document/hash in research/b2_completion/download_manifest.json. BC04 is manufacturer-authored but hosted by a TI forum user; not current order confirmation.


### BM01 · [TI TLV6700 precision window comparator, Rev B](https://www.ti.com/lit/ds/symlink/tlv6700.pdf)

Official TI document; archive/hash in research/charge_monitor_B2/download_manifest.json; circuit is a disconnected candidate


### BR01 · [TI TPS2116 Rev A](https://www.ti.com/lit/ds/symlink/tps2116.pdf)

Official manufacturer PDF, complete range-download archive/SHA256 in research/recovery_B2/download_manifest.json; RC1 supply is standalone, sequencers are unselected alternatives


### BR02 · [ADI LTC2937 Rev B](https://www.analog.com/media/en/technical-documentation/data-sheets/LTC2937.pdf)

Official manufacturer PDF, complete range-download archive/SHA256 in research/recovery_B2/download_manifest.json; RC1 supply is standalone, sequencers are unselected alternatives


### BR03 · [TI TPS38700 Rev B](https://www.ti.com/lit/ds/symlink/tps38700.pdf)

Official manufacturer PDF, complete range-download archive/SHA256 in research/recovery_B2/download_manifest.json; RC1 supply is standalone, sequencers are unselected alternatives


