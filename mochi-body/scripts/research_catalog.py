#!/usr/bin/env python3
"""Canonical source and BOM records. No price totals across unselected items."""
from pathlib import Path
import json

ROOT=Path(__file__).resolve().parents[1]
DATE="2026-11-27"
SOURCES=[
 ("S01","Espressif ESP32-S3-WROOM-1 datasheet","https://www.espressif.com/sites/default/files/documentation/esp32-s3-wroom-1_wroom-1u_datasheet_en.pdf","Manufacturer PDF, archived; module dimensions/order code; see model selection and mechanical drawing",["N16R8 is 16 MB Flash + 8 MB PSRAM; this is a module option, not a unique development-board outline.","Module outline 18x25.5x3.1 mm; no mounting screw holes on the bare module."]),
 ("S02","Waveshare ESP32-S3-DEV-KIT documentation","https://docs.waveshare.com/ESP32-S3-DEV-KIT-N8R8","Manufacturer documentation and dimension image, image archived",["N16R8 board SKU 28409 is listed in the family comparison.","Dimension image: 63.30x25.40 mm, corner centre offsets 1.80 mm, transverse centre span 21.80 mm. PCB thickness/height and hole diameters not frozen."]),
 ("S03","EastRising ER-TFTM024IPS-3","https://www.buydisplay.com/download/manual/ER-TFTM024IPS-3_Datasheet.pdf","Manufacturer PDF archived; p6 specification, p7 mechanical variant, p13 electrical table",["IPS, ST7789, 240x320; PCB 56.00x72.70 mm; active area 36.72x48.96 mm.","Module current 85 mA typical/100 mA maximum at listed 3.3 V or 5 V conditions; backlight setting and test configuration must be confirmed.","Drawings show touch/connection variants. No-touch ordering, connector population, stack and holes remain to be matched."]),
 ("S04","TDK InvenSense INMP441","https://product.tdk.com/system/files/dam/doc/product/sw_piezo/mic/mems-mic/data_sheet/inmp441.pdf","Manufacturer datasheet via web; local download not yet obtained",["IC nominal 4.72x3.76x1.00 mm, bottom sound port; these are not breakout-board dimensions.","At 3.3 V: normal current 2.2 mA typical, 2.5 mA maximum. At 1.8 V: 1.4/1.6 mA. Do not budget 1.4 mA for 3.3 V."]),
 ("S05","Adafruit MAX98357A breakout #3006","https://www.adafruit.com/product/3006","Manufacturer product page read; PCB CAD linked from guide",["Listed product outline 19.4x17.8x3.0 mm; June 2024 revision added a terminal block, so 3.0 mm must not be assumed to include current populated terminal height.","5 V output rating 1.8 W into 8 ohm at 10% THD; this is output power, not board heat."]),
 ("S06","Same Sky CMS-28588N-L152","https://www.sameskydevices.com/product/resource/cms-28588n-l152.pdf","Manufacturer PDF archived; p1 ratings, p2 mechanical drawing visually reviewed",["Round 28 +/-0.2 mm, depth 5.5 +/-0.2 mm, 8 ohm, rated 2 W.","L152 drawing has 152 +/-5 mm leads. Connector variants differ; no screw holes inferred from drawing circles."]),
 ("S07","TowerPro SG90 Analog","https://towerpro.com.tw/product/sg90-analog/","Manufacturer product page, no certified stall-current or complete mounting drawing found",["Body 23x12.2x29 mm, nominal supply 4.8 V, mass 9 g; 25 cm lead.","Stall torque 1.8 kgf cm at 4.8 V. Page has conflicting 0.12 and 0.1 s/60deg figures. Travel, spline, tabs, hole centres and stall current need exact-unit confirmation."]),
 ("S08","DNK806090 5000mAh battery with PCM","https://www.dnkpower.com/wp-content/uploads/2023/11/DNK806090-3.7V-5000mAh-Lipo-Battery-Specification.pdf","Manufacturer PDF read through web; local download returned non-PDF and was discarded",["1S 3.7 V 5000 mAh, 4.2 V charging, PCM, nominal 92x60x8 mm. NTC is not confirmed by this sheet.","Recommended charge 0.2C, maximum 0.5C; charge temperature 0-45 C. These apply to this candidate only, not to an unidentified pack."]),
 ("S09","Pololu U3V70F5 #2891","https://www.pololu.com/product/2891","Manufacturer product page read; purchase-ready candidate, thermal performance in plush remains unknown",["Input 2.9-5 V, output 5 V; 40.6x15.2x4.6 mm excluding headers/terminal blocks; two M2-class mounting holes.","Typical efficiency 80-95% depends on conditions. 10 A is switch input-current limit, not a 5 V output guarantee."]),
 ("S10","Adafruit MAX17048 #5580","https://www.adafruit.com/product/5580","Manufacturer product page and open PCB repository",["Listed populated outline 25.7x20.3x7.2 mm; I2C fuel gauge; not a PCM or hardware overcurrent protector."]),
 ("S11","Espressif ESP32-S3 PCB layout guidelines","https://docs.espressif.com/projects/esp-hardware-design-guidelines/en/latest/esp32s3/pcb-layout-design.html","Manufacturer documentation, module positioning section",["Recommends at least 15 mm antenna clearance in all directions inside housing and final throughput/range testing."]),
 ("S12","Tontek TTP223-BA6 V2.1","https://www.tontek.com.tw/uploads/product/243/TTP223-BA6_V2.1_EN.pdf","Manufacturer PDF archived; IC only",["Operating range 2.0-5.5 V; low-power no-load current 1.5 uA typical, 3 uA max at 3 V. Module LEDs can dominate.","Cover thickness/electrode/lead capacitance affect sensitivity; performance through plush is unverified."]),
 ("S13","TI BQ25895","https://www.ti.com/product/BQ25895","Manufacturer product page and archived datasheet; IC candidate only",["1S switch-mode buck charger with thermistor sensing, I2C and power path. 5 A capability is not this project's selected charge current.","No assembled USB-C board was selected. Need schematic, real TS/NTC circuit, input default, watchdog, host-off behavior and CC handling review."]),
 ("S14","Analog Devices MAX98357A/B datasheet","https://www.analog.com/media/en/technical-documentation/data-sheets/max98357a-max98357b.pdf","Manufacturer PDF through web; separate from breakout-board geometry",["2.4 mA quiescent typical; 92% efficiency at 8 ohm/1 W test condition. I2S for A, left-justified for B; BTL output must not be tied to ground."]),
 ("S15","CadQuery import/export documentation","https://cadquery.readthedocs.io/en/latest/importexport.html","Official tool documentation",["CadQuery Python is editable parametric source; STEP is geometry interchange and does not preserve the script's parametric history."])
]

