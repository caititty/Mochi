#!/usr/bin/env python3
"""Read-only environment probe apart from writing its project report."""
import importlib.util
import importlib.metadata
import json
import platform
import shutil
import sys
import subprocess
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path

root=Path(__file__).resolve().parents[1]
mods={}
for name in ['cadquery','cadquery-ocp','numpy','matplotlib','Pillow','jsonschema']:
    try:mods[name]=importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:mods[name]=None
apps=[n for n in ['FreeCAD.app','Blender.app','OpenSCAD.app','KiCad','KiCad.app'] if (Path('/Applications')/n).exists()]
local_cli=root/'tools/kicad/KiCad.app/Contents/MacOS/kicad-cli'
local_version=None
if local_cli.exists():
    probe=subprocess.run([str(local_cli),'version'],capture_output=True,text=True,timeout=30)
    local_version=probe.stdout.strip() if probe.returncode==0 else 'probe failed: '+probe.stderr.strip()
result={'checked_date':datetime.now(ZoneInfo('Asia/Shanghai')).date().isoformat(),'project_root':str(root),
        'environment_prefix':sys.prefix,'platform':platform.platform(),'architecture':platform.machine(),
        'python':sys.version,'executable':sys.executable,'packages':mods,'cad_desktop_apps':apps,
        'commands':{c:shutil.which(c) for c in ['uv','blender','FreeCAD','openscad','kicad-cli','ngspice','arduino-cli','pio','wokwi-cli','clang++']},
        'project_local_commands':{'kicad-cli':{'path':str(local_cli) if local_cli.exists() else None,'version':local_version,'verification':'reports/b22/kicad_environment.json'}},
        'installation_authorization':'User approved project-local CadQuery, Body-only jsonschema test dependencies, and official KiCad confined to Body tools/; no system or Brain changes.',
        'installation_scope':['.venv/','.cache/','tools/kicad/'],'system_changes':'No system software or /Applications installation performed',
        'pdf_tools':'Read-only bundled runtime pypdf + Poppler; Fontconfig config/cache written only in project tmp/.'}
(root/'reports/environment.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
print(json.dumps(result,ensure_ascii=False,indent=2))
