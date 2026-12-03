#!/usr/bin/env python3
"""Validate Body's draft schemas using Body's own project environment."""
from pathlib import Path
import json,copy,sys
try:
    from jsonschema import Draft202012Validator,FormatChecker
except ModuleNotFoundError:
    raise SystemExit('Body test dependency missing: jsonschema. See requirements-body-test.lock.txt; install only after user approval.')
root=Path(__file__).resolve().parents[1];p=root/'protocol/body';count=0
def read(n):return json.loads((p/n).read_text())
cmd=read('command.example.json');status=read('status.example.json')
cs=Draft202012Validator(read('command.schema.json'),format_checker=FormatChecker());ss=Draft202012Validator(read('status.schema.json'),format_checker=FormatChecker())
cs.validate(cmd);ss.validate(status);count+=2
assert len(json.dumps(status,separators=(',',':')).encode())<=2048
assert len(json.dumps(cmd,separators=(',',':')).encode())<=512;count+=2
bad=[]
for field,value in [('op','clear_hardware_trip'),('protocol_version','0.1-draft'),('boot_nonce','fixed-secret'),('authenticated',True),('seq',0)]:
    x=copy.deepcopy(cmd);x[field]=value;bad.append(x)
x=copy.deepcopy(cmd);x['payload']['temperature_limit_C']=99;bad.append(x)
x=copy.deepcopy(cmd);x['payload']['angle_deg']=26;bad.append(x)
x=copy.deepcopy(cmd);x['payload']['duration_ms']=3000;bad.append(x)
for x in bad:assert not cs.is_valid(x);count+=1
x=copy.deepcopy(status);x['lte']['state']='connected';x['lte']['rat']='LTE';x['lte']['rsrp_dbm']=-110;ss.validate(x);count+=1
x=copy.deepcopy(status);x['battery']['soc_percent']=101;assert not ss.is_valid(x);count+=1
# Whole-message JSON decoding must reject constants before Schema validation.
try:json.loads('{"bad":NaN}',parse_constant=lambda s:(_ for _ in ()).throw(ValueError(s)))
except ValueError:count+=1
else:raise AssertionError('NaN accepted')
r={'checks':count,'result':'PASS','scope':'draft contract and encoded size, not BLE or endpoint compatibility',
   'executable':sys.executable,'environment_prefix':sys.prefix}
(root/'reports/body_protocol_tests.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(r))