def item(id,name,part,qty,status,verified,unknown,purchase,source,price=None):
    return dict(id=id,name=name,manufacturer_part=part,quantity=qty,selection_status=status,
                verified_parameters=verified,unresolved=unknown,purchase_or_inquiry_url=purchase,
                source_ids=source,price=price,checked_date=DATE)

BOM=[
 item("E01","主控开发板","Waveshare ESP32-S3-DEV-KIT-N16R8 / SKU28409",1,"CANDIDATE",
      "63.30×25.40 mm 板框；N16R8 存储配置已核对", "板厚、排针方向、接口、孔径及供电/回灌设计；并非裸 WROOM 模组外形",
      "https://www.waveshare.com/product/mcu-tools/esp32-s3-dev-kit-n8r8.htm",["S01","S02"]),
 item("E02","2.4 英寸 IPS 彩屏","EastRising ER-TFTM024IPS-3",1,"CANDIDATE_OPTIONS_OPEN",
      "ST7789，240×320；PCB56×72.70；AA36.72×48.96 mm；IDD85/100mA typ/max（手册条件）",
      "确认无触摸、3.3V、4-wire SPI 的准确订货选项与插接方案；孔细节和层叠厚度未冻结",
      "https://www.buydisplay.com/chinese/2-4-inch-ips-tft-lcd-display-module-240x320-optl-touch-screen",["S03"]),
 item("E03","I2S 麦克风模块","INMP441 IC; breakout TBD",1,"MODULE_NOT_SELECTED",
      "芯片4.72×3.76×1mm；3.3V正常2.2mA典型/2.5mA最大；底部声孔",
      "实际模块厂商、PCB尺寸、接口/孔位、声学通道；TDK 产品页标注 NRND",
      "https://product.tdk.com/en/search/sw_piezo/mic/mems-mic/info?part_no=INMP441",["S04"]),
 item("E04","I2S 功放模块","Adafruit MAX98357A #3006",1,"CANDIDATE",
      "板框19.4×17.8mm；5V/8Ω输出1.8W@10%THD",
      "新版本端子高度与孔位；增益、峰值电流、EMI；不能采用3mm旧高度当完整装配高度",
      "https://www.adafruit.com/product/3006",["S05","S14"],{"value":5.95,"currency":"USD","basis":"page single unit; variant/shipping/tax not included","confirmed_order_quote":False}),
 item("E05","28mm 扬声器","Same Sky CMS-28588N-L152",1,"CANDIDATE",
      "直径28±0.2mm，厚5.5±0.2mm，8Ω，额定2W",
      "精确引线/接头后缀、声腔、声压/失真与毛绒衰减；选定 L152 不代表其他接头版本",
      "https://www.sameskydevices.com/product/audio/speakers/miniature-(10-mm~40-mm)/cms-28588n-l152",["S06"]),
 item("E06","尾巴舵机","TowerPro SG90 Analog",1,"CANDIDATE",
      "本体23×12.2×29mm，4.8V，9g，1.8kgf·cm@4.8V",
      "堵转/峰值电流、5V容差、真实行程、轴/舵盘/耳片/孔位；本轮±25°是机构假设",
      "https://towerpro.com.tw/product/sg90-analog/",["S07"]),
 item("E07","5000mAh 保护锂电池组（必须 PCM+NTC）","FINAL TBD; DNK806090 is PCM-only evidence candidate",1,"BLOCKED_NTC_UNCONFIRMED",
      "候选1S/3.7V/5000mAh/PCM；标称92×60×8mm；充电0–45℃",
      "必须取得3线PCM+匹配NTC的具体组包规格、最大含保护板/接头尺寸、膨胀余量、放电能力及批次文件；不可采购替代为无NTC两线包",
      "https://www.dnkpower.com/products/3-7v-5000mah-li-po-battery/amp/",["S08"]),
 item("E08","USB-C 开关型充电管理模块","MODULE TBD; TI BQ25895 IC candidate",1,"MODULE_NOT_SELECTED",
      "候选IC支持单节开关型充电、TS温度检测及I2C；4×4mm是IC封装而非板尺寸",
      "实际模块原理图、NTC路径、CC1/CC2、默认/关机充电行为、电流设定、热限制与隔离；40×25×8mm仅空间预算",
      "https://www.ti.com/product/BQ25895",["S13"]),
 item("E09","5V 升压模块","Pololu U3V70F5 #2891",1,"CANDIDATE",
      "40.6×15.2×4.6mm无端子；2.9–5V输入；5V输出；真关断",
      "孔坐标、低电压瞬态、封闭毛绒内持续能力；10A是开关输入限值",
      "https://www.pololu.com/product/2891",["S09"],None),
 item("E10","电量监测（不是保护板）","Adafruit MAX17048 #5580",1,"CANDIDATE_OPTIONAL",
      "25.7×20.3×7.2mm；I2C电量/电压监测",
      "电池模型/SOC误差、接头极性、驱动及静态功耗；不能承担过流、短路或温控切断",
      "https://www.adafruit.com/product/5580",["S10"]),
 item("E11","头部触摸传感器","TTP223-BA6 IC; module TBD",1,"MODULE_NOT_SELECTED",
      "芯片2.0–5.5V；3V空载低功耗1.5µA典型/3µA最大",
      "具体板型、LED功耗、电极位置、隔毛绒感度、湿度及误触；16×12mm是预算",
      "https://www.tontek.com.tw/product/product2?idx=243&lang=en",["S12"]),
 item("E12","底面 USB-C 充电入口","Connector/daughterboard TBD",1,"NOT_SELECTED",
      "用户要求USB-C，5V充电；不支持任何已核实的接口额定值",
      "插座型号、CC识别、ESD、固定、应力释放、开孔公差与防毛绒结构；机械尺寸全是占位",
      None,[]),
 item("E13","电源开关、负载隔离及保险/限流","TBD",1,"NOT_SELECTED",
      "第一版关机充电是系统要求",
      "真实硬件关断而非仅ESP休眠；舵机/功放分支限流，保险丝电流不能依据概念图指定",
      None,[]),
 item("E14","电池 NTC 与独立硬件温控链","Matched pack NTC + charger TS + independent cutoff TBD",1,"NOT_SELECTED",
      "系统必须具备与电芯规格匹配的温度保护",
      "NTC R25/B值/容差/贴附、断短路检测、温度阈值、充电器自身发热与冗余切断；尚未设计电路",
      None,[]),
 item("E15","线束、接头、应力释放与退耦器件","TBD",1,"NOT_SELECTED",
      "单独预留逻辑、功率、音频与电池线束通道",
      "线径/绝缘、接头额定值、极性、弯曲半径、舵机瞬态电容/滤波；未按虚构安培数选线",
      None,[]),
 item("M01","骨架、电池仓/盖、屏幕框、舵机座、扬声器压环、黑面罩框","Mochi P0.1 custom CAD",9,"CONCEPT_PRINT_FILES_ONLY",
      "CAD 参数可编辑并生成STL；几何有效性检查另见报告",
      "材料阻燃/蠕变、打印方向、强度、公差、螺纹/锁固、锐边及电池防压未验证；部分固定结构未完成",
      None,[]),
 item("M02","毛绒套、填充、蝴蝶结、可拆闭合结构","custom, match references 01/02",1,"MATERIAL_NOT_SELECTED",
      "奶油白身体、焦糖垂耳、薄荷绿蝴蝶结、黑面罩紫眼睛；不改风格",
      "纸样、绒长/密度、填充厚度、导热/透气、可洗脱机芯结构；8/12/16mm仅敏感性情景",
      None,[]),
 item("M03","防毛绒进出气网、导流件、声学密封、缓冲件","TBD",1,"NOT_SELECTED",
      "低进高排是设计要求，不等于通风有效",
      "透气率、堵塞后热阻、填充是否贯通、声学损耗、导热与老化",
      None,[]),
 item("M04","M2级固定件/嵌件/电池软垫","TBD",None,"QUANTITY_AND_LENGTH_NOT_RELEASED",
      "底盖暂用2.4mm设计通孔",
      "长度、材料、安装扭矩、柱厚、工具路径；禁止螺钉进入电池软包；本轮未发布可采购数量",
      None,[])
]

