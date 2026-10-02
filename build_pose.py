"""Build the new helper only. Keep the installed clothing helper byte-identical."""
from pathlib import Path
import hashlib,json,shutil,subprocess
ROOT=Path(__file__).resolve().parent
BUILD=ROOT/'_build';BUILD.mkdir(exist_ok=True)
compiler=shutil.which('clang');assert compiler
vendor=ROOT/'vendor/minhook'
manifest=json.loads((ROOT/'vendor-manifest.json').read_text(encoding='utf-8'))
for name,expected in manifest['files'].items():assert hashlib.sha256((vendor/name).read_bytes()).hexdigest()==expected,name
objects=[]
for name in ('src/buffer.c','src/hook.c','src/trampoline.c','src/hde/hde64.c'):
    out=BUILD/(Path(name).stem+'.o')
    subprocess.run([compiler,'-c','-O2','-I'+str(vendor/'include'),str(vendor/name),'-o',str(out)],check=True);objects.append(out)
for test in (False,True):
    obj=BUILD/('pose-fixture.o' if test else 'pose.o')
    cmd=[compiler,'-c','-std=c11','-O2','-Wall','-Wextra','-Werror','-I'+str(vendor/'include'),str(ROOT/'native/pose.c'),'-o',str(obj)]
    if test:cmd.insert(1,'-DFD_POSE_TEST_BUILD=1')
    subprocess.run(cmd,check=True)
    out=BUILD/'fd_pose_unlock-fixture.dll' if test else ROOT/'fd_clothing_guard/Scripts/fd_pose_unlock_v04.dll'
    subprocess.run([compiler,'-shared',str(obj),*map(str,objects),'-lbcrypt','-Wl,--no-undefined','-o',str(out)],check=True)
clothing=ROOT/'fd_clothing_guard/Scripts/fd_clothing_guard_v05.dll'
assert hashlib.sha256(clothing.read_bytes()).hexdigest()==json.loads((ROOT/'guard-build-manifest.json').read_text(encoding='utf-8'))['dll_sha256']
result={'version':'0.8.6-startup-recovery-candidate','native':'0.4.0-startup-recovery-candidate','runtime_verified':False,'compiler':compiler,'dll_sha256':hashlib.sha256((ROOT/'fd_clothing_guard/Scripts/fd_pose_unlock_v04.dll').read_bytes()).hexdigest(),'clothing_dll_sha256':hashlib.sha256(clothing.read_bytes()).hexdigest(),'card_catalogue_count':604,'role_catalogue_count':10}
(ROOT/'build-manifest.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print('Built new local-unlock helper; preserved existing clothing helper:',result['dll_sha256'])
