"""Build only. No installation, game launch, attachment, or process writes."""
from pathlib import Path
import hashlib, json, shutil, subprocess

ROOT = Path(__file__).resolve().parent
BUILD = ROOT / '_build'
BUILD.mkdir(exist_ok=True)
compiler = shutil.which('clang')
assert compiler, 'Windows x64 clang (MinGW) is required'
vendor = ROOT / 'vendor/minhook'
manifest = json.loads((ROOT / 'vendor-manifest.json').read_text())
for relative, expected in manifest['files'].items():
    assert hashlib.sha256((vendor / relative).read_bytes()).hexdigest() == expected, relative

objects = []
for relative in ('src/buffer.c', 'src/hook.c', 'src/trampoline.c', 'src/hde/hde64.c'):
    target = BUILD / (Path(relative).stem + '.o')
    subprocess.run([compiler, '-c', '-O2', '-I'+str(vendor/'include'), str(vendor/relative), '-o', str(target)], check=True)
    objects.append(target)

for test in (False, True):
    obj = BUILD / ('guard-fixture.o' if test else 'guard.o')
    command = [compiler, '-c', '-std=c11', '-O2', '-Wall', '-Wextra', '-Werror',
               '-I'+str(vendor/'include'), str(ROOT/'native/guard.c'), '-o', str(obj)]
    if test: command.insert(1, '-DFD_GUARD_TEST_BUILD=1')
    subprocess.run(command, check=True)
    output = BUILD/'fd_clothing_guard-fixture.dll' if test else ROOT/'fd_clothing_guard/Scripts/fd_clothing_guard_v05.dll'
    subprocess.run([compiler, '-shared', str(obj), *map(str,objects), '-lbcrypt', '-Wl,--no-undefined', '-o', str(output)], check=True)

host = BUILD / 'Paralogue-Win64-Shipping.exe'
subprocess.run([compiler, '-O2', '-municode', str(ROOT/'native/rejection_host.c'), '-o', str(host)], check=True)
production = ROOT / 'fd_clothing_guard/Scripts/fd_clothing_guard_v05.dll'
result = {'version':'0.5.0-startup-recovery-candidate','compiler':compiler,
          'dll_sha256':hashlib.sha256(production.read_bytes()).hexdigest(),
          'exe_sha256':'290760a7b8c57d4a841fb3484f3159aec8f3164cb9a797e185c60f851b51f57d',
          'runtime_verified':False,'scope':'four_clothing_writes_blocked_three_native_read_handlers',
          'fixture_in_package':False,'cache_override_in_package':False}
(ROOT/'guard-build-manifest.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print('Built standalone native guard and private offline fixtures:',result['dll_sha256'])
