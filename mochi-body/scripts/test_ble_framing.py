#!/usr/bin/env python3
from pathlib import Path
import json,unittest
ROOT=Path(__file__).resolve().parents[1]
suite=unittest.defaultTestLoader.discover(str(ROOT/'firmware/body/tests'),pattern='test_*.py')
result=unittest.TextTestRunner(verbosity=2).run(suite)
r={'result':'PASS' if result.wasSuccessful() else 'FAIL','tests':result.testsRun,'failures':len(result.failures),'errors':len(result.errors),'scope':'host BLE message framing only; no radio or crypto'}
(ROOT/'reports/body_ble_framing_tests.json').write_text(json.dumps(r,indent=2)+'\n')
if not result.wasSuccessful():raise SystemExit(1)
