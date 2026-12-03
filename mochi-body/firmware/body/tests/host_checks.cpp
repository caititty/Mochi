#include <cassert>
#include <iostream>
#include <limits>
#include "network_manager.hpp"
#include "control_gate.hpp"
using namespace mochi;
int main() {
    unsigned tests=0;
    auto check=[&](bool ok){assert(ok);++tests;};
    NetworkInputs n;n.cellular_power_permitted=true;n.lte_ip=true;n.lte_service=true;
    NetworkManager standard;
    check(!standard.tick(0,n).modem_power_request);
    check(standard.tick(20000,n).transport==Transport::Offline);
    NetworkManager unreviewed(true,false);
    unreviewed.tick(0,n);check(!unreviewed.tick(20000,n).modem_power_request);
    NetworkManager future(true,true);
    future.tick(0,n);check(!future.tick(14999,n).modem_power_request);
    auto d=future.tick(15000,n);check(d.transport==Transport::Lte && d.invalidate_session);
    n.wifi_ip=true;n.wifi_service=true;
    check(future.tick(16000,n).transport==Transport::Lte);
    check(future.tick(46000,n).transport==Transport::Lte); // minimum hold
    d=future.tick(75000,n);check(d.transport==Transport::Wifi && !d.modem_power_request);
    n.off_charge=true;d=future.tick(75001,n);check(d.transport==Transport::Offline&&!d.modem_power_request&&!d.retry_wifi);
    n.off_charge=false;n.local_shutdown=true;check(future.tick(75002,n).transport==Transport::Offline);
    n.local_shutdown=false;n.wifi_ip=false;n.wifi_service=false;n.cellular_power_permitted=false;
    check(!future.tick(100000,n).modem_power_request);
    NetworkManager retries;
    check(retries.wifi_failed(0,0)==500);
    check(!retries.tick(499,{}).retry_wifi);
    check(retries.tick(500,{}).retry_wifi);
    uint64_t delay=0;for(int i=0;i<20;++i)delay=retries.wifi_failed(1000,100);
    check(delay==60000);
    auto old_epoch=future.epoch();check(future.websocket_lost()==old_epoch+1);
    LocalLimits l;l.reviewed=true;l.max_battery_C=40;l.max_core_C=50;l.min_cell_V=3.4;l.max_cell_V=4.2;
    l.min_core_C=-10;l.max_angle_deg=25;l.max_motion_ms=2000;l.max_sensor_age_ms=500;l.max_volume=80;l.max_brightness=70;
    // Above numbers are synthetic test fixtures, not approved physical thresholds.
    Sensors s;s.valid=true;s.battery_C=30;s.core_C=35;s.cell_V=3.8;s.sampled_ms=100;
    AuthContext a;a.encrypted_authenticated=true;a.owner_bound=true;a.session_epoch=1;
    Command c;c.op=Op::WagTail;c.seq=1;c.session_epoch=1;c.expires_at_device_ms=1000;c.angle_deg=20;c.duration_ms=500;
    ControlGate default_off(LocalLimits{});
    check(!default_off.request(100,1,a,c,s).accepted());
    ControlGate g(l);auto bad=a;bad.owner_bound=false;
    check(g.request(100,1,bad,c,s).rejection==Reject::Unauthenticated);
    check(g.request(100,2,a,c,s).rejection==Reject::WrongSession);
    check(g.request(100,1,a,c,s).accepted() && g.active());
    check(g.request(100,1,a,c,s).rejection==Reject::Replay);
    s.hardware_trip=true;check(!g.tick(101,1,s));s.hardware_trip=false;
    ++c.seq;c.angle_deg=26;check(g.request(110,1,a,c,s).rejection==Reject::Range);c.angle_deg=20;
    ++c.seq;s.charging=true;check(g.request(110,1,a,c,s).rejection==Reject::Safety);s.charging=false;
    ++c.seq;s.battery_C=41;check(g.request(110,1,a,c,s).rejection==Reject::Safety);s.battery_C=30;
    ++c.seq;s.core_C=51;check(g.request(110,1,a,c,s).rejection==Reject::Safety);s.core_C=35;
    ++c.seq;s.jammed=true;check(g.request(110,1,a,c,s).rejection==Reject::Safety);s.jammed=false;
    ++c.seq;s.cell_V=3.0;check(g.request(110,1,a,c,s).rejection==Reject::Safety);s.cell_V=3.8;
    ++c.seq;s.cell_V=4.3;check(g.request(110,1,a,c,s).rejection==Reject::Safety);s.cell_V=3.8;
    ++c.seq;s.core_C=std::numeric_limits<double>::quiet_NaN();check(g.request(110,1,a,c,s).rejection==Reject::Safety);s.core_C=35;
    ++c.seq;check(g.request(700,1,a,c,s).rejection==Reject::Safety); // stale local sensors
    ++c.seq;c.expires_at_device_ms=100;check(g.request(110,1,a,c,s).rejection==Reject::Expired);c.expires_at_device_ms=1000;
    ++c.seq;c.op=Op::Unsupported;check(g.request(110,1,a,c,s).rejection==Reject::UnknownOperation);
    ++c.seq;c.op=Op::SetBrightness;c.value=100;check(g.request(110,1,a,c,s).applied_value==70);
    ++c.seq;c.op=Op::WagTail;check(g.request(110,1,a,c,s).accepted());
    check(!g.tick(111,2,s)); // network session change cancels accepted movement
    ++c.seq;c.session_epoch=2;a.session_epoch=2;check(g.request(110,2,a,c,s).accepted());
    check(!g.tick(611,2,s)); // end time / freshness fail closes
    ++c.seq;c.op=Op::Sleep;s.valid=false;check(g.request(120,2,a,c,s).accepted());
    s.valid=true;s.sampled_ms=120;c.op=Op::WagTail;++c.seq;check(g.request(120,2,a,c,s).accepted());
    ++c.seq;c.op=Op::Stop;check(g.request(121,2,a,c,s).accepted()&&!g.active());
    auto ws_auth=a;ws_auth.source=1;auto ws_cmd=c;ws_cmd.seq=1;ws_cmd.op=Op::SetBrightness;ws_cmd.value=50;
    check(g.request(122,2,ws_auth,ws_cmd,s).accepted());
    check(g.request(123,2,ws_auth,ws_cmd,s).rejection==Reject::Replay);
    std::cout<<"{\"checks\":"<<tests<<",\"result\":\"PASS\",\"scope\":\"portable policy core; no radio/crypto/hardware\"}\n";
}
