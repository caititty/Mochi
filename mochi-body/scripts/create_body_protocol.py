#!/usr/bin/env python3
"""Draft management contract, separate from the existing Brain 0.1 draft."""
import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
P=ROOT/'protocol/body';P.mkdir(parents=True,exist_ok=True)

def closed(props, required=None):return {'type':'object','properties':props,'required':list(props) if required is None else required,'additionalProperties':False}
def nullable(s):return {'anyOf':[s,{'type':'null'}]}
num={'type':'number','minimum':-40,'maximum':125}
uint={'type':'integer','minimum':0,'maximum':9007199254740991}
common={'protocol_version':{'const':'body-mgmt/0.2-draft'},'boot_nonce':{'type':'string','pattern':'^[0-9a-f]{32}$'},
        'session_nonce':{'type':'string','pattern':'^[0-9a-f]{32}$'},'session_epoch':{'type':'integer','minimum':1,'maximum':9007199254740991},
        'seq':{'type':'integer','minimum':1,'maximum':4294967295},'expires_at_device_ms':uint}
payloads={'sleep':closed({}),'stop':closed({}),
          'set_volume':closed({'percent':{'type':'integer','minimum':0,'maximum':100}}),
          'set_brightness':closed({'percent':{'type':'integer','minimum':0,'maximum':100}}),
          'wag_tail':closed({'angle_deg':{'type':'number','minimum':-25,'maximum':25},'duration_ms':{'type':'integer','minimum':1,'maximum':2000}})}
command={'$schema':'https://json-schema.org/draft/2020-12/schema','$id':'urn:mochi:body:management-command:0.2',
         'description':'Draft limits are request ceilings, NOT reviewed physical safety thresholds. Device can reject tighter.',
         'oneOf':[closed({**common,'op':{'const':op},'payload':payload}) for op,payload in payloads.items()]}
wifi=closed({'state':{'enum':['disabled','unprovisioned','connecting','connected','no_internet','error']},
             'rssi_dbm':nullable({'type':'integer','minimum':-200,'maximum':0}),
             'profile_type':{'enum':['home','phone_hotspot','unknown']}})
lte=closed({'state':{'enum':['not_present','powered_off','registering','connected','denied','fault']},
            'rat':nullable({'enum':['LTE','GSM']}),'rssi_dbm':nullable({'type':'number'}),
            'rsrp_dbm':nullable({'type':'number'}),'rsrq_db':nullable({'type':'number'}),'sinr_db':nullable({'type':'number'})})
battery=closed({'soc_percent':nullable({'type':'number','minimum':0,'maximum':100}),
                'charging_state':{'enum':['unknown','not_charging','charging','done','fault']},
                'temperature_C':nullable(num),'sample_age_ms':nullable(uint)})
event=closed({'event_id':uint,'code':{'enum':['battery_hot','core_hot','sensor_invalid','overcurrent','actuator_jam','low_battery','hardware_trip']},
              'latched':{'type':'boolean'},'device_time_ms':uint})
status=closed({'protocol_version':{'const':'body-mgmt/0.2-draft'},'boot_nonce':common['boot_nonce'],
               'session_nonce':common['session_nonce'],'session_epoch':common['session_epoch'],'uptime_ms':uint,
               'battery':battery,'core_temperature_C':nullable(num),'core_sample_age_ms':nullable(uint),
               'wifi':wifi,'lte':lte,'active_transport':{'enum':['offline','wifi','lte']},
               'device_state':{'enum':['booting','idle','listening','speaking','sleep_pending','fault']},
               'requested_volume_percent':{'type':'integer','minimum':0,'maximum':100},
               'applied_volume_percent':{'type':'integer','minimum':0,'maximum':100},
               'requested_brightness_percent':{'type':'integer','minimum':0,'maximum':100},
               'applied_brightness_percent':{'type':'integer','minimum':0,'maximum':100},
               'firmware_version':{'type':'string','maxLength':64},'safety_latched':{'type':'boolean'},
               'safety_events':{'type':'array','maxItems':8,'items':event},'safety_events_dropped':uint,
               'action':closed({'state':{'enum':['idle','accepted','running','completed','rejected','cancelled','fault']},
                                'source':nullable({'enum':['ble','brain']}),'seq':nullable(common['seq']),
                                'command_id':nullable({'type':'string','format':'uuid'})}),
               'simulated':{'type':'boolean'}})
