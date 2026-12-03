#!/usr/bin/env python3
from pathlib import Path
import json,runpy
ROOT=Path(__file__).resolve().parents[1];DATE='2026-11-27'
sources=[
 ('W01','Quectel EC200U product family','https://www.quectel.com/product/lte-ec200u-series/','Official manufacturer family page; regional SKU remains open',['Cat.1 bis family; no independent BLE/Wi-Fi module is added to Mochi.']),
 ('W02','Quectel EC200U Hardware Design V1.3 CN','https://images.quectel.com/python/2023/04/Quectel_EC200U%E7%B3%BB%E5%88%97_%E7%A1%AC%E4%BB%B6%E8%AE%BE%E8%AE%A1%E6%89%8B%E5%86%8C_V1.3.pdf','Official PDF archived; printed pp14,35-40,45,70,83-85; archive manifest includes SHA-256',
  ['Module 28x31x2.4 mm nominal; tolerances +/-0.15,+/-0.15,+/-0.2 mm. LCC/LGA, no mounting screws.',
   'VBAT 3.3-4.3V, nominal 3.8V. Section5.2: supply capability >=2A for LTE-only, >=3A for GSM-capable version.',
   'Main UART 1.8V; PWRKEY requires its own open-drain/domain review. Recommended 3mm repair spacing to neighbours.',
   'Regional/firmware-specific current, bands and boot/shutdown must be matched before selection.']),
 ('W03','ESP-IDF Unified Provisioning','https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/provisioning/provisioning.html','Official docs resolved to v6.1.1; inspected 2026-11-27',['Security2 uses SRP6a and AES-GCM; credential bootstrap and phone SDK integration not implemented.']),
 ('W04','ESP-IDF6.0 provisioning migration','https://docs.espressif.com/projects/esp-idf/en/latest/esp32s3/migration-guides/release-6.x/6.0/provisioning.html','Official migration guide',['wifi_provisioning moved out of IDF and renamed network_provisioning, with API changes.']),
 ('W05','ESP-IDF protocomm','https://docs.espressif.com/projects/esp-idf/en/v6.1.1/esp32s3/api-reference/provisioning/protocomm.html','Official API docs',['Application-level secure sessions; do not confuse them with BLE bonding or ownership.']),
 ('W06','ESP-IDF NimBLE APIs','https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-reference/bluetooth/nimble/index.html','Official host API documentation',['Reference for persistent management GATT; target build and real BLE tests outstanding.']),
 ('W07','ESP32-S3 RF coexistence','https://docs.espressif.com/projects/esp-idf/en/stable/esp32s3/api-guides/coexist.html','Official RF coexistence guide',['Wi-Fi/BLE share the radio; concurrent operation is scheduled and does not guarantee voice latency.']),
 ('W08','ESP WebSocket Client','https://docs.espressif.com/projects/esp-protocols/esp_websocket_client/docs/latest/index.html','Official ESP-Protocols API',['WSS/TLS support; certificate/hostname validation and explicit reconnection policy required.']),
 ('W09','Espressif esp_modem','https://components.espressif.com/components/espressif/esp_modem','Official component registry; v2.1.0 observed',['AT/PPP component with hardware flow-control examples. EC200U-specific DCE/firmware support is not assumed.']),
 ('W10','Wokwi ESP32 Simulation','https://docs.wokwi.com/guides/esp32','Official supported-peripheral table',['Wi-Fi supported in simulator, Bluetooth marked not implemented; this cannot certify BLE or LTE radio behavior.'])]
data=[{'id':i,'title':t,'url':u,'evidence':e,'verified_facts':facts,'checked_date':DATE} for i,t,u,e,facts in sources]
(ROOT/'research/wireless_sources.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
item=runpy.run_path(str(ROOT/'scripts/research_catalog.py'))['item']
rows=[]
def add(id,name,part,verified,unknown,source=(),url=None,standard=0,evaluation=1):
    r=item(id,name,part,standard,'RESERVATION_ONLY_NOT_PURCHASE_RELEASE',verified,unknown,url,list(source))
    r['variant_quantities']={'wifi_ble_standard':standard,'lte_counterfactual_evaluation':evaluation}
    r['population_note']='Evaluation quantity is virtual only; V1 does not install LTE parts.'
    rows.append(r)
add('E16','机芯温度传感器','TBD; independent local mechanism temperature sensor','新增本地热点测温需求；6×6×2mm仅PCB预算','芯片/NTC型号、位置、校准、响应和故障检测未定；ESP内部温度不替代电池NTC',standard=1)
add('X01','LTE Cat.1 bis模块','Quectel EC200U family; regional SKU TBD','裸件28×31×2.4mm；VBAT3.3–4.3V；UART1.8V','地区/运营商/频段、LTE-only或GSM版本、AT/PPP固件、实际功耗与认证未冻结',['W01','W02'],'https://www.quectel.com/product/lte-ec200u-series/')
add('X02','4G自定义载板','Mochi carrier space budget, not an existing board','45×44×1.6mm预算；项目自定4个2.4mm通孔','完整PCB/原理图、SI/PI/EMI、可制造性、板厚及完整最大装配未定',['W02'])
add('X03','Nano SIM卡座','TBD','15×17×2.5mm空间预算；SIM接EC200U USIM接口','真实卡座型号、触点/卡检测、弹出机构、插拔公差、ESD与卡运动路线',['W02'])
add('X04','LTE FPC天线','TBD','仅预留55×18×0.5mm辐射体预算','覆盖频段/地平面/贴附/人体/毛绒影响与真实厂商净空、匹配、TRP/TIS均未核实；预算不是已选天线')
add('X05','独立3.8V电源与负载开关','Buck-boost + switch/current/temperature inhibit TBD','独立可关闭；LTE-only供电能力至少2A，GSM版本至少3A','具体IC/磁件/去耦、低电压输入、瞬态、限流、硬件关断与热布局；不引用额定值作持续能力承诺',['W02'])
add('X06','UART电平转换及控制','1.8↔3.3V translators, open-drain controls TBD','TX/RX/RTS/CTS/DTR/RI/STATUS、PWRKEY/RESET接口预留','Ioff/OE/反向供电、1.8V参考上电时序、真实GPIO与逻辑接头未选',['W02'])
add('X07','SIM/RF接口与保护','SIM ESD, 50-ohm RF matching/connector TBD','按模块硬件手册预留保护和射频链路','器件、PCB堆叠/阻抗、RF连接器型号与损耗未定',['W02'])
add('X08','LTE同轴线及天线固定','TBD','初始左侧路由与麦克风/功放/触摸部件冲突；另建右前路由预算复核','弯曲半径、线长、连接器高度、应力释放与隔离距离需真实天线资料')
add('X09','可断开扩展服务线束','Logic/power harness TBD','UART与控制分组；电源与逻辑线束分开预留','接头型号/电流/极性/工具路径/盲插防错未冻结')
add('X10','载板支架及固定件','Mochi P0.2 LTE bracket concept','支架CAD/STL及四孔方案已生成','与主骨架连接、螺钉长度/插入深度、强度与装配扭矩未发布')
(ROOT/'research/wireless_bom.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n')
print(f'{len(rows)} supplemental BOM rows and {len(data)} wireless sources')
