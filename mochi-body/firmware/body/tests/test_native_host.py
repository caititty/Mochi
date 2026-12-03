"""Body-owned host cancel/session tests. No Brain runtime or hardware execution."""
import asyncio
import copy
from datetime import datetime,timezone,timedelta
import json
import unittest
import uuid
from firmware.body.host.native import NativeBody,HostWorkPorts,Work,ProtocolFault,strict_json


def server_hello(body,**override):
    d=dict(type='hello',protocol_version='0.1-draft',transport_profile='mochi-body-v1-draft',
        device_id=body.device_id,session_id=str(uuid.uuid4()),body_context=copy.deepcopy(body.context),
        capabilities=copy.deepcopy(body.capabilities),server_time=datetime.now(timezone.utc).isoformat(),
        simulated=True,hardware_verified=False,provider_mode='llm',heartbeat_s=20,audio_envelope=None)
    d.update(override);return d


def down(body,kind,payload,turn=None,mid=None,**override):
    d=dict(protocol_version='0.1-draft',device_id=body.device_id,session_id=body.session_id,
        turn_id=turn,message_id=mid or str(uuid.uuid4()),timestamp=datetime.now(timezone.utc).isoformat(),
        simulated=True,type=kind,payload=payload)
    d.update(override);return json.dumps(d)


class NativeTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.body=NativeBody();self.hello=await self.body.begin();self.body.bind(server_hello(self.body))
        self.turn=str(uuid.uuid4())

    async def test_truthful_capabilities_and_unknown_telemetry(self):
        self.body.contract.validate('body-hello',self.hello)
        self.assertEqual(self.hello['capabilities']['actions'],[])
        self.assertFalse(self.hello['capabilities']['input_pcm'])
        self.assertEqual(self.hello['capabilities']['output_sample_rates'],[])
        status=self.body.status()['payload']
        self.assertIsNone(status['battery']['soc_percent']);self.assertIsNone(status['core_temperature_C'])
        self.assertEqual(status['lte']['state'],'not_present');self.assertTrue(status['simulated'])
        self.assertEqual(status['active_transport'],'offline')

    async def test_current_schema_rejects_original_handoff_counterexamples(self):
        for field,value in [('cancel_ack',False),('actions',['nod']),('max_action_ms',3000)]:
            d=copy.deepcopy(self.hello);d['capabilities'][field]=value
            with self.assertRaises(ProtocolFault):self.body.contract.validate('body-hello',d)

    async def test_cancel_waits_until_port_stopped_before_ack(self):
        started=asyncio.Event();release=asyncio.Event();original=self.body.ports.stop_turn
        async def slow(turn,generation):
            started.set();await release.wait();return await original(turn,generation)
        self.body.ports.stop_turn=slow
        self.body.ports.enqueue(Work('text_delta',self.turn,value='synthetic'))
        task=asyncio.create_task(self.body.handle(down(self.body,'cancel',{'scope':'turn'},self.turn)))
        await started.wait();self.assertFalse(task.done());release.set()
        reply=(await task)[0]
        self.assertFalse(self.body.ports.items);self.assertEqual(reply['type'],'cancel_ack')
        self.assertIsNone(reply['payload']['command_id']);self.assertEqual(reply['turn_id'],self.turn)

    async def test_turn_cancel_discards_late_text_and_expression(self):
        await self.body.handle(down(self.body,'text_delta',dict(text='old',sequence=0,source='mock'),self.turn))
        cancel=json.loads(down(self.body,'cancel',{'scope':'turn'},self.turn))
        ack=(await self.body.handle(json.dumps(cancel)))[0]
        self.assertEqual(ack['payload']['cancel_id'],cancel['message_id'])
        await self.body.handle(down(self.body,'text_delta',dict(text='late',sequence=1,source='mock'),self.turn))
        await self.body.handle(down(self.body,'expression',dict(name='neutral'),self.turn))
        self.assertFalse(self.body.ports.items)

    async def test_action_cancel_preserves_unrelated_playback_and_late_action_is_dropped(self):
        command=str(uuid.uuid4());other=str(uuid.uuid4())
        # Software-only synthetic future audio/action work tests queue scope,
        # not implemented PCM or actuator capabilities.
        self.body.ports.enqueue(Work('action',self.turn,command))
        self.body.ports.enqueue(Work('audio',self.turn,value='mock-buffer'))
        self.body.ports.enqueue(Work('action',self.turn,other))
        reply=(await self.body.handle(down(self.body,'cancel',{'scope':'action','command_id':command},self.turn)))[0]
        self.assertEqual(reply['payload']['command_id'],command)
        self.assertEqual([w.kind for w in self.body.ports.items],['audio','action'])
        self.assertEqual(await self.body.handle(down(self.body,'action',{'name':'wag_tail'},self.turn,command)),[])

    async def test_duplicate_cancel_resends_same_ack_without_repeating_stop(self):
        raw=down(self.body,'cancel',{'scope':'turn'},self.turn)
        first=await self.body.handle(raw);count=len(self.body.ports.stop_log)
        second=await self.body.handle(raw)
        self.assertEqual(first,second);self.assertEqual(len(self.body.ports.stop_log),count)

    async def test_stop_failure_never_acknowledges(self):
        async def fail(*_):return False
        self.body.ports.stop_turn=fail
        with self.assertRaisesRegex(ProtocolFault,'stop_failed'):
            await self.body.handle(down(self.body,'cancel',{'scope':'turn'},self.turn))
        self.assertIsNone(self.body.session_id);self.assertFalse(self.body.cancel_cache)

    async def test_invalid_action_cancel_target_closes(self):
        with self.assertRaises(ProtocolFault):await self.body.handle(down(self.body,'cancel',{'scope':'action'},self.turn))
        self.assertIsNone(self.body.session_id)

    async def test_wrong_session_stops_local_work(self):
        self.body.ports.enqueue(Work('text_delta',self.turn))
        with self.assertRaisesRegex(ProtocolFault,'session_binding'):
            await self.body.handle(down(self.body,'pong',{},session_id=str(uuid.uuid4())))
        self.assertFalse(self.body.ports.items);self.assertIsNone(self.body.session_id)

    async def test_mode_mismatch_closes(self):
        with self.assertRaisesRegex(ProtocolFault,'session_binding'):
            await self.body.handle(down(self.body,'pong',{},simulated=False))

    async def test_expired_server_message_closes(self):
        old=(datetime.now(timezone.utc)-timedelta(seconds=121)).isoformat()
        with self.assertRaisesRegex(ProtocolFault,'timestamp_window'):
            await self.body.handle(down(self.body,'pong',{},timestamp=old))

    async def test_reused_id_with_changed_payload_closes(self):
        raw=down(self.body,'text_delta',dict(text='one',sequence=0,source='mock'),self.turn)
        await self.body.handle(raw);changed=json.loads(raw);changed['payload']['text']='two'
        with self.assertRaisesRegex(ProtocolFault,'message_id_conflict'):await self.body.handle(json.dumps(changed))

    async def test_duplicate_action_never_reexecutes_or_increments_seq(self):
        raw=down(self.body,'action',{'name':'wag_tail','duration_ms':2000},self.turn)
        reply=(await self.body.handle(raw))[0]
        self.assertEqual(reply['payload']['status'],'rejected');self.assertNotIn('reason',reply['payload'])
        self.assertEqual(self.body.local_requests[0]['seq'],1)
        self.assertIsNone(self.body.local_requests[0]['angle_deg'])
        self.assertFalse(self.body.local_requests[0]['local_limits_reviewed'])
        self.assertEqual(await self.body.handle(raw),[]);self.assertEqual(self.body.seq,1)

    async def test_future_mapping_deadline_is_local_and_capped(self):
        before=self.body.now_ms()
        await self.body.handle(down(self.body,'action',{'name':'wag_tail','duration_ms':3000},self.turn))
        request=self.body.local_requests[-1]
        self.assertLessEqual(request['expires_at_device_ms']-before,2010)
        self.assertEqual(request['result'],'rejected')

    async def test_reconnect_discards_work_and_old_session(self):
        old_session=self.body.session_id;old=self.body.context.copy();oldclient=self.body.client_id
        oldframe=down(self.body,'expression',{'name':'neutral'},self.turn)
        self.body.ports.enqueue(Work('text_delta',self.turn))
        await self.body.begin();self.body.bind(server_hello(self.body))
        self.assertFalse(self.body.ports.items);self.assertNotEqual(self.body.session_id,old_session)
        self.assertEqual(old['boot_nonce'],self.body.context['boot_nonce'])
        self.assertNotEqual(old['session_nonce'],self.body.context['session_nonce'])
        self.assertGreater(self.body.epoch,old['session_epoch']);self.assertNotEqual(oldclient,self.body.client_id)
        with self.assertRaises(ProtocolFault):await self.body.handle(oldframe)

    async def test_old_cancel_cannot_ack_or_stop_new_generation_work(self):
        started=asyncio.Event();release=asyncio.Event();original=self.body.ports.stop_turn
        async def slow(turn,generation):
            started.set();await release.wait();return await original(turn,generation)
        self.body.ports.stop_turn=slow
        pending=asyncio.create_task(self.body.handle(down(self.body,'cancel',{'scope':'turn'},self.turn)))
        await started.wait();await self.body.begin();self.body.bind(server_hello(self.body))
        new_session=self.body.session_id
        self.body.ports.enqueue(Work('text_delta',self.turn,value='new generation'))
        release.set()
        with self.assertRaisesRegex(ProtocolFault,'stale_work_generation'):await pending
        self.assertEqual(self.body.session_id,new_session);self.assertEqual(len(self.body.ports.items),1)
        self.assertFalse(self.body.cancel_cache)

    async def test_no_audio_frames_or_fake_playback_ack(self):
        with self.assertRaisesRegex(ProtocolFault,'audio_not_advertised'):await self.body.handle(b'not-audio')

    async def test_unadvertised_speech_start_closes(self):
        with self.assertRaisesRegex(ProtocolFault,'audio_not_advertised'):
            await self.body.handle(down(self.body,'speech_audio',{'state':'start','codec':'pcm_s16le','sample_rate':16000},self.turn))

    async def test_tombstone_capacity_disconnects_without_evicting(self):
        for i in range(64):
            await self.body.handle(down(self.body,'cancel',{'scope':'turn'},str(uuid.uuid4())))
            if i%8==7:await asyncio.sleep(0)
        with self.assertRaisesRegex(ProtocolFault,'tombstone_capacity'):
            await self.body.handle(down(self.body,'cancel',{'scope':'turn'},str(uuid.uuid4())))
        self.assertEqual(len(self.body.closed_turns),64);self.assertIsNone(self.body.session_id)

    async def test_queue_overflow_disconnects_and_clears(self):
        self.body.ports.capacity=1
        await self.body.handle(down(self.body,'expression',{'name':'neutral'},self.turn))
        with self.assertRaisesRegex(ProtocolFault,'queue_full'):
            await self.body.handle(down(self.body,'expression',{'name':'neutral'},str(uuid.uuid4())))
        self.assertFalse(self.body.ports.items)

    async def test_text_chunks_aggregate_boundedly(self):
        for i in range(70):await self.body.handle(down(self.body,'text_delta',dict(text='x',sequence=i,source='mock'),self.turn))
        self.assertEqual(len(self.body.ports.items),1);self.assertEqual(len(self.body.ports.items[0].value),70)

    async def test_out_of_order_text_does_not_render(self):
        with self.assertRaisesRegex(ProtocolFault,'text_sequence'):
            await self.body.handle(down(self.body,'text_delta',dict(text='late',sequence=4,source='mock'),self.turn))
        self.assertFalse(self.body.ports.items)

    async def test_remote_source_and_safety_spoofing_rejected(self):
        with self.assertRaises(ProtocolFault):
            await self.body.handle(down(self.body,'action',{'name':'wag_tail','authenticated':True,'clear_hardware_trip':True},self.turn))

    async def test_owner_or_simulator_events_cannot_be_emitted(self):
        with self.assertRaisesRegex(ProtocolFault,'uplink_forbidden'):self.body.envelope('library_request',{},self.turn)

    async def test_text_input_is_explicitly_not_speech(self):
        d=self.body.text_input('synthetic text')
        self.assertFalse(d['payload']['speak']);self.assertEqual(d['type'],'text_input')

    async def test_nonfinite_duplicate_and_oversize_json_rejected(self):
        for raw in ['{"x":NaN}','{"x":1e999}','{"x":1,"x":2}','[]','{"x":"'+('a'*17000)+'"}']:
            with self.assertRaises(ProtocolFault):strict_json(raw)


if __name__=='__main__':unittest.main()
