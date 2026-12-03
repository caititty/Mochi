"""Portable BLE framing reference. NOT a BLE driver or encryption implementation."""
import math,struct
HEADER=struct.Struct('<HHBBH')
MAX_MESSAGE=2048

def fragment(data:bytes, *, mtu:int=23, message_id:int=1, stream:int=1):
    if not 23<=mtu<=247 or not 0<=message_id<=65535 or not 0<=stream<=65535:raise ValueError('header/MTU')
    if not 0<len(data)<=MAX_MESSAGE:raise ValueError('message size')
    cap=mtu-3-HEADER.size;count=math.ceil(len(data)/cap)
    return [HEADER.pack(message_id,stream,i,count,len(data))+data[i*cap:(i+1)*cap] for i in range(count)]

class Reassembler:
    def __init__(self,mtu=23,expected_stream=1):
        if not 23<=mtu<=247:raise ValueError('MTU')
        self.mtu=mtu;self.expected_stream=expected_stream;self.reset()
    def reset(self):self.state=None
    def push(self,packet:bytes,*,now_ms:int,authenticated:bool):
        if not authenticated:
            self.reset();raise PermissionError('verified BLE security/ownership required')
        if self.state is not None and now_ms-self.state['start']>=2000:
            self.reset();raise ValueError('fragment timeout')
        if not HEADER.size<len(packet)<=self.mtu-3:raise ValueError('ATT length')
        mid,stream,index,count,total=HEADER.unpack_from(packet);cap=self.mtu-3-HEADER.size
        if stream!=self.expected_stream:
            self.reset();raise ValueError('wrong characteristic stream')
        if not 0<total<=MAX_MESSAGE or count!=math.ceil(total/cap) or index>=count:raise ValueError('bounds')
        expected=cap if index<count-1 else total-cap*(count-1)
        if len(packet)-HEADER.size!=expected:raise ValueError('chunk length')
        if self.state is None:
            if index!=0:raise ValueError('missing first fragment')
            self.state={'key':(mid,stream,count,total),'start':now_ms,'next':0,'data':bytearray()}
        s=self.state
        if (mid,stream,count,total)!=s['key'] or index!=s['next']:
            self.reset();raise ValueError('interleave, duplicate or out-of-order')
        s['data'].extend(packet[HEADER.size:]);s['next']+=1
        if s['next']==count:
            result=bytes(s['data']);self.reset();return result
        return None
