#!/usr/bin/env python3
from pathlib import Path
import json,subprocess
root=Path(__file__).resolve().parents[1]
tmp=root/'tmp/body';tmp.mkdir(parents=True,exist_ok=True)
binary=tmp/'host_checks'
cmd=['/usr/bin/clang++','-std=c++17','-Wall','-Wextra','-Werror','-pedantic','-I'+str(root/'firmware/body/include'),str(root/'firmware/body/tests/host_checks.cpp'),'-o',str(binary)]
subprocess.run(cmd,check=True)
r=subprocess.run([str(binary)],check=True,capture_output=True,text=True)
data=json.loads(r.stdout);data['command']=cmd;data['limitations']=['No ESP-IDF build, BLE radio, SRP/LESC, WSS server or modem was exercised.','Sensor limits are synthetic fixtures, not hardware safety recommendations.']
(root/'reports/body_host_tests.json').write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n');print(r.stdout.strip())
