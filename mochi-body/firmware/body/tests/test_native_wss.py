"""Real loopback TLS/WS against a Body-owned mock peer, never Brain's service."""
import asyncio
from datetime import datetime,timezone
import json
from pathlib import Path
import secrets
import ssl
import subprocess
import tempfile
import unittest
import uuid
from unittest.mock import patch
from aiohttp import web,WSMsgType
from firmware.body.host.native import NativeBody,Work,ProtocolFault
from firmware.body.host.wss_client import WssBodyClient,verified_context

ROOT=Path(__file__).resolve().parents[3]


class WssTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        base=ROOT/'tmp/body-host';base.mkdir(parents=True,exist_ok=True)
        cls.temp=tempfile.TemporaryDirectory(prefix='tls-',dir=base);cls.certdir=Path(cls.temp.name)
        def openssl(*args):subprocess.run(['openssl',*args],cwd=cls.certdir,check=True,capture_output=True,timeout=20)
        openssl('req','-x509','-newkey','rsa:2048','-nodes','-keyout','ca.key','-out','ca.pem','-days','1','-subj','/CN=Body Fixture CA')
        openssl('req','-new','-newkey','rsa:2048','-nodes','-keyout','server.key','-out','server.csr','-subj','/CN=127.0.0.1')
        (cls.certdir/'extensions.txt').write_text('subjectAltName=IP:127.0.0.1\nbasicConstraints=critical,CA:FALSE\nkeyUsage=digitalSignature,keyEncipherment\nextendedKeyUsage=serverAuth\n')
        openssl('x509','-req','-in','server.csr','-CA','ca.pem','-CAkey','ca.key','-CAcreateserial','-out','server.pem','-days','1','-extfile','extensions.txt')

    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()

    async def asyncSetUp(self):
        self.key=secrets.token_urlsafe(32);self.mode='normal';self.requests=0;self.redirect_hits=0
        self.headers_seen=[];self.contexts=[];self.statuses=[];self.uplinks=[];self.server_ws=None
        self.ack_event=asyncio.Event();self.status_event=asyncio.Event()
        loop=asyncio.get_running_loop();self.previous_handler=loop.get_exception_handler();self.unexpected_async=[]
        def errors(loop,context):
            expected_negative=self._testMethodName in ['test_untrusted_ca_rejected','test_wrong_hostname_rejected']
            if expected_negative and isinstance(context.get('exception'),ConnectionResetError):return
            self.unexpected_async.append(context.get('message','async error'))
            loop.default_exception_handler(context)
        loop.set_exception_handler(errors)
        app=web.Application();app.router.add_get('/ws/body',self.peer);app.router.add_get('/redirect-target',self.target)
        self.runner=web.AppRunner(app,access_log=None);await self.runner.setup()
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.minimum_version=ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(self.certdir/'server.pem',self.certdir/'server.key')
        site=web.TCPSite(self.runner,'127.0.0.1',0,ssl_context=ctx);await site.start()
        self.url=f'wss://127.0.0.1:{self.runner.addresses[0][1]}/ws/body'
        self.ca=str(self.certdir/'ca.pem');self.client=WssBodyClient(NativeBody('body:software-test'))

    async def asyncTearDown(self):
        await self.client.close();await self.runner.cleanup()
        await asyncio.sleep(0)
        asyncio.get_running_loop().set_exception_handler(self.previous_handler)
        self.assertFalse(self.unexpected_async)

    async def target(self,request):
        self.redirect_hits+=1;return web.Response(text='must not be reached')

    def frame(self,sid,device,kind,payload,turn):
        return dict(protocol_version='0.1-draft',device_id=device,session_id=sid,turn_id=turn,
            message_id=str(uuid.uuid4()),timestamp=datetime.now(timezone.utc).isoformat(),simulated=True,type=kind,payload=payload)

    async def peer(self,request):
        self.requests+=1
        if self.mode=='redirect':raise web.HTTPFound('/redirect-target')
        if request.headers.get('Authorization')!='Bearer '+self.key:raise web.HTTPUnauthorized()
        self.headers_seen.append(dict(origin_present='Origin' in request.headers,query_present=bool(request.query_string),
            device_id=request.headers.get('Device-Id'),client_id=request.headers.get('Client-Id')))
        ws=web.WebSocketResponse(max_msg_size=16384);await ws.prepare(request);self.server_ws=ws
        msg=await ws.receive(timeout=2);hello=json.loads(msg.data)
        self.client.body.contract.validate('body-hello',hello)
        self.contexts.append(hello['body_context']);sid=str(uuid.uuid4());device=hello['device_id']
        response=dict(type='hello',protocol_version='0.1-draft',transport_profile='mochi-body-v1-draft',
            device_id=device,session_id=sid,body_context=hello['body_context'],capabilities=hello['capabilities'],
            server_time=datetime.now(timezone.utc).isoformat(),simulated=True,hardware_verified=False,
            provider_mode='llm',heartbeat_s=20,audio_envelope=None)
        if self.mode=='wrong_hello':response['body_context']={**hello['body_context'],'session_epoch':999}
        await ws.send_json(response)
        if self.mode=='frames':
            self.oldturn=str(uuid.uuid4());self.newturn=str(uuid.uuid4())
            for kind,payload,turn in [
                ('text_delta',dict(text='old synthetic',sequence=0,source='mock'),self.oldturn),
                ('cancel',dict(scope='turn'),self.oldturn),
                ('text_delta',dict(text='late synthetic',sequence=1,source='mock'),self.oldturn),
                ('expression',dict(name='neutral'),self.newturn)]:
                await ws.send_json(self.frame(sid,device,kind,payload,turn))
        elif self.mode=='binary':await ws.send_bytes(b'disallowed-pcm')
        async for msg in ws:
            if msg.type!=WSMsgType.TEXT:continue
            d=json.loads(msg.data);self.client.body.contract.validate('uplink',d);self.uplinks.append(d)
            if d['type']=='cancel_ack':self.ack_event.set()
            elif d['type']=='body_status':self.statuses.append(d['payload']);self.status_event.set()
            elif d['type']=='text_input':
                await ws.send_json(self.frame(sid,device,'text_delta',dict(text='mock peer response',sequence=0,source='mock'),d['turn_id']))
        return ws

    async def connect(self):await self.client.connect(self.url,self.key,cafile=self.ca)

    async def test_verified_wss_headers_and_unknown_status(self):
        await self.connect();await self.client.send(self.client.body.status());await asyncio.wait_for(self.status_event.wait(),1)
        self.assertEqual(self.headers_seen[0]['device_id'],'body:software-test')
        self.assertFalse(self.headers_seen[0]['origin_present']);self.assertFalse(self.headers_seen[0]['query_present'])
        self.assertIsNone(self.statuses[0]['battery']['soc_percent']);self.assertTrue(self.statuses[0]['simulated'])

    async def test_cancel_ack_and_late_frame_isolation_over_tls(self):
        self.mode='frames';await self.connect()
        for _ in range(4):self.assertTrue(await self.client.receive_once())
        await asyncio.wait_for(self.ack_event.wait(),1)
        self.assertEqual([w.turn_id for w in self.client.body.ports.items],[self.newturn])
        self.assertEqual(self.uplinks[0]['type'],'cancel_ack')

    async def test_untrusted_ca_rejected(self):
        with self.assertRaisesRegex(ProtocolFault,'certificate_validation_failed'):
            await self.client.connect(self.url,self.key)
        self.assertIsNone(self.client.body.session_id)

    async def test_wrong_hostname_rejected(self):
        with self.assertRaisesRegex(ProtocolFault,'certificate_validation_failed'):
            await self.client.connect(self.url.replace('127.0.0.1','localhost'),self.key,cafile=self.ca)

    async def test_device_key_still_required_after_tls(self):
        with self.assertRaisesRegex(ProtocolFault,'wss_connect_failed'):
            await self.client.connect(self.url,'wrong-fixture-key',cafile=self.ca)
        self.assertFalse(self.contexts)

    async def test_plaintext_and_query_urls_are_rejected_before_network(self):
        for url in [self.url.replace('wss:','ws:'),self.url+'?token=not-allowed',self.url.replace('/ws/body','/ws/device')]:
            with self.assertRaises(ProtocolFault):await self.client.connect(url,self.key,cafile=self.ca)
        self.assertEqual(self.requests,0)

    async def test_redirect_is_not_followed(self):
        self.mode='redirect'
        with self.assertRaisesRegex(ProtocolFault,'redirect_forbidden'):await self.connect()
        self.assertEqual(self.redirect_hits,0)

    async def test_wrong_hello_context_does_not_bind(self):
        self.mode='wrong_hello'
        with self.assertRaisesRegex(ProtocolFault,'hello_binding'):await self.connect()
        self.assertIsNone(self.client.body.session_id)

    async def test_unadvertised_binary_closes_and_stops_work(self):
        self.mode='binary';await self.connect();self.client.body.ports.enqueue(Work('text_delta',str(uuid.uuid4())))
        with self.assertRaisesRegex(ProtocolFault,'audio_not_advertised'):await self.client.receive_once()
        self.assertFalse(self.client.body.ports.items);self.assertIsNone(self.client.ws)

    async def test_disconnect_clears_work_then_fresh_session(self):
        await self.connect();old=self.client.body.session_id;oldclient=self.client.body.client_id
        self.client.body.ports.enqueue(Work('text_delta',str(uuid.uuid4())))
        close=asyncio.create_task(self.server_ws.close())
        self.assertFalse(await self.client.receive_once());await close
        self.assertFalse(self.client.body.ports.items);self.assertIsNone(self.client.body.session_id)
        await self.connect()
        self.assertNotEqual(old,self.client.body.session_id);self.assertNotEqual(oldclient,self.client.body.client_id)
        self.assertNotEqual(self.contexts[0]['session_nonce'],self.contexts[1]['session_nonce'])

    async def test_text_only_run_emits_speak_false_and_status(self):
        await self.connect();result=await self.client.run(seconds=1.1,text='synthetic fixture input')
        self.assertTrue(self.statuses);self.assertEqual(result['physical_actions'],0)
        texts=[d for d in self.uplinks if d['type']=='text_input'];self.assertEqual(len(texts),1)
        self.assertFalse(texts[0]['payload']['speak']);self.assertFalse(any(d['type'] in ['voice_input','audio_ack'] for d in self.uplinks))

    async def test_reconnect_with_old_reader_pending_keeps_new_transport(self):
        await self.connect();old=self.client.body.session_id
        pending=asyncio.create_task(self.client.receive_once());await asyncio.sleep(0)
        await self.connect()
        self.assertFalse(await asyncio.wait_for(pending,2))
        self.assertNotEqual(self.client.body.session_id,old)
        self.assertIsNotNone(self.client.ws);self.assertFalse(self.client.ws.closed)

    async def test_tls_context_has_no_keylog_env_hook(self):
        with patch.dict('os.environ',{'SSLKEYLOGFILE':str(self.certdir/'must-not-exist.log')}):
            ctx=verified_context(self.ca)
            self.assertIsNone(ctx.keylog_filename);self.assertTrue(ctx.check_hostname)
            self.assertEqual(ctx.verify_mode,ssl.CERT_REQUIRED)
        self.assertFalse((self.certdir/'must-not-exist.log').exists())


if __name__=='__main__':unittest.main()
