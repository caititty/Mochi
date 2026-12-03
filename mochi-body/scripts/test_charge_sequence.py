#!/usr/bin/env python3
"""Compile and run the B2.4 charge-sequence host contract tests."""
from pathlib import Path
import json
import subprocess
ROOT=Path(__file__).resolve().parents[1]
out=ROOT/'tmp/body';out.mkdir(parents=True,exist_ok=True)
cmd=['/usr/bin/clang++','-std=c++17','-Wall','-Wextra','-Werror','-pedantic',
     '-I'+str(ROOT/'firmware/body/include'),str(ROOT/'firmware/body/tests/charge_sequence_checks.cpp'),'-o',str(out/'charge_sequence_checks')]
subprocess.run(cmd,check=True)
dest=ROOT/'reports/b24';dest.mkdir(parents=True,exist_ok=True)
r=subprocess.run([str(out/'charge_sequence_checks'),str(dest/'charge_trace.csv')],check=True,capture_output=True,text=True)
report=json.loads(r.stdout);report['compile_command']=cmd
report['trace']='reports/b24/charge_trace.csv'
(dest/'charge_tests.json').write_text(json.dumps(report,indent=2)+'\n')
print(r.stdout.strip())
