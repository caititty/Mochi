# B2完整验收审计 · 2026-11-30

**B2未完成：原始四项验收条件中1项满足，3项仍开放。** 文件一致性为PASS，虚拟冻结为NOT_READY。未改变验收要求，不按文件数或测试断言数换算完成率。

本轮补充了真实元件证据、独立CAD及可执行验收门槛；未完成的电源硬件工作仍属于本项目待实现事项，不全部归因于厂家。

| 原始验收项 | 结论 |
|---|---|
| B2-A1 统一BOM与可追踪来源 | 满足 |
| B2-A2 5000mAh电池资料闭合 | 未满足 |
| B2-A3 可评审且设计闭合的电源方案 | 未满足 |
| B2-A4 准确板型、孔位、接口和线束 | 未满足 |

## 本轮新增交付

- Pololu官方尺寸PDF、钻孔DXF及族STEP，带原始URL、大小与SHA256；新增Huawen电池规格书及来源说明。
- 15处孔位在STEP/DXF间对应，其中2安装孔、4电源焊接孔、9排针孔；生成2份可重导入STEP和工程孔位图。
- 更新统一BOM的E09来源与几何事实；当前候选型号和原外观尺寸保持。
- 三种电池比较、逐件选型矩阵、实际待实现电路任务及自动冻结检查。

- [CM1独立检测基线](B2_charge_monitor_review.md)：5个IC、7页原理图；238组条件电阻故障场景发现13组伪正常观察输出。后续已接入IP1，独立文件保留为基线。

- [CS1独立本地确认锁存基线](B2_charge_session_review.md)：12个IC、7页原理图。其健康/请求接口已在IP1中接入门电路；本地确认仍不证明USB物理拔线。

- [IP1当前参考合图](B2_power_integration_review.md)连接主电源、检测、锁存、阶段请求/超时及三路驱动。初始180nF的7组早超时已保留，330nF候选按声明条件复检；79IC架构仍需成本/空间与故障收敛。

- [RC1恢复供电评估](B2_recovery_review.md)：独立USB优先MUX候选、IP1双重启动阻断、196处电池域引脚清单及请求契约；未接入主电源，恢复充电未实现，保留掉压/启动压力反例。

- [CB1控制域迁移与核算](B2_control_domain_review.md)：190处迁移、5处真实电池保留、1处CE上拉改接USB；独立40页分支保留ERC1错误/4警告，RRC4仍DNP。辅助源未冻结，保证最大电流仍未知；当前主电源仍为IP1。

- [CSQ1紧凑时序收敛评估](B2_compact_sequencer_review.md)：1颗LTC2937IUHE#PBF+16颗安全/确认/恢复门替换47IC分立充控，总IC从80降至50（-37.5%）、AON IC从72降至42、启动超150mA组数从36降至21/135；R39/RIP1/RRC4/RRC5均DNP，保留ERC1错误/4警告，辅助源与电池恢复许可仍待闭合。

- [PS1拆分辅助供电、I2C隔离与主机分支评估](B2_power_system_review.md)：U5专供CC（峰值13.13mA），新增UAUX1(TLV704)+UAUX2(TPS2553 RILIM=210kΩ)将控制域浪涌硬钳位≤150mA（两路超150mA均降至0/135，最坏软充1.203ms）；新增TCA9406(3.3V≤5.0V/关机高阻≤2µA)与3路TPS2553主机保护分支；56IC/32页，MAIN_5V两警告合法消除（ERC1错/2警告），TLV704 4.48V/35℃压差、VBUS TVS与电池恢复许可仍待闭合。

- [PS2端口TVS、屏蔽泄放与零警告收敛](B2_power_system_v2_review.md)：新增USB-C外壳1MΩ||4.7nF Y/2kV RC泄放、12V截止VBUS_TVS钳位（V_C_max≤19.9V低于TPS259470 23V与TLV704 24V上限）及TMP390远端热滞回审计；256实例/56IC/33页，原生KiCad ERC首次收敛至1错/0警告（唯一错误为已声明DNP隔离域RRC4）；20V持续滥用保险丝、具体TVS料号、TLV704低压差与LP954896外部资料仍待闭合。

- [PS3零压差LDO、20V熔断与RRC1130电池集成](B2_power_system_v3_review.md)：按用户批准接入已归档原厂件——TI TPS7B8133QDGNRQ1（40V/45V，150mA/150℃压差≤650mV，4.48V下+530mV裕量）、Bourns SF-1206F300-2 3A快断熔断器 + Vishay SMBJ12A 20V滥用协同、德国RRC1130认证硬壳电池（P/N 110019，3.80V/3810mAh/<60mΩ，IEC62133/UL2054/CCC）与RRC-MC11-90-2座；258实例/56IC/34页，原生KiCad ERC维持1错（RRC4 DNP）/0警告，R39/RIP1/RRC4/RRC5继续DNP。

