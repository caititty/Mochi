#!/usr/bin/env python3
"""Compile and run the separate B2.2 candidate power behavior reference tests."""
from pathlib import Path
import json
import subprocess
ROOT=Path(__file__).resolve().parents[1]
out=ROOT/'tmp/body';out.mkdir(parents=True,exist_ok=True)
cmd=['/usr/bin/clang++','-std=c++17','-Wall','-Wextra','-Werror','-pedantic',
     '-I'+str(ROOT/'firmware/body/include'),str(ROOT/'firmware/body/tests/power_model_checks.cpp'),'-o',str(out/'power_model_checks')]
subprocess.run(cmd,check=True)
dest=ROOT/'reports/b22';dest.mkdir(parents=True,exist_ok=True)
r=subprocess.run([str(out/'power_model_checks'),str(dest/'power_model_trace.csv')],check=True,capture_output=True,text=True)
report=json.loads(r.stdout);report['compile_command']=cmd
report['trace']='reports/b22/power_model_trace.csv'
(dest/'power_model_tests.json').write_text(json.dumps(report,indent=2)+'\n')
print(r.stdout.strip())