def main():
    out=ROOT/'research';out.mkdir(exist_ok=True)
    sources=[dict(id=i,title=t,url=u,evidence=e,verified_facts=f,checked_date=DATE) for i,t,u,e,f in SOURCES]
    bom=list(BOM)
    if (out/'wireless_sources.json').exists():sources+=json.loads((out/'wireless_sources.json').read_text())
    if (out/'wireless_bom.json').exists():bom+=json.loads((out/'wireless_bom.json').read_text())
    b2path=out/'b2/bom_overrides.json'
    b2=json.loads(b2path.read_text()) if b2path.exists() else None
    if b2:
        for r in bom:
            if r['id'] in b2['items']:
                r.update(b2['items'][r['id']]);r['checked_date']=b2['checked_date']
        bom.extend(b2.get('new_items',[]))
        records=json.loads((out/'b2/resources.json').read_text())
        manifest={r['id']:r for r in json.loads((out/'b2/download_manifest.json').read_text())['files']}
        for r in records:
            sources.append(dict(id=r['id'],title=r['title'],url=r['url'],evidence='Public manufacturer document; archive/hash in research/b2/download_manifest.json',
                                verified_facts=[],checked_date=b2['checked_date'],local_file=r['file'],archive_status=manifest[r['id']]['status']))
    for r in bom:
        r.setdefault('variant_quantities',{'wifi_ble_standard':r['quantity'],'lte_counterfactual_evaluation':r['quantity']})
    b22path=out/'b22/bom_overrides.json'
    b22=json.loads(b22path.read_text()) if b22path.exists() else None
    if b22:
        for r in bom:
            if r['id'] in b22['items']:
                r.update(b22['items'][r['id']]);r['checked_date']=b22['checked_date']
        archive={r['id']:r for r in json.loads((out/'b22/download_manifest.json').read_text())['files']}
        for r in json.loads((out/'b22/resources.json').read_text()):
            sources.append(dict(id=r['id'],title=r['title'],url=r['url'],evidence='Manufacturer archive and hash in research/b22/download_manifest.json',
                                verified_facts=[],checked_date=b22['checked_date'],local_file=r['file'],archive_status=archive[r['id']]['status']))
    b23path=out/'b23/bom_overrides.json'
    b23=json.loads(b23path.read_text()) if b23path.exists() else None
    if b23:
        for r in bom:
            if r['id'] in b23['items']:
                r.update(b23['items'][r['id']]);r['checked_date']=b23['checked_date']
        archive={r['id']:r for r in json.loads((out/'b23/download_manifest.json').read_text())['files']}
        for r in json.loads((out/'b23/resources.json').read_text()):
            sources.append(dict(id=r['id'],title=r['title'],url=r['url'],evidence='Manufacturer archive and hash in research/b23/download_manifest.json; use does not imply final selection',
                                verified_facts=[],checked_date=b23['checked_date'],local_file=r['file'],archive_status=archive[r['id']]['status']))
    b23bpath=out/'b23b/bom_overrides.json'
    b23b=json.loads(b23bpath.read_text()) if b23bpath.exists() else None
    if b23b:
        for r in bom:
            if r['id'] in b23b['items']:
                r.update(b23b['items'][r['id']]);r['checked_date']=b23b['checked_date']
        archive={r['id']:r for r in json.loads((out/'b23b/download_manifest.json').read_text())['files']}
        for r in json.loads((out/'b23b/resources.json').read_text()):
            sources.append(dict(id=r['id'],title=r['title'],url=r['url'],evidence='Manufacturer archive/hash in research/b23b/download_manifest.json; B239 evaluated but not selected, B240 candidate only',
                                verified_facts=[],checked_date=b23b['checked_date'],local_file=r['file'],archive_status=archive[r['id']]['status']))
    b24path=out/'b24/bom_overrides.json'
    b24=json.loads(b24path.read_text()) if b24path.exists() else None
    if b24:
        for r in bom:
            if r['id'] in b24['items']:
                r.update(b24['items'][r['id']]);r['checked_date']=b24['checked_date']
    completion_path=out/'b2_completion/bom_overrides.json'
    completion=json.loads(completion_path.read_text()) if completion_path.exists() else None
    if completion:
        for r in bom:
            if r['id'] in completion['items']:
                r.update(completion['items'][r['id']]);r['checked_date']=completion['checked_date']
        for r in json.loads((out/'b2_completion/download_manifest.json').read_text())['files']:
            sources.append(dict(id=r['id'],title=r['title'],url=r['url'],
                                evidence=('Archived technical document/hash in research/b2_completion/download_manifest.json. '
                                          'BC04 is manufacturer-authored but hosted by a TI forum user; not current order confirmation.'),
                                verified_facts=[],checked_date=completion['checked_date'],local_file=r['file'],archive_status=r['status']))
    monitor_path=out/'charge_monitor_B2/bom_overrides.json'
    monitor=json.loads(monitor_path.read_text()) if monitor_path.exists() else None
    if monitor:
        for r in bom:
            if r['id'] in monitor['items']:
                r.update(monitor['items'][r['id']]);r['checked_date']=monitor['checked_date']
        bom.extend(monitor.get('new_items',[]))
        for r in json.loads((out/'charge_monitor_B2/download_manifest.json').read_text())['files']:
            sources.append(dict(id=r['id'],title=r['title'],url=r['url'],
                                evidence='Official TI document; archive/hash in research/charge_monitor_B2/download_manifest.json; circuit is a disconnected candidate',
                                verified_facts=[],checked_date=monitor['checked_date'],local_file=r['file'],archive_status=r['status']))
    session_path=out/'charge_session_B2/bom_overrides.json'
    session=json.loads(session_path.read_text()) if session_path.exists() else None
    if session:
        for r in bom:
            if r['id'] in session['items']:
                r.update(session['items'][r['id']]);r['checked_date']=session['checked_date']
        bom.extend(session.get('new_items',[]))
    integration_path=out/'power_integration_B2/bom_overrides.json'
    integration=json.loads(integration_path.read_text()) if integration_path.exists() else None
    if integration:
        for r in bom:
            if r['id'] in integration['items']:
                r.update(integration['items'][r['id']]);r['checked_date']=integration['checked_date']
        bom.extend(integration.get('new_items',[]))
    recovery_path=out/'recovery_B2/bom_overrides.json'
    recovery=json.loads(recovery_path.read_text()) if recovery_path.exists() else None
    if recovery:
        for r in bom:
            if r['id'] in recovery['items']:
                r.update(recovery['items'][r['id']]);r['checked_date']=recovery['checked_date']
        bom.extend(recovery.get('new_items',[]))
        for r in json.loads((out/'recovery_B2/download_manifest.json').read_text())['files']:
            sources.append(dict(id=r['id'],title=r['title'],url=r['url'],
                evidence='Official manufacturer PDF, complete range-download archive/SHA256 in research/recovery_B2/download_manifest.json; RC1 supply is standalone, sequencers are unselected alternatives',
                verified_facts=[],checked_date=recovery['checked_date'],local_file=r['file'],archive_status=r['status']))
    control_path=out/'control_domain_B2/bom_overrides.json'
    control=json.loads(control_path.read_text()) if control_path.exists() else None
    if control:
        for r in bom:
            if r['id'] in control['items']:
                r.update(control['items'][r['id']]);r['checked_date']=control['checked_date']
        bom.extend(control.get('new_items',[]))
    compact_path=out/'compact_sequencer_B2/bom_overrides.json'
    compact=json.loads(compact_path.read_text()) if compact_path.exists() else None
    if compact:
        for r in bom:
            if r['id'] in compact['items']:
                r.update(compact['items'][r['id']]);r['checked_date']=compact['checked_date']
        bom.extend(compact.get('new_items',[]))
    ps_path=out/'power_system_B2/bom_overrides.json'
    ps=json.loads(ps_path.read_text()) if ps_path.exists() else None
    if ps:
        for r in bom:
            if r['id'] in ps['items']:
                r.update(ps['items'][r['id']]);r['checked_date']=ps['checked_date']
        bom.extend(ps.get('new_items',[]))
    (out/'sources.json').write_text(json.dumps(sources,ensure_ascii=False,indent=2)+'\n')
    revision=b2['revision'] if b2 else ('P0.2-wireless' if len(bom)>len(BOM) else 'P0.1')
    if b22:revision=b22['revision']
    if b23:revision=b23['revision']
    if b23b:revision=b23b['revision']
    if b24:revision=b24['revision']
    if completion:revision=completion['revision']
    if monitor:revision=monitor['revision']
    if session:revision=session['revision']
    if integration:revision=integration['revision']
    if recovery:revision=recovery['revision']
    if control:revision=control['revision']
    if compact:revision=compact['revision']
    if ps:revision=ps['revision']
    date=b2['checked_date'] if b2 else DATE
    if completion:date=completion['checked_date']
    if monitor:date=monitor['checked_date']
    if session:date=session['checked_date']
    if integration:date=integration['checked_date']
    if recovery:date=recovery['checked_date']
    if control:date=control['checked_date']
    if compact:date=compact['checked_date']
    if ps:date=ps['checked_date']
    (out/'bom.json').write_text(json.dumps({'revision':revision,'checked_date':date,'status':'RESEARCH_BOM_NOT_PURCHASE_RELEASE','items':bom,'total_price':None,'price_note':'No fabricated prices. Null means not quoted. Evaluation quantities are not V1 population instructions.'},ensure_ascii=False,indent=2)+'\n')
    rows=[f'# Mochi {revision} 统一 BOM 与来源','',f'汇总日期：{date}；每项核对日期见JSON。只有本轮实际重核项目更新日期，其余保留原记录。这是调研 BOM，未冻结为采购清单。空价格、未定数量和未确定型号保持空值，不汇总虚假整机成本。','',
          '## 状态含义','','CANDIDATE：真实产品候选，尚未完成整机适配。MODULE_NOT_SELECTED：芯片资料不代表模块资料。ALLOCATION：CAD空间预算。BLOCKED：不满足一项已明确要求。','',
          '| ID | 标准版/4G虚拟评估数量 | 项目/候选型号 | 状态 | 已核对 | 待核对 | 采购/询价入口 | 来源 |','|---|---:|---|---|---|---|---|---|']
    for r in bom:
        link=f"[厂家入口]({r['purchase_or_inquiry_url']})" if r['purchase_or_inquiry_url'] else '未选型，暂无链接'
        qs=r['variant_quantities'];quantity=f"{qs['wifi_ble_standard']} / {qs['lte_counterfactual_evaluation']}".replace('None','待定')
        rows.append(f"| {r['id']} | {quantity} | {r['name']} / {r['manufacturer_part']} | {r['selection_status']} | {r['verified_parameters']} | {r['unresolved']} | {link} | {', '.join(r['source_ids'])} |")
    rows+=['','标准版的4G相关件数量为0；评估版的1仅表示虚拟装配。Wi-Fi/BLE均使用E01主控内置能力，不新增独立无线模块。所有预留体尺寸均不是未定厂家产品的已确认尺寸。']
    rows+=['','## 价格记录','','仅 #3006 官网单件页面显示 USD 5.95（未含运输/税费，非订单报价）。其他项目本轮未录入可靠的选项报价，统一留空。Pololu 两个页面曾出现不同价格，未将其写成已确认价格。','',
           '## 原始资料与定位','']
    for r in sources:
        rows += [f"### {r['id']} · [{r['title']}]({r['url']})",'',r['evidence'],'']+[f'- {f}' for f in r['verified_facts']]+['']
    (out/'BOM.md').write_text('\n'.join(rows)+'\n')
    print(f'{len(bom)} BOM rows, {len(sources)} sources written')

if __name__=='__main__':main()