## 当前电源证据与限制

当前IP1包含302个候选/契约实例和187个网络；原生ERC为0错误/4警告。声明检查为740条、源故障场景为11组；这是不同检查口径，不能解释为硬件覆盖率。历史C++及独立子电路证据继续保留。

**尚无可工作充电电路闭合结论。** [IP1参考合图](B2_power_integration_review.md)已连接主电源、检测、锁存和三路门驱动；公共故障、异步电气、准确电池及79IC参考架构的成本/空间仍开放，RIP1及R39保持DNP。不能把本地确认称为USB物理拔线，也不能把门电路合图当成安全批准。

| 电源未实现/未闭合块 | 当前状态 |
|---|---|
| CHARGE_LOGIC | INTEGRATED_CANDIDATE_DYNAMIC_AND_FAILURE_REVIEW_OPEN |
| CC_COORDINATION | SHUNT_CANDIDATE_ONLY |
| VBUS_TVS | PART_AND_COORDINATION_NOT_SELECTED |
| I2C_ISOLATION | EVALUATED_NOT_SELECTED |
| SHIELD_TERMINATION | EMI_ESD_CONNECTION_NOT_SELECTED |
| HOST_BRANCHES | NOT_IMPLEMENTED |
| CONTINUITY_VALIDATION | CANDIDATE_STATIC_MODEL_ONLY |

## 电池缺口

- wire revision conflict
- charge-current listing conflict
- B tolerance and R-T table missing
- PCM resume value below detection value in drawing; needs erratum
- swelling/aged maximum and pulse curve missing
- actual procurement revision/quote unconfirmed
- NTC internal return/reference node and B temperature interval not specified
- Unclosed field: procurement_revision_confirmed
- Unclosed field: ntc_rt_table_file
- Unclosed field: ntc_reference_node
- Unclosed field: pcm_corrected_spec_file
- Unclosed field: swelling_allowance_mm
- Unclosed field: ntc_B_tolerance_fraction
- Exact supplier order revision not confirmed

电池替代比较见[JSON](../research/b2_completion/battery_candidates.json)。Huawen文件由厂家编写、TI论坛用户托管，最低容量4800mAh；有更明确的PCM恢复/B值公差，也仍缺NTC返回和曲线/当前订货证明，因此未替换现候选。

## 标准版逐件选型矩阵

下表直接来自统一BOM；芯片/族板/旧装配尺寸不会自动升级为准确在售模块尺寸。E16/E17分别是机芯/电池表面遥测测点。

