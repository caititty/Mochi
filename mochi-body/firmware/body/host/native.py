"""Pinned Brain 0.7.3 protocol, bounded host queues and cancellation barriers.

The host profile has NO motor, microphone or speaker capability. WorkPorts are
local software buffers; implementing their stop contract on ESP32 is separate.
"""
from collections import OrderedDict
from dataclasses import dataclass,replace
from datetime import datetime,timezone,timedelta
import copy
import hashlib
import json
import math
from pathlib import Path
import re
import secrets
import time
import uuid
from jsonschema import Draft202012Validator,FormatChecker

ROOT=Path(__file__).resolve().parents[3]
REFERENCE=ROOT/'protocol/brain_073_reference'
VERSION='body-host/0.1.0'
MAX_JSON=16384


class ProtocolFault(Exception):
    """Stable public error code; never includes credentials or raw peer data."""


def strict_json(raw):
    if not isinstance(raw,str) or len(raw.encode('utf-8'))>MAX_JSON:raise ProtocolFault('json_size')
    def pairs(items):
        d={}
        for k,v in items:
            if k in d:raise ProtocolFault('duplicate_key')
            d[k]=v
        return d
    def constant(_):raise ProtocolFault('nonfinite_number')
    try:
        d=json.loads(raw,object_pairs_hook=pairs,parse_constant=constant)
        def finite(v):
            if isinstance(v,float) and not math.isfinite(v):raise ProtocolFault('nonfinite_number')
            if isinstance(v,dict):
                for x in v.values():finite(x)
            elif isinstance(v,list):
                for x in v:finite(x)
        finite(d)
        if not isinstance(d,dict):raise ProtocolFault('json_object_required')
        return d
    except (ValueError,RecursionError,UnicodeError) as e:raise ProtocolFault('invalid_json') from None


def uid(value):
    try:return str(uuid.UUID(value))
    except (ValueError,TypeError,AttributeError):raise ProtocolFault('uuid') from None


def timestamp(value):
    try:
        d=datetime.fromisoformat(value.replace('Z','+00:00'))
        if d.tzinfo is None or d.utcoffset() is None:raise ValueError()
        return d.astimezone(timezone.utc)
    except (ValueError,TypeError,AttributeError):raise ProtocolFault('timestamp') from None


class Contract:
    def __init__(self):
        manifest=json.loads((REFERENCE/'manifest.json').read_text())
        for r in manifest['files']:
            if hashlib.sha256((ROOT/r['file']).read_bytes()).hexdigest()!=r['sha256']:
                raise ProtocolFault('reference_changed')
        self.schemas={n:Draft202012Validator(json.loads((REFERENCE/(n+'.schema.json')).read_text()),
                     format_checker=FormatChecker()) for n in ['body-hello','body-status','uplink','downlink']}

    def validate(self,kind,data):
        if not self.schemas[kind].is_valid(data):raise ProtocolFault('schema_'+kind)


@dataclass(frozen=True)
class Work:
    kind:str
    turn_id:str
    command_id:str|None=None
    value:str=''
    generation:int|None=None


class HostWorkPorts:
    """Software buffers only. Stop success is checked before cancellation ACK."""
    def __init__(self,capacity=64):
        self.capacity=capacity;self.items=[];self.stop_log=[];self.generation=0

    def enqueue(self,work):
        if work.generation is None:work=replace(work,generation=self.generation)
        if work.kind=='text_delta':
            for index,old in enumerate(self.items):
                if old.kind==work.kind and old.turn_id==work.turn_id and old.generation==work.generation:
                    text=old.value+work.value
                    if len(text.encode('utf-8'))>MAX_JSON:raise ProtocolFault('text_buffer_full')
                    self.items[index]=replace(work,value=text);return
        if len(self.items)>=self.capacity:raise ProtocolFault('queue_full')
        self.items.append(work)

    async def stop_turn(self,turn,generation):
        self.items[:]=[w for w in self.items if not(w.turn_id==turn and w.generation==generation)]
        self.stop_log.append(('turn',turn,None,generation))
        return not any(w.turn_id==turn and w.generation==generation for w in self.items)

    async def stop_action(self,turn,command,generation):
        self.items[:]=[w for w in self.items if not(w.kind=='action' and w.turn_id==turn and w.command_id==command and w.generation==generation)]
        self.stop_log.append(('action',turn,command,generation))
        return not any(w.kind=='action' and w.turn_id==turn and w.command_id==command and w.generation==generation for w in self.items)

    async def stop_all(self):
        self.items.clear();self.stop_log.append(('all',None,None));return True


