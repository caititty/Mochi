import importlib.util, pathlib, unittest, struct
p=pathlib.Path(__file__).resolve().parents[1]/'host/ble_framing.py'
spec=importlib.util.spec_from_file_location('framing',p);f=importlib.util.module_from_spec(spec);spec.loader.exec_module(f)
class Framing(unittest.TestCase):
    def test_small_mtu_maximum_message(self):
        r=f.Reassembler();data=bytes(range(256))*8;packets=f.fragment(data)
        self.assertEqual(len(packets),171)
        out=None
        for i,p in enumerate(packets):out=r.push(p,now_ms=i,authenticated=True)
        self.assertEqual(out,data)
    def test_large_mtu(self):
        r=f.Reassembler(247);data='麻薯'.encode()*60
        for p in f.fragment(data,mtu=247):out=r.push(p,now_ms=1,authenticated=True)
        self.assertEqual(out,data)
    def test_reject_unauthenticated(self):
        with self.assertRaises(PermissionError):f.Reassembler().push(f.fragment(b'a')[0],now_ms=0,authenticated=False)
    def test_oversize_before_allocation(self):
        packet=f.HEADER.pack(1,1,0,1,65535)+b'x'
        with self.assertRaises(ValueError):f.Reassembler().push(packet,now_ms=0,authenticated=True)
    def test_timeout(self):
        r=f.Reassembler();p=f.fragment(b'a'*40);r.push(p[0],now_ms=0,authenticated=True)
        with self.assertRaises(ValueError):r.push(p[1],now_ms=2000,authenticated=True)
    def test_duplicate_and_interleave(self):
        r=f.Reassembler();p=f.fragment(b'a'*40);r.push(p[0],now_ms=0,authenticated=True)
        with self.assertRaises(ValueError):r.push(p[0],now_ms=1,authenticated=True)
        r.push(p[0],now_ms=2,authenticated=True)
        with self.assertRaises(ValueError):r.push(f.fragment(b'b'*40,message_id=2)[0],now_ms=3,authenticated=True)
    def test_missing_first_and_short_final(self):
        p=f.fragment(b'a'*40)
        with self.assertRaises(ValueError):f.Reassembler().push(p[1],now_ms=0,authenticated=True)
        with self.assertRaises(ValueError):f.Reassembler().push(p[0][:-1],now_ms=0,authenticated=True)
    def test_disconnect_resets_partial(self):
        r=f.Reassembler();p=f.fragment(b'a'*40);r.push(p[0],now_ms=0,authenticated=True);r.reset()
        with self.assertRaises(ValueError):r.push(p[1],now_ms=1,authenticated=True)
    def test_wrong_characteristic_stream(self):
        with self.assertRaises(ValueError):f.Reassembler(expected_stream=2).push(f.fragment(b'x',stream=1)[0],now_ms=0,authenticated=True)
if __name__=='__main__':unittest.main()
