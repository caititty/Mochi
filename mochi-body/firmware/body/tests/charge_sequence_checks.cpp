#include "charge_sequence_model.hpp"
#include "power_supervisor_model.hpp"
#include <cstdlib>
#include <fstream>
#include <iostream>
using namespace mochi;
int checks=0;
void verify(bool ok,const char* name) {++checks;if(!ok){std::cerr<<name<<'\n';std::exit(1);}}
ChargeConfig reviewed(){return {true,true,true,100,300,100,2000,200};}
ChargeSignals normal(){ChargeSignals s;s.valid=true;s.usb_present=true;s.sink_role=true;s.raw_voltage_ok=true;s.control_supply_ok=true;s.pack_present=true;s.thermal_ok=true;s.input_fault_n=true;s.limit_fault_n=true;s.protected_rail_ok=true;s.charger_rail_ok=true;s.grant=CcGrant::Amp1p5;return s;}
ChargeCommands at(ChargeSequenceModel& m,ChargeSignals& s,std::uint64_t t){s.sampled_at_ms=t;return m.tick(t,s);}
void reach_charge(ChargeSequenceModel& m,ChargeSignals& s){at(m,s,0);verify(!at(m,s,299).input_enable,"qualification premature");verify(at(m,s,300).input_enable,"input not enabled");verify(!at(m,s,301).path_enable,"path premature");verify(at(m,s,401).path_enable,"path not enabled");verify(!at(m,s,402).ce_sink,"CE premature");verify(at(m,s,502).ce_sink,"CE missing");}
int main(int argc,char** argv){
    auto s=normal();ChargeSequenceModel disabled({});verify(!at(disabled,s,1000).input_enable,"default must disable");
    for(auto grant:{CcGrant::Unknown,CcGrant::Default}) {ChargeSequenceModel m(reviewed());s=normal();s.grant=grant;at(m,s,0);verify(!at(m,s,9000).input_enable,"insufficient grant accepted");}
    for(int mask=0;mask<256;++mask){
        ChargeSequenceModel m(reviewed());s=normal();reach_charge(m,s);
        s.pack_present=mask&1;s.thermal_ok=mask&2;s.input_fault_n=mask&4;s.limit_fault_n=mask&8;
        s.raw_voltage_ok=mask&16;s.control_supply_ok=mask&32;s.sink_role=mask&64;s.valid=mask&128;
        verify(at(m,s,600).ce_sink==(mask==255),"fault did not cut CE");
        s=normal();verify(at(m,s,9000).ce_sink==(mask==255),"fault recovered without detach");
    }
    {ChargeSequenceModel m(reviewed());s=normal();reach_charge(m,s);s.grant=CcGrant::Default;verify(!at(m,s,600).ce_sink,"downgrade failed");s.grant=CcGrant::Amp1p5;verify(!at(m,s,9000).ce_sink,"downgrade auto restart");
     s.usb_present=false;s.absent_voltage_confirmed=true;at(m,s,9010);s.usb_present=true;verify(!at(m,s,9050).ce_sink,"short detach reset trip");s.usb_present=false;at(m,s,9060);at(m,s,9260);s.usb_present=true;verify(!at(m,s,9270).input_enable,"reattach skips qualification");verify(at(m,s,9570).input_enable,"valid detach cannot recover input");at(m,s,9571);verify(at(m,s,9671).path_enable,"recovery path failed");at(m,s,9672);verify(at(m,s,9772).ce_sink,"valid session never recovers CE");}
    for(auto grant:{CcGrant::Unknown,CcGrant::Amp3}){ChargeSequenceModel m(reviewed());s=normal();reach_charge(m,s);s.grant=grant;verify(!at(m,s,600).ce_sink,"active grant change accepted");s=normal();verify(!at(m,s,900).ce_sink,"grant change not latched");}
    {ChargeSequenceModel m(reviewed());s=normal();reach_charge(m,s);s.thermal_ok=false;at(m,s,600);s=normal();s.usb_present=false;s.absent_voltage_confirmed=false;at(m,s,700);at(m,s,2000);s.usb_present=true;verify(!at(m,s,9000).ce_sink,"logical detach without low VBUS reset trip");}
    for(int rail=0;rail<2;++rail){ChargeSequenceModel m(reviewed());s=normal();reach_charge(m,s);if(rail==0)s.protected_rail_ok=false;else s.charger_rail_ok=false;verify(!at(m,s,600).ce_sink,"rail loss failed");s=normal();verify(!at(m,s,8000).ce_sink,"rail auto restart");}
    {ChargeSequenceModel m(reviewed());s=normal();s.protected_rail_ok=false;at(m,s,0);at(m,s,300);verify(at(m,s,2300).phase==ChargePhase::Fault,"rail timeout missing");}
    {ChargeSequenceModel m(reviewed());s=normal();at(m,s,0);at(m,s,300);at(m,s,301);verify(at(m,s,2300).phase==ChargePhase::Fault,"late poll bypassed deadline");}
    {ChargeSequenceModel m(reviewed());s=normal();reach_charge(m,s);s.sampled_at_ms=502;verify(!m.tick(700,s).ce_sink,"stale sensor accepted");}
    {ChargeSequenceModel m(reviewed());s=normal();reach_charge(m,s);verify(!at(m,s,400).ce_sink,"clock rollback accepted");}
    {ChargeSequenceModel m(reviewed());s=normal();at(m,s,0);s.grant=CcGrant::Amp3;verify(!at(m,s,299).input_enable,"grant change skips timer");verify(!at(m,s,300).input_enable,"timer did not restart");verify(at(m,s,599).input_enable,"new grant never qualifies");}
    {PowerSupervisorModel old({true,true,true,false,1000,300});PowerInputs in;in.samples_valid=true;in.pack_present=true;in.battery_hardware_ok=true;in.core_hardware_ok=true;in.overcurrent_ok=true;in.usb_present=true;in.usb_role_is_sink=true;in.usb_voltage_ok=true;in.usb_grant=UsbGrant::Amp1p5;
     old.tick(0,in,{});in.sampled_at_ms=300;old.tick(300,in,{});in.sampled_at_ms=400;in.usb_grant=UsbGrant::Default;old.tick(400,in,{});in.sampled_at_ms=500;in.usb_grant=UsbGrant::Amp1p5;old.tick(500,in,{});in.sampled_at_ms=800;verify(old.tick(800,in,{}).charger_enable,"historical auto-resume counterexample changed");}
    if(argc>1){std::ofstream f(argv[1]);f<<"time_ms,phase,input,path,ce_sink,main_inhibit\n";ChargeSequenceModel m(reviewed());s=normal();for(auto t:{0,299,300,301,401,402,502,600,900,1000,1200,1210,1510}) {if(t==600)s.thermal_ok=false;if(t==900)s.thermal_ok=true;if(t==1000){s.usb_present=false;s.absent_voltage_confirmed=true;}if(t==1210)s.usb_present=true;auto o=at(m,s,t);f<<t<<','<<int(o.phase)<<','<<o.input_enable<<','<<o.path_enable<<','<<o.ce_sink<<','<<o.main_inhibit<<'\n';}}
    std::cout<<"{\"status\":\"PASS\",\"checks\":"<<checks<<",\"fault_combinations\":256,\"scope\":\"host behavior only; synthetic timing, no GPIO or hardware validation\"}\n";
}
