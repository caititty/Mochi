"""Host-only verified WSS transport using the existing aiohttp installation.

No insecure flag, plaintext fallback, automatic command retry, or Brain config
changes. Input audio and all physical actions remain disabled in this profile.
"""
import argparse
import asyncio
import json
import os
import ssl
import time
from urllib.parse import urlsplit
import aiohttp
from .native import NativeBody,ProtocolFault,strict_json


def verified_context(cafile=None):
    # Construct directly to avoid create_default_context's SSLKEYLOGFILE hook.
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    context.check_hostname=True;context.verify_mode=ssl.CERT_REQUIRED
    if cafile is None:context.load_default_certs(ssl.Purpose.SERVER_AUTH)
    else:context.load_verify_locations(cafile=cafile)
    return context


def endpoint(url):
    try:
        p=urlsplit(url)
        if (p.scheme!='wss' or not p.hostname or p.path!='/ws/body' or
            p.query or p.fragment or p.username is not None or p.password is not None):raise ValueError()
        if p.port is not None and not 1<=p.port<=65535:raise ValueError()
    except ValueError:raise ProtocolFault('endpoint_requires_verified_wss_body') from None
    return url


class WssBodyClient:
    def __init__(self,body=None):
        self.body=body or NativeBody();self.http=None;self.ws=None
        self.received=0;self.sent=0
        self._close_lock=asyncio.Lock()

    async def connect(self,url,device_key,*,cafile=None):
        await self.close()
        endpoint(url)
        if not device_key or len(device_key)>4096 or any(ord(c)<33 or ord(c)>126 for c in device_key):raise ProtocolFault('device_key_required')
        hello=await self.body.begin();self.body.contract.validate('body-hello',hello)
        trace=aiohttp.TraceConfig()
        async def no_redirect(*_):raise ProtocolFault('redirect_forbidden')
        trace.on_request_redirect.append(no_redirect)
        context=verified_context(cafile)
        self.http=aiohttp.ClientSession(trust_env=False,cookie_jar=aiohttp.DummyCookieJar(),
             trace_configs=[trace],timeout=aiohttp.ClientTimeout(total=None,sock_connect=5))
        try:
            self.ws=await asyncio.wait_for(self.http.ws_connect(url,ssl=context,
                headers={'Authorization':'Bearer '+device_key,'Device-Id':self.body.device_id,'Client-Id':self.body.client_id},
                origin=None,compress=0,heartbeat=20,max_msg_size=16384,
                timeout=aiohttp.ClientWSTimeout(ws_receive=65,ws_close=1)),timeout=5)
            await asyncio.wait_for(self.ws.send_json(hello),timeout=1);self.sent+=1
            first=await asyncio.wait_for(self.ws.receive(),timeout=5)
            if first.type!=aiohttp.WSMsgType.TEXT:raise ProtocolFault('hello_required')
            self.body.bind(strict_json(first.data))
        except Exception as exc:
            await self.close()
            if isinstance(exc,ProtocolFault):raise
            if isinstance(exc,(aiohttp.ClientConnectorCertificateError,aiohttp.ClientConnectorSSLError,ssl.SSLError)):
                raise ProtocolFault('certificate_validation_failed') from None
            raise ProtocolFault('wss_connect_failed') from None

    async def send(self,message):
        if self.ws is None or self.ws.closed:raise ProtocolFault('not_connected')
        if message.get('type') not in ['body_status','cancel_ack','action_result','text_input','ping']:raise ProtocolFault('uplink_forbidden')
        self.body.contract.validate('uplink',message)
        if message['device_id']!=self.body.device_id or message['session_id']!=self.body.session_id:raise ProtocolFault('session_binding')
        transport=self.ws
        try:
            raw=json.dumps(message,allow_nan=False,separators=(',',':'))
            if len(raw.encode())>16384:raise ProtocolFault('json_size')
            await asyncio.wait_for(transport.send_str(raw),timeout=1)
            self.sent+=1
        except Exception:
            await self.close(expected_ws=transport);raise ProtocolFault('wss_write_failed') from None

    async def receive_once(self):
        if self.ws is None:raise ProtocolFault('not_connected')
        transport=self.ws
        try:
            frame=await transport.receive()
            if self.ws is not transport:return False
            if frame.type not in [aiohttp.WSMsgType.TEXT,aiohttp.WSMsgType.BINARY]:
                await self.close(expected_ws=transport);return False
            self.received+=1
            replies=await asyncio.wait_for(self.body.handle(frame.data),timeout=1)
            if self.ws is not transport:return False
            for reply in replies:await self.send(reply)
            return True
        except Exception as exc:
            await self.close(expected_ws=transport)
            if isinstance(exc,ProtocolFault):raise
            raise ProtocolFault('wss_receive_failed') from None

    async def close(self,expected_ws=None):
        # Revoke/clear local work before any network close wait or handshake.
        async with self._close_lock:
            if expected_ws is not None and self.ws is not expected_ws:return
            try:await self.body.disconnect()
            finally:
                if self.ws is not None:
                    try:await asyncio.wait_for(self.ws.close(),timeout=1.5)
                    except (Exception,asyncio.CancelledError):pass
                    self.ws=None
                if self.http is not None:await self.http.close();self.http=None

    async def run(self,seconds=10,text=None):
        if self.body.session_id is None:raise ProtocolFault('not_connected')
        transport=self.ws
        async def telemetry():
            while self.ws is transport:
                await self.send(self.body.status());await asyncio.sleep(1)
        async def reader():
            while self.ws is transport and await self.receive_once():pass
        tasks=[asyncio.create_task(telemetry()),asyncio.create_task(reader())]
        try:
            if text is not None:await self.send(self.body.text_input(text))
            done,_=await asyncio.wait(tasks,timeout=seconds,return_when=asyncio.FIRST_COMPLETED)
            for task in done:task.result()
        finally:
            for task in tasks:task.cancel()
            await asyncio.gather(*tasks,return_exceptions=True)
            await self.close(expected_ws=transport)
        return dict(sent=self.sent,received=self.received,physical_actions=0,profile='host_text_only_simulated')


def main():
    p=argparse.ArgumentParser(description='Body host text-only WSS client. No physical actions/audio. Device key: MOCHI_BODY_DEVICE_KEY environment only.')
    p.add_argument('--url',required=True);p.add_argument('--device-id',required=True);p.add_argument('--ca-file')
    p.add_argument('--seconds',type=float,default=10);p.add_argument('--text')
    args=p.parse_args()
    if not 0<args.seconds<=60:p.error('seconds must be in (0,60]')
    async def run():
        client=WssBodyClient(NativeBody(args.device_id))
        try:
            await client.connect(args.url,os.environ.get('MOCHI_BODY_DEVICE_KEY',''),cafile=args.ca_file)
            return await client.run(args.seconds,args.text)
        finally:await client.close()
    try:print(json.dumps(asyncio.run(run())))
    except Exception as exc:
        # Never print aiohttp exception/request headers or credential material.
        code=str(exc) if isinstance(exc,ProtocolFault) else type(exc).__name__
        print(json.dumps(dict(status='FAILED',code=code)));raise SystemExit(1)


if __name__=='__main__':main()