| ID/型号 | 已核对事实 | 尚缺内容 |
|---|---|---|
| E01 Waveshare ESP32-S3-DEV-KIT-N16R8 / SKU28409 | 原厂2026-01-10族板图：PCB63.3×25.4×1.6mm；4×Ø2孔，孔距59.7×21.8mm；族STEP含排针约25.421×63.600×13.350mm | N16R8 SKU与族STEP装配修订匹配、插头外形/供电回灌和3.3V稳压热评估；族模型不能作为每个订货变体的确认 |
| E02 EastRising ER-TFTM024IPS-3 | ST7789，240×320；PCB56×72.70；AA36.72×48.96 mm；IDD85/100mA typ/max（手册条件） | 确认无触摸、3.3V、4-wire SPI 的准确订货选项与插接方案；孔细节和层叠厚度未冻结 |
| E03 INMP441 IC; breakout TBD | 芯片4.72×3.76×1mm；3.3V正常2.2mA典型/2.5mA最大；底部声孔 | 实际模块厂商、PCB尺寸、接口/孔位、声学通道；TDK 产品页标注 NRND |
| E04 Adafruit MAX98357A #3006 | 原厂Eagle单声道板框17.78×19.05mm，无安装通孔；原厂STEP包络17.78×19.05×2.5701mm | 商品页19.4×17.8mm及2024预焊端子与已归档开源模型不完全一致；禁止将旧STEP高度用于当前端子版；功耗/声学/EMI仍待测 |
| E05 Same Sky CMS-28588N-L152 | 直径28±0.2mm，厚5.5±0.2mm，8Ω，额定2W | 精确引线/接头后缀、声腔、声压/失真与毛绒衰减；选定 L152 不代表其他接头版本 |
| E06 TowerPro SG90 Analog | 本体23×12.2×29mm，4.8V，9g，1.8kgf·cm@4.8V | 堵转/峰值电流、5V容差、真实行程、轴/舵盘/耳片/孔位；本轮±25°是机构假设 |
| E07 LiPol LP954896, drawing FD_2532_70 index3; procurement revision TBD | PDF明确1S/3.7V/5000mAh最小、PCM、10kΩ±1%/B3380 NTC；本体96±1×48±0.5×9.5±0.3mm；持续放电3A | 网页/图纸线规和充电电流不一致；NTC B容差/R-T表、PCM恢复电压疑点、脉冲能力、膨胀/老化外形、接头及批次需厂家闭合；不沿用旧DNK尺寸；NTC内部参考节点与B值测温区间未明确 |
| E08 BQ25895RTWR + independent input/path/CE gate drivers; IP1 integrated reference | IP1将B2.4主电源、CM1检测及CS1锁存合图；加入记忆请求、轨资格、阶段超时、健康聚合和实际三路门驱动；RIP1充电授权及R39运行授权保持DNP | 非产品定稿；79IC参考架构的面积/成本/静态功耗未闭合；公共故障、实际限流瞬态、BQ/NTC行为、电池版本及电气时序待专业与实物验证 |
| E09 Pololu U3V70F5 #2891 | 原厂PDF/DXF/STEP交叉核对：PCB40.64×15.24×1.5748mm；2×Ø2.1844安装孔，中心(2.159,13.081)/(38.481,2.159)mm；另4电源孔+9排针孔；孔位置±0.1mm、板边±0.3mm；族STEP总高5.4848mm含电位器 | 族STEP包含调节电位器，与固定输出F5标称4.6mm需匹配；排针/插头/线材、使能高阈值、SG90电压匹配、低压峰值及毛绒环境热降额未闭合；原P0.2装配未更新 |
| E10 Adafruit MAX17048 #5580 | 原厂Eagle PCB25.40×20.32mm；2×Ø2.54孔，中心(2.54,17.78)/(22.86,17.78)；STEP高度6.37mm | 商品页25.7×20.3×7.2mm与开源文件修订/公差待匹配；JST-PH回路额定值不能由PCM3A阈值推定；不可未经核算让全部功率经过检测板 |
| E11 DFRobot DFR0030 / TTP223-BA6 candidate | 厂家原理图确认TTP223-BA6；板框22×30mm，3.3–5V数字输出 | 准确孔位、接口高度、板修订/LED电流及隔毛绒触摸仍待核验；比原16×12mm预算大，B3需重新布局 |
| E12 GCT USB4105-GF-A / TUSB320LAIRWBR candidate; daughterboard TBD | USB4105-GF-A/TUSB320LAIRWBR候选；增加TPD2E2U06DCKR并联CC ESD候选，同一CC直流网络 | CC只作并联保护候选，未验证端口ESD/持续故障；VBUS TVS与熔断/限流协调、屏蔽与源资格未闭合 |
| E13 TPS259470LRPWR + SN74LVC1G74DCUR + TLV7044PWR + TPS3808G30DBVR + LVC gates candidates | B2.3b电阻编码开关、窗口及恢复资格候选；16类指定线缆/整板失电/温度报警场景在条件模型中撤销运行，48次恢复场景不自动重启；R39 DNP | 半导体卡正常/单芯片掉电、阻性桥接、触点/编码电阻故障、低压电平/实际时序仍未闭合；ERC0错4警告不是安全结论 |
| E14 Matched pack NTC + TMP390A2DRLR remote-board energized-loop candidates | 包内NTC仍独立接充电TS；额外两路温控各用欠压监控+逻辑门+NPN形成有源终端；指定模块外部断线/失电在声明假设下离开窗口 | TMP390单独失电但辅助电路仍供电、输出开路/卡正常、NPN短路可能伪装正常；动态证明测试未实现；测点热偏差与远端自热/尺寸未冻结 |
| E15 TBD | B2.3b定义8条诊断导体契约：开关2线、包表面温控板3线、机芯温控板3线；不含原电池NTC/其他负载线束 | 导体/连接器/开关准确MPN、额定值、布局/应力与替代回流未知；0.01/1/10Ω是压力假设，不能当成线缆规格 |
| E16 TMP117 WSON telemetry sensor candidate; board TBD | 原厂WSON本体2×2mm；-20～50℃芯片温度准确度±0.1℃，1Hz典型3.5µA | 6×6×2mm仍为自定义板预算；整机测温误差包含贴附/温差/滞后，不等于IC准确度；电池测点及总线/关机隔离待设计 |
| E17 TMP117 WSON candidate; custom sensor board TBD | 独立温度测量候选；用不同I2C地址与机芯测点区分，避免直接加载充电TS网络 | 实际PCB/固定位置/热滞后/开短路与失联检测/断电回灌待设计；尚未加入P0.2装配，不能以IC精度当整包温度精度 |
| E18 4x TI TLV6700DDCR + TPS3808G30DBVR; passive MPNs/PCB TBD | 独立7页KiCad子电路，5个IC、21个阻值候选和5个电容候选，另1个逻辑边界符号；检测VBUS_RAW/VBUS_PROTECTED/CHG_IN及CC/USB控制电源；固定资格延时180/300/420ms min/typ/max | CM1已合入IP1参考图，接口扇出使上拉改10k；13组伪正常观察反例、器件/线束故障、精确无源MPN、布局及实测电热继续开放 |
| E19 TLV6700DDCR x2; TPS3808G30DBVR x3; SN74LVC1G74DCUR; LVC2G08 x3 / 2G32 / 2G14 / 2G00; passive MPNs/PCB TBD | 43个候选/逻辑边界实例、12IC、独立7页原理图；低压/请求撤销资格后需现有本地开关OFF→ON；异常恢复或电源恢复本身不重新授权（理想器件图模型范围） | 已合入IP1、健康与阶段节点已有门电路来源；特定健康线卡高反例有旁路处理，公共健康/传感故障、异步竞争、精确无源MPN、PCB/电热及恢复策略定稿仍开放 |
| E20 UIP1-UIP30: LVC gates/phase DFFs/TPS3808 qualification and timeout candidates; does not duplicate E08/E18/E19 source parts | 新增30IC及对应CIP/RIP候选；完整参考合图302实例/79IC，原先JCM/JCS逻辑边界已移除；输入/通路/CE请求独立记忆；固定最低1.5A Rp预算候选 | 79IC参考不等于产品选型；330nF延时及电源建立条件为敏感性假设，真实Ceff/时序/热待验证；实际PCB、成本、紧凑控制替代、精确MPN及封装未定 |
| E21 TPS2116DRLR + LTC2937IUHE#PBF + split TLV704/TPS2553 aux + TCA9406 I2C + 3x TPS2553 host branches (PS1 bench); passive/connector MPNs TBD | PS1在CSQ1(50IC)上拆分独立辅助供电(U5专供CC<20mA；UAUX1 TLV704+UAUX2 TPS2553 RILIM=210kΩ将控制域浪涌硬钳位至110-150mA，两路启动超150mA均降至0/135)、新增TCA9406(VCCA=3.3V<=VCCB=5.0V，关机高阻Ioff<=2uA)及3路TPS2553主机分支(MCU 1.2-1.375A/音频0.475-0.565A/舵机0.475-0.565A)；总计56IC/32页，MAIN_5V两项ERC警告合法消除（ERC 1错/2警告）；R39/RIP1/RRC4/RRC5均DNP，标准版装配数量仍为0 | PS1为独立收敛分支，当前主电源仍为IP1；TLV704在4.48V/35℃/150mA压差与毛绒温升、VBUS TVS、机壳屏蔽(CHASSIS_TBD)、LTC2937烧录工装、LP954896电池恢复许可及三路同时满载电池电流预算仍待闭合 |