class NativeBody:
    """Only a verified WSS caller should bind this private session instance.

    Sequence/deadline records are a proposed bridge, NOT a Python replacement
    for the target ControlGate. Every physical action is rejected before mapping.
    """
    def __init__(self,device_id='body:host-fixture',ports=None,clock=time.monotonic):
        if not re.fullmatch(r'body:[a-zA-Z0-9_.:-]+',device_id) or len(device_id)>64:raise ProtocolFault('device_id')
        self.contract=Contract();self.device_id=device_id;self.ports=ports or HostWorkPorts();self.clock=clock
        self.started=clock();self.boot_nonce=secrets.token_hex(16);self.epoch=0;self.context=None
        self.session_id=None;self.client_id=None;self.seq=0;self.provider_mode=None
        self.server_anchor=None;self.mono_anchor=None
        self.closed_turns=set();self.closed_actions=set();self.seen=OrderedDict();self.cancel_cache={};self.text_sequence={}
        self.diagnostics=[];self.local_requests=[]
        self.capabilities=dict(actions=[],expressions=['neutral'],input_text=True,touch_areas=[],
            audio_envelope=None,input_pcm=False,output_sample_rates=[],max_action_ms=2000,
            max_intensity=0,max_json_bytes=MAX_JSON,max_pcm_bytes=1920,cancel_ack=True)

    async def begin(self):
        await self.disconnect()
        self.epoch+=1
        self.ports.generation=self.epoch
        self.context=dict(boot_nonce=self.boot_nonce,session_nonce=secrets.token_hex(16),session_epoch=self.epoch)
        self.client_id=str(uuid.uuid4());self.seq=0
        self.closed_turns.clear();self.closed_actions.clear();self.seen.clear();self.cancel_cache.clear()
        self.text_sequence.clear()
        self.local_requests.clear();self.diagnostics.clear()
        return dict(type='hello',protocol_version='0.1-draft',transport_profile='mochi-body-v1-draft',
            device_id=self.device_id,firmware_version=VERSION,body_context=copy.deepcopy(self.context),
            capabilities=copy.deepcopy(self.capabilities))

    async def disconnect(self):
        self.session_id=None;self.provider_mode=None;self.server_anchor=None;self.mono_anchor=None
        if not await self.ports.stop_all():raise ProtocolFault('stop_failed')

    def bind(self,hello):
        if self.context is None:raise ProtocolFault('no_local_context')
        required={'type','protocol_version','transport_profile','device_id','session_id','body_context',
                  'capabilities','server_time','simulated','hardware_verified','provider_mode','heartbeat_s','audio_envelope'}
        if not required<=hello.keys() or 'library_token' in hello:raise ProtocolFault('hello_fields')
        if (hello['type']!='hello' or hello['protocol_version']!='0.1-draft' or
            hello['transport_profile']!='mochi-body-v1-draft' or hello['device_id']!=self.device_id or
            hello['body_context']!=self.context or hello['capabilities']!=self.capabilities or
            hello['simulated'] is not True or hello['hardware_verified'] is not False or
            hello['audio_envelope'] is not None or hello['provider_mode'] not in ['mock','llm','http']):
            raise ProtocolFault('hello_binding')
        if hello['heartbeat_s']!=20:raise ProtocolFault('heartbeat_contract')
        self.server_anchor=timestamp(hello['server_time']);self.mono_anchor=self.clock()
        self.session_id=uid(hello['session_id']);self.provider_mode=hello['provider_mode']

    def now_ms(self):return int((self.clock()-self.started)*1000)

    def envelope(self,kind,payload,turn=None):
        if self.session_id is None:raise ProtocolFault('not_connected')
        now=self.server_anchor+timedelta(seconds=self.clock()-self.mono_anchor)
        d=dict(protocol_version='0.1-draft',device_id=self.device_id,session_id=self.session_id,
            turn_id=turn,message_id=str(uuid.uuid4()),timestamp=now.isoformat(),type=kind,payload=payload)
        # Deliberate device credential allowlist, even if the shared schema has
        # simulator/owner fields. There is no generic arbitrary-uplink function.
        if kind not in ['body_status','cancel_ack','action_result','text_input','ping']:raise ProtocolFault('uplink_forbidden')
        self.contract.validate('uplink',d);return d

    def status(self):
        # Host transport is not ESP32 Wi-Fi; unknown hardware stays unknown.
        d=json.loads((ROOT/'protocol/body/status.example.json').read_text())
        d.update(**self.context,uptime_ms=self.now_ms(),firmware_version=VERSION,simulated=True)
        d['wifi']['state']='disabled';d['active_transport']='offline'
        self.contract.validate('body-status',d)
        return self.envelope('body_status',d)

    def text_input(self,text,turn=None):return self.envelope('text_input',dict(text=text,speak=False),turn or str(uuid.uuid4()))

    def _diagnose(self,code):
        self.diagnostics.append(code);self.diagnostics[:]=self.diagnostics[-64:]

    async def handle(self,raw):
        generation=(self.session_id,self.epoch)
        try:return await self._handle(raw,generation)
        except Exception:
            if generation==(self.session_id,self.epoch):await self.disconnect()
            raise

    async def _handle(self,raw,generation):
        if self.session_id is None:raise ProtocolFault('not_connected')
        if isinstance(raw,bytes):raise ProtocolFault('audio_not_advertised')
        d=strict_json(raw);self.contract.validate('downlink',d)
        if not {'protocol_version','message_id','timestamp','turn_id'}<=d.keys():raise ProtocolFault('envelope_fields')
        uid(d['message_id'])
        if d['turn_id'] is not None:uid(d['turn_id'])
        if d['device_id']!=self.device_id or d['session_id']!=self.session_id or d['simulated'] is not True:raise ProtocolFault('session_binding')
        local_wall=self.server_anchor+timedelta(seconds=self.clock()-self.mono_anchor)
        if abs((timestamp(d['timestamp'])-local_wall).total_seconds())>120:raise ProtocolFault('timestamp_window')
        mid=d['message_id'];digest=hashlib.sha256(raw.encode()).hexdigest()
        if mid in self.seen:
            if self.seen[mid]!=digest:raise ProtocolFault('message_id_conflict')
            return [copy.deepcopy(self.cancel_cache[mid])] if mid in self.cancel_cache else []
        self.seen[mid]=digest
        if len(self.seen)>256:self.seen.popitem(last=False)
        turn=d['turn_id'];kind=d['type'];p=d['payload']
        if kind=='cancel':
            if turn is None:raise ProtocolFault('cancel_turn')
            scope=p.get('scope','turn');command=p.get('command_id')
            if (scope=='turn' and command is not None) or (scope=='action' and command is None):raise ProtocolFault('cancel_target')
            # Bound lifetime tombstones by disconnecting, NEVER evicting them
            # and making a late cancelled turn executable again.
            if len(self.closed_turns)+len(self.closed_actions)>=64 or len(self.cancel_cache)>=64:raise ProtocolFault('tombstone_capacity')
            if scope=='turn':
                self.closed_turns.add(turn);stopped=await self.ports.stop_turn(turn,generation[1])
            else:
                self.closed_actions.add((turn,command));stopped=await self.ports.stop_action(turn,command,generation[1])
            if generation!=(self.session_id,self.epoch):raise ProtocolFault('stale_work_generation')
            if not stopped:raise ProtocolFault('stop_failed')
            ack=self.envelope('cancel_ack',dict(cancel_id=mid,scope=scope,command_id=command),turn)
            self.cancel_cache[mid]=ack;return [ack]
        if turn in self.closed_turns:
            self._diagnose('late_cancelled_turn');return []
        if kind=='action':
            if (turn,mid) in self.closed_actions:
                self._diagnose('late_cancelled_action');return []
            self.seq+=1
            if self.seq>4294967295:raise ProtocolFault('sequence_exhausted')
            duration=p.get('duration_ms',500)
            record=dict(command_id=mid,turn_id=turn,seq=self.seq,epoch=self.epoch,
                expires_at_device_ms=self.now_ms()+min(duration,2000),source='verified_host_WSS',
                angle_deg=None,local_limits_reviewed=False,result='rejected')
            self.local_requests.append(record);self.local_requests[:]=self.local_requests[-64:]
            self._diagnose('motion_not_advertised_and_limits_unreviewed')
            return [self.envelope('action_result',dict(command_id=mid,status='rejected'),turn)]
        if kind in ['text_delta','expression']:
            if turn is None:raise ProtocolFault('work_turn')
            if kind=='text_delta':
                if turn not in self.text_sequence and len(self.text_sequence)>=64:raise ProtocolFault('text_turn_capacity')
                if p['sequence']!=self.text_sequence.get(turn,0):raise ProtocolFault('text_sequence')
                self.text_sequence[turn]=p['sequence']+1
            if kind=='expression' and p['name'] not in self.capabilities['expressions']:
                self._diagnose('expression_not_advertised');return []
            self.ports.enqueue(Work(kind,turn,value=p.get('text',p.get('name',''))))
        elif kind=='speech_audio':raise ProtocolFault('audio_not_advertised')
        return []
