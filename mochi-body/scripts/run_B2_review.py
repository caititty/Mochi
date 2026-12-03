#!/usr/bin/env python3
"""Offline reproducible B2 review; never installs tools or implies stage closure."""
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]


def main():
    env=os.environ.copy()
    env.update(XDG_CACHE_HOME=str(ROOT/'.cache'),MPLCONFIGDIR=str(ROOT/'.cache/matplotlib'))
    paths=[
        'cad/build_component_library_B2_completion.py',
        'scripts/research_catalog.py',
        'scripts/build_charge_monitor_B2.py',
        'scripts/build_kicad_charge_monitor_B2.py',
        'scripts/check_charge_monitor_B2.py',
        'scripts/write_charge_monitor_report_B2.py',
        'scripts/build_charge_session_B2.py',
        'scripts/build_kicad_charge_session_B2.py',
        'scripts/check_charge_session_B2.py',
        'scripts/write_charge_session_report_B2.py',
        'scripts/test_charge_sequence.py',
        'scripts/run_kicad_power_checks_B24.py',
        'scripts/review_charge_B24.py',
        'scripts/build_power_integration_B2.py',
        'scripts/build_kicad_power_integration_B2.py',
        'scripts/review_timeout_history_B2.py',
        'scripts/check_power_integration_B2.py',
        'scripts/write_power_integration_report_B2.py',
        'scripts/build_recovery_B2.py',
        'scripts/check_recovery_B2.py',
        'scripts/write_recovery_report_B2.py',
        'scripts/prepare_control_sources_B2.py',
        'scripts/build_control_domain_B2.py',
        'scripts/build_kicad_control_domain_B2.py',
        'scripts/check_control_domain_B2.py',
        'scripts/write_control_domain_report_B2.py',
        'scripts/prepare_compact_sources_B2.py',
        'scripts/build_compact_sequencer_B2.py',
        'scripts/build_kicad_compact_sequencer_B2.py',
        'scripts/check_compact_sequencer_B2.py',
        'scripts/write_compact_sequencer_report_B2.py',
        'scripts/prepare_power_system_sources_B2.py',
        'scripts/build_power_system_B2.py',
        'scripts/build_kicad_power_system_B2.py',
        'scripts/check_power_system_B2.py',
        'scripts/write_power_system_report_B2.py',
        'scripts/build_and_check_ps2_B2.py',
        'scripts/archive_b2_sourcing_B2.py',
        'scripts/build_and_check_ps3_B2.py',
        'scripts/build_and_check_ps3_pcb_B2.py',
        'scripts/verify_B24.py',
        'scripts/verify_B2.py',
        'scripts/audit_B2.py',
        'scripts/test_B2_gate.py',
        'scripts/update_stage_report.py',
        'scripts/check_project.py'
    ]
    results=[]
    for path in paths:
        print('CHECK '+path,flush=True)
        r=subprocess.run([sys.executable,str(ROOT/path)],cwd=ROOT,env=env,text=True,capture_output=True,timeout=300)
        row=dict(script=path,exit_code=r.returncode,stdout=r.stdout,stderr=r.stderr)
        results.append(row)
        print(r.stdout.strip(),flush=True)
        if r.returncode:
            print(r.stderr,file=sys.stderr,flush=True)
            break
    passed=len(results)==len(paths) and all(r['exit_code']==0 for r in results)
    # Assert the strict CLI separately; exit 2 is expected while gates are open.
    if passed:
        a=json.loads((ROOT/'reports/b2_completion/acceptance.json').read_text())
        expected=0 if a['b2_complete_eligible'] else 2
        r=subprocess.run([sys.executable,str(ROOT/'scripts/audit_B2.py'),'--require-complete'],
                         cwd=ROOT,env=env,text=True,capture_output=True,timeout=60)
        results.append(dict(script='audit_B2.py --require-complete',exit_code=r.returncode,
                            expected_exit_code=expected,stdout=r.stdout,stderr=r.stderr))
        passed=r.returncode==expected
    report=dict(status='PASS' if passed else 'FAIL',scope='Evidence review and explicit open-gate enforcement; not B2 completion',runs=results)
    (ROOT/'reports/b2_completion/review_run.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
    print(json.dumps(dict(review_status=report['status'],b2_completion='See acceptance.json; PASS does not approve completion')))
    raise SystemExit(0 if passed else 1)


if __name__=='__main__':
    main()