## CAD、重建与验收门槛

新增族STEP实测包络约40.640×15.240×5.485mm，含电位器，不把它当作固定输出F5的完整装配上限。PDF孔/边公差已入参数；DXF单位未声明，通过1600×600mil板框校准为英寸。旧P0.2装配及干涉结果没有覆盖这些新增几何。

- [CAD参数](../config/component_library_B2_completion.json) · [脚本](../cad/build_component_library_B2_completion.py) · [孔位图](../output/cad/components_B2_completion/pololu_drill_view.svg)
- [族STEP](../output/cad/components_B2_completion/pololu_U3V70x_FAMILY_VENDOR.step) · [PCB STEP](../output/cad/components_B2_completion/pololu_U3V70x_PCB_15_HOLES.step)
- [机械验证JSON](b2_completion/component_verification.json) · [验收JSON](b2_completion/acceptance.json) · [设计任务关闭条件](../docs/B2_closure_actions.md)

运行 `.venv/bin/python scripts/run_B2_review.py`重跑本轮审查；不联网、不安装软件。正常退出只表示文件/声明检查通过。运行 `.venv/bin/python scripts/audit_B2.py --require-complete`，存在开放验收项时退出码为2；不得将其改为PASS以交付。

仅把stages.json改成complete也会被阶段校验拒绝。虚拟冻结资格仍不是安全或生产批准。电池/充电专业评审和温升等实测继续在B7保留；未购买硬件、未联系厂家、未修改Brain。
