"""Compile the event-driven local experiment candidate; no installation or digests."""
from pathlib import Path
import os
import subprocess
import xml.etree.ElementTree as ET
from native_build_common import compiler_environment

ROOT=Path(__file__).resolve().parent
SDK=Path(os.environ.get('UE4SS_SDK_ROOT',str(ROOT.parent.parent/'fallen-doll-playtest/.artifacts/ue4ss-fork-diagnostic')))
BUILD=ROOT/'_build'
ns={'v':'http://schemas.microsoft.com/developer/msbuild/2003'}
project=ET.parse(SDK/'b/cppmods/KismetDebuggerMod/KismetDebuggerMod.vcxproj')
group=next(g for g in project.findall('v:ItemDefinitionGroup',ns) if 'Game__Shipping__Win64' in g.get('Condition',''))
cc=group.find('v:ClCompile',ns)
include=[]
for item in cc.find('v:AdditionalIncludeDirectories',ns).text.split(';'):
    item=item.replace('X:\\',str(SDK)+'\\')
    if item and not item.startswith('%') and Path(item).is_dir():include.append(item)
for dep in (SDK/'build_diagnostic/_deps').iterdir():
    if (dep/'include').is_dir():include.append(str(dep/'include'))
    if dep.is_dir():include.append(str(dep))
include.extend(str(p) for p in (SDK/'build_diagnostic/_deps/zydis-src/dependencies/zycore/include',SDK/'build_diagnostic/_deps/zydis-build/zycore') if p.is_dir())
defines=[d for d in cc.find('v:PreprocessorDefinitions',ns).text.split(';') if d and not d.startswith('%') and not any(k in d for k in ('CMAKE_INTDIR','KismetDebuggerMod_EXPORTS'))]
compiler,env=compiler_environment()
output=ROOT/'fd_clothing_guard/Scripts/fd_local_experiments_v01.dll'
command=[compiler,'/nologo','/std:c++latest','/permissive-','/Zc:__cplusplus','/utf-8','/EHsc','/O2','/MD','/W4',
         '/clang:-Wno-enum-enum-conversion','/D_CRT_SECURE_NO_WARNINGS',*[f'/D{d}' for d in defines],*[f'/I{p}' for p in include],
         '/LD',str(ROOT/'native/local_experiments.cpp'),f'/Fo{BUILD}/local-experiments.obj',f'/Fe{output}',
         '/link',str(SDK/'b/Game__Shipping__Win64/lib/UE4SS.lib'),str(SDK/'b/Game__Shipping__Win64/lib/fmt.lib'),f'/IMPLIB:{BUILD}/local-experiments.lib']
result=subprocess.run(command,cwd=BUILD,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace')
(BUILD/'local-experiments-compile.log').write_text(result.stdout+result.stderr,encoding='utf-8')
if result.returncode:
    print((result.stdout+result.stderr)[-6500:])
    raise SystemExit(result.returncode)
print('Local experiment module compiled; no installation or gameplay verification performed.')