status.update({'$schema':'https://json-schema.org/draft/2020-12/schema','$id':'urn:mochi:body:status:0.2'})
chars=[('a101','status','Read,Notify','设备全量状态快照'),('a102','applied_settings','Read,Notify','请求值与本地限幅后的音量/亮度'),
       ('a103','control_request','Write with response','经分片的严格命令对象；仅此入口接受控制'),
       ('a104','command_result','Read,Indicate','已接收/拒绝/执行进度和结果，不能用ATT写成功替代执行成功'),
       ('a105','safety_events','Read,Indicate','最近8条事件、丢失计数及锁存态'),
       ('a106','owner_status','Read','所有权状态；绑定走protocomm安全端点，不写明文所有权标志'),
       ('a107','capabilities_session','Read','功能、协议版本、boot/session随机量、设备单调时钟和本地已审阅状态')]
uuid=lambda suffix:f'7835{suffix}-6fe9-4b08-9af4-a864d40c0020'
gatt={'version':'body-mgmt/0.2-draft','uuid_status':'project-assigned 128-bit UUIDs, not Bluetooth SIG assigned characteristics',
      'service_uuid':uuid('a100'),'characteristics':[{'name':n,'uuid':uuid(s),'properties':props,'description':d,'access':'encrypted + authenticated + bound owner'} for s,n,props,d in chars],
      'sig_services':[{'service':'180A','characteristic':'2A26','name':'Firmware Revision String','access':'minimal public version only'},
                      {'service':'180F','characteristic':'2A19','name':'Battery Level','access':'authenticated owner; unknown uses ATT not-ready, never false 0%'}],
      'framing':{'header':'<HHBBH','header_bytes':8,'fields':['message_id_u16','stream_u16','chunk_index_u8','chunk_count_u8','total_bytes_u16'],
                 'max_message_bytes':2048,'max_control_json_bytes':512,'min_att_mtu':23,'max_att_mtu':247,'assembly_timeout_ms':2000,
                 'ordering':'one message per connection/stream at a time; duplicate/interleave/out-of-order rejected'}}
gatt['framing']['streams']={'status':1,'control_request':2,'command_result':3,'safety_events':4,'other_authenticated_reads':5}
example={'protocol_version':'body-mgmt/0.2-draft','boot_nonce':'0'*32,'session_nonce':'1'*32,'session_epoch':1,'uptime_ms':1000,
         'battery':{'soc_percent':None,'charging_state':'unknown','temperature_C':None,'sample_age_ms':None},
         'core_temperature_C':None,'core_sample_age_ms':None,'wifi':{'state':'unprovisioned','rssi_dbm':None,'profile_type':'unknown'},
         'lte':{'state':'not_present','rat':None,'rssi_dbm':None,'rsrp_dbm':None,'rsrq_db':None,'sinr_db':None},
         'active_transport':'offline','device_state':'idle','requested_volume_percent':50,'applied_volume_percent':0,
         'requested_brightness_percent':50,'applied_brightness_percent':0,'firmware_version':'P0.2-host-design',
         'safety_latched':False,'safety_events':[],'safety_events_dropped':0,'action':{'state':'idle','source':None,'seq':None,'command_id':None},'simulated':True}
cmd={**{k:example[k] for k in ['protocol_version','boot_nonce','session_nonce','session_epoch']},'seq':1,'expires_at_device_ms':2000,
     'op':'wag_tail','payload':{'angle_deg':15,'duration_ms':500}}
for name,data in [('command.schema.json',command),('status.schema.json',status),('gatt.json',gatt),('status.example.json',example),('command.example.json',cmd)]:
    (P/name).write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n')
table=['# BLE GATT 字段索引（由脚本生成）','',f"服务 UUID：`{gatt['service_uuid']}`。完整语义见 `docs/BLE_interface.md`。",'',
       '| 特征 | UUID | 属性 | 说明 |','|---|---|---|---|']
for r in gatt['characteristics']:table.append(f"| {r['name']} | `{r['uuid']}` | {r['properties']} | {r['description']} |")
(P/'GATT_index.md').write_text('\n'.join(table)+'\n')
print('Body management schemas, GATT metadata and simulated examples written.')
