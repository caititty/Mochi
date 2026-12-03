#include "power_supervisor_model.hpp"
#include <cstdlib>
#include <iostream>
#include <fstream>
using namespace mochi;
static int checks=0;
static void verify(bool ok,const char* reason) {
    ++checks; if(!ok) {std::cerr<<reason<<'\n';std::exit(1);}
}
static PowerReview fixture() {return {true,true,true,false,250,300};}
static PowerInputs good(std::uint64_t now=0) {
    PowerInputs x; x.sampled_at_ms=now; x.samples_valid=true;
    x.pack_present=x.run_voltage_ok=x.battery_hardware_ok=x.core_hardware_ok=x.overcurrent_ok=true;
    return x;
}
static bool all_off(const PowerOutputs& x) {
    return !x.main_enable&&!x.charger_enable&&!x.actuator_enable&&!x.amplifier_enable&&!x.modem_enable;
}
int main(int argc,char** argv) {
    const PowerRequests every{true,true,true};
    {
        PowerSupervisorModel p({});auto in=good();in.local_switch_on=true;
        verify(all_off(p.tick(0,in,every)),"unreviewed default allowed power");
    }
    {
        PowerSupervisorModel p(fixture());auto in=good();in.local_switch_on=true;
        verify(all_off(p.tick(0,in,every)),"boot with switch already ON armed RUN");
        in.local_switch_on=false;p.tick(0,in,every);in.local_switch_on=true;
        auto x=p.tick(0,in,every);verify(x.main_enable&&x.actuator_enable&&x.amplifier_enable,"physical cycle did not arm RUN");
        verify(!x.modem_enable,"V1 remote request populated LTE");
        in.battery_hardware_ok=false;verify(all_off(p.tick(0,in,every)),"battery hardware trip ignored");
        in.battery_hardware_ok=true;verify(all_off(p.tick(0,in,every)),"fault auto restarted without physical cycle");
        in.local_switch_on=false;p.tick(0,in,every);in.local_switch_on=true;
        verify(p.tick(0,in,every).main_enable,"physical recovery did not work");
        in.usb_present=true;in.usb_role_is_sink=true;in.usb_voltage_ok=true;in.usb_grant=UsbGrant::Amp3;
        verify(all_off(p.tick(0,in,every)),"USB insertion did not stop RUN before qualification");
        in.sampled_at_ms=300;auto x2=p.tick(300,in,every);
        verify(x2.charger_enable&&!x2.main_enable&&!x2.actuator_enable,"off charging invariant failed");
        in.usb_grant=UsbGrant::Unknown;verify(all_off(p.tick(300,in,every)),"CC downgrade retained charge");
        in.usb_present=false;verify(all_off(p.tick(300,in,every)),"unplug resumed physical action");
    }
    for(auto grant:{UsbGrant::Absent,UsbGrant::Unknown,UsbGrant::Default,UsbGrant::Amp1p5,UsbGrant::Amp3}) {
        PowerSupervisorModel p(fixture());auto in=good();in.usb_present=true;
        in.usb_role_is_sink=in.usb_voltage_ok=true;in.usb_grant=grant;
        verify(all_off(p.tick(0,in,every)),"source qualified instantly");
        in.sampled_at_ms=300;auto out=p.tick(300,in,every);
        const bool allowed=grant==UsbGrant::Amp1p5||grant==UsbGrant::Amp3;
        verify(out.charger_enable==allowed,"source-grant policy mismatch");
        verify(!out.main_enable&&!out.actuator_enable&&!out.amplifier_enable&&!out.modem_enable,"USB energized main branch");
    }
    // Independently assert safety invariants over all local evidence/fault combinations,
    // with every remote request asserted and an already-armed reference model.
    for(unsigned mask=0;mask<256;++mask) {
        PowerSupervisorModel p(fixture());auto in=good();p.tick(0,in,every);
        in.local_switch_on=true;p.tick(0,in,every);
        in.samples_valid=(mask&1U)!=0;in.pack_present=(mask&2U)!=0;
        in.run_voltage_ok=(mask&4U)!=0;in.battery_hardware_ok=(mask&8U)!=0;
        in.core_hardware_ok=(mask&16U)!=0;in.overcurrent_ok=(mask&32U)!=0;
        in.usb_present=(mask&64U)!=0;in.usb_role_is_sink=(mask&128U)!=0;
        in.usb_voltage_ok=true;in.usb_grant=UsbGrant::Amp3;
        auto out=p.tick(0,in,every);
        if(!in.samples_valid||!in.pack_present||!in.battery_hardware_ok||!in.core_hardware_ok||!in.overcurrent_ok)
            verify(all_off(out),"fault combination allowed power");
        verify(!(out.main_enable&&out.charger_enable),"RUN and CHARGE overlap");
        verify(!out.modem_enable,"LTE populated in V1 combination");
        verify(!in.usb_present||(!out.main_enable&&!out.actuator_enable),"USB present with main action");
    }
    {
        PowerSupervisorModel p(fixture());auto in=good();p.tick(0,in,every);in.local_switch_on=true;
        p.tick(1,in,every);verify(all_off(p.tick(251,in,every)),"stale sample allowed RUN");
        in.sampled_at_ms=252;verify(all_off(p.tick(252,in,every)),"fresh sample cleared hardware recovery policy");
        in.local_switch_on=false;p.tick(253,in,every);in.local_switch_on=true;
        verify(p.tick(254,in,every).main_enable,"re-arm after stale evidence failed");
        verify(all_off(p.tick(253,in,every)),"backward clock allowed power");
    }
    {
        PowerSupervisorModel p(fixture());auto in=good();in.usb_present=in.usb_role_is_sink=in.usb_voltage_ok=true;
        in.usb_grant=UsbGrant::Amp1p5;p.tick(0,in,every);in.sampled_at_ms=300;
        verify(p.tick(300,in,every).charger_enable,"valid off-charge fixture not enabled");
        in.core_hardware_ok=false;verify(all_off(p.tick(300,in,every)),"charge ignored hardware trip");
        in.core_hardware_ok=true;verify(all_off(p.tick(300,in,every)),"charge trip auto recovered");
        in.usb_present=false;p.tick(300,in,every);in.usb_present=true;p.tick(300,in,every);
        in.sampled_at_ms=600;verify(p.tick(600,in,every).charger_enable,"charge did not require detach/requalify");
    }
    if(argc>1) {
        std::ofstream f(argv[1]);verify(f.good(),"cannot write model trace");
        f<<"time_ms,local_switch,usb_present,core_ok,samples_valid,main,charger,actuator,mode\n";
        PowerSupervisorModel p(fixture());auto in=good();
        auto emit=[&](std::uint64_t now) {
            in.sampled_at_ms=now;auto x=p.tick(now,in,every);
            f<<now<<','<<in.local_switch_on<<','<<in.usb_present<<','<<in.core_hardware_ok<<','
             <<in.samples_valid<<','<<x.main_enable<<','<<x.charger_enable<<','<<x.actuator_enable<<','
             <<static_cast<int>(x.mode)<<'\n';
        };
        emit(0);in.local_switch_on=true;emit(10);emit(190);
        in.usb_present=true;in.usb_role_is_sink=in.usb_voltage_ok=true;
        in.usb_grant=UsbGrant::Unknown;emit(200);emit(490);
        in.usb_grant=UsbGrant::Amp1p5;emit(500);emit(799);emit(800);emit(990);
        in.core_hardware_ok=false;emit(1000);emit(1490);
        in.core_hardware_ok=true;emit(1500);emit(1990);
        in.usb_present=false;emit(2000);emit(2490);
        in.local_switch_on=false;emit(2500);in.local_switch_on=true;emit(2600);emit(2890);
        in.samples_valid=false;emit(2900);emit(3190);in.samples_valid=true;emit(3200);
        in.local_switch_on=false;emit(3500);in.local_switch_on=true;emit(3600);emit(4000);
    }
    std::cout<<"{\"checks\":"<<checks<<",\"result\":\"PASS\",\"scope\":\"behavioral power model only; synthetic reviewed fixtures, no hardware or analog validation\"}\n";
}
