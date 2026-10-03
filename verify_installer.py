"""Actual PowerShell installer checks in isolated directories; never starts a game."""
from pathlib import Path
import hashlib
import json
import os
import shutil
import subprocess
import uuid

ROOT = Path(__file__).resolve().parent
LIVE = Path(r'D:\SteamLibrary\steamapps\common\Operation Lovecraft Fallen Doll Playtest')
BUILD = ROOT / '_build/installer-fixtures' / uuid.uuid4().hex
assert BUILD.resolve().is_relative_to((ROOT / '_build').resolve())
BUILD.mkdir(parents=True)
mod = json.loads((ROOT / 'package-manifest.json').read_text(encoding='utf-8'))
runtime = json.loads((ROOT / 'ue4ss-runtime-manifest.json').read_text(encoding='utf-8'))
shell = shutil.which('powershell.exe')
assert shell, 'Windows PowerShell is required'
child_env = os.environ.copy()
# A PowerShell 7 parent exports Core module paths incompatible with the 5.1 child.
child_env['PSModulePath'] = str(Path(os.environ['WINDIR']) / 'System32/WindowsPowerShell/v1.0/Modules')
checks = []

def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as stream:
        while data := stream.read(4 * 1024 * 1024):
            h.update(data)
    return h.hexdigest()

def quote(value):
    return "'" + str(value).replace("'", "''") + "'"

def game(name):
    path = BUILD / ('Playtest-' + name)
    path.mkdir()
    # Read-only hard links avoid copying the game. Installers never target these files.
    for relative in ('Paralogue/Binaries/Win64/Paralogue-Win64-Shipping.exe', 'Paralogue/Content/Paks/Pak02.pak'):
        source, target = LIVE / relative, path / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        os.link(source, target)
    return path

def run(path, dry=False, staging=False, fake_running=False, source=ROOT, expect=True):
    code = "$ErrorActionPreference='Stop';"
    if fake_running:
        exe = path / 'Paralogue/Binaries/Win64/Paralogue-Win64-Shipping.exe'
        code += "function Get-CimInstance { param($ClassName,$Filter) [pscustomobject]@{ExecutablePath=" + quote(exe) + "} };"
    code += '& ' + quote(source / 'Install-ClothingGuard.ps1') + ' -GameRoot ' + quote(path)
    if dry:
        code += ' -DryRun'
    if staging:
        code += ' -StageForNextLaunch'
    runner = BUILD / ('run-' + uuid.uuid4().hex + '.ps1')
    runner.write_text(code + '\n', encoding='utf-8-sig')
    result = subprocess.run([shell, '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass', '-File', str(runner)], env=child_env, capture_output=True, text=True)
    assert (result.returncode == 0) == expect, str(result.returncode) + ': ' + result.stdout + result.stderr
    return result

def verify_files(path):
    folder = path / 'Paralogue/Binaries/Win64'
    for name, expected in runtime['payload'].items():
        assert digest(folder / name.replace('\\', '/')) == expected, name
    guard = folder / 'ue4ss/Mods/fd_clothing_guard'
    for name, expected in mod['payload'].items():
        assert digest(guard / name.replace('\\', '/')) == expected, name
    assert (guard / 'enabled.txt').exists()
    assert 'fd_clothing_guard : 1' in (guard.parent / 'mods.txt').read_text(encoding='utf-8')

fresh = game('fresh')
run(fresh, dry=True)
assert not (fresh / 'Paralogue/Binaries/Win64/ue4ss').exists()
assert not (fresh / 'FDClothingGuard-backups').exists()
checks.append('fresh dry run validates actual game/runtime hashes without creating files')
run(fresh)
verify_files(fresh)
checks.append('fresh real installer lays out all seven UE4SS and all manifest-listed Mod payload files and enables the Mod')

bin_dir = fresh / 'Paralogue/Binaries/Win64'
guard = bin_dir / 'ue4ss/Mods/fd_clothing_guard'
saves = {}
for name in ('outfits.json', 'outfits.json.bak', 'appearance-local.bin', 'appearance-local.bin.bak'):
    data = ('private fixture ' + name).encode('ascii')
    (guard / name).write_bytes(data)
    saves[name] = data
settings = bin_dir / 'ue4ss/UE4SS-settings.ini'
settings.write_text('[Overrides]\n; user settings fixture\n', encoding='utf-8')
types = bin_dir / 'ue4ss/Mods/shared/Types.lua'
types.write_text('-- user shared library fixture\n', encoding='utf-8')
other = bin_dir / 'ue4ss/Mods/unrelated/Scripts/main.lua'
other.parent.mkdir(parents=True)
other.write_text('-- unrelated mod\n', encoding='utf-8')
old_dll = b'previous fixture UE4SS runtime'
(bin_dir / 'ue4ss/UE4SS.dll').write_bytes(old_dll)
run(fresh)
assert digest(bin_dir / 'ue4ss/UE4SS.dll') == runtime['patched_dll_sha256']
assert settings.read_text(encoding='utf-8') == '[Overrides]\n; user settings fixture\n'
assert types.read_text(encoding='utf-8') == '-- user shared library fixture\n'
assert other.read_text(encoding='utf-8') == '-- unrelated mod\n'
assert all((guard / name).read_bytes() == data for name, data in saves.items())
assert any(p.read_bytes() == old_dll for p in (fresh / 'FDClothingGuard-backups').glob('ue4ss-*/ue4ss/UE4SS.dll'))
checks.append('closed-game runtime update backs up the replaced DLL and preserves settings/shared Lua, unrelated Mods and all four save files')

before = (guard / 'install-state.json').read_bytes()
(bin_dir / 'ue4ss/UE4SS.dll').write_bytes(old_dll)
blocked = run(fresh, staging=True, fake_running=True, expect=False)
assert 'Close the game manually first' in blocked.stderr
assert (bin_dir / 'ue4ss/UE4SS.dll').read_bytes() == old_dll
assert (guard / 'install-state.json').read_bytes() == before
checks.append('simulated running process refuses UE4SS replacement even with staging, without changing files')
(bin_dir / 'ue4ss/UE4SS.dll').write_bytes((ROOT / 'ue4ss-runtime/ue4ss/UE4SS.dll').read_bytes())
run(fresh, staging=True, fake_running=True)
assert all((guard / name).read_bytes() == data for name, data in saves.items())
checks.append('simulated running process allows Mod-only staging when the bundled runtime is already compatible')

conflict = game('loader-conflict')
loader = conflict / 'Paralogue/Binaries/Win64/dwmapi.dll'
loader.write_bytes(b'unrelated fixture loader')
failure = run(conflict, expect=False)
assert 'unrelated dwmapi.dll loader' in failure.stderr
assert loader.read_bytes() == b'unrelated fixture loader'
assert not (loader.parent / 'ue4ss').exists()
checks.append('unrelated loader is rejected before any runtime or Mod installation')

package = BUILD / 'tampered-package'
package.mkdir()
for name in ('Install-ClothingGuard.ps1', 'Install-UE4SS.ps1', 'package-manifest.json', 'ue4ss-runtime-manifest.json'):
    shutil.copy2(ROOT / name, package / name)
shutil.copytree(ROOT / 'fd_clothing_guard', package / 'fd_clothing_guard')
shutil.copytree(ROOT / 'ue4ss-runtime', package / 'ue4ss-runtime')
signature = package / 'ue4ss-runtime/ue4ss/UE4SS_Signatures/FName_Constructor.lua'
signature.write_bytes(signature.read_bytes() + b'\n-- altered fixture\n')
tampered = game('tampered-input')
failure = run(tampered, source=package, expect=False)
assert 'Bundled UE4SS integrity check failed' in failure.stderr
assert not (tampered / 'Paralogue/Binaries/Win64/ue4ss').exists()
checks.append('tampered bundled input is rejected before writes')

assert digest(LIVE / 'Paralogue/Binaries/Win64/Paralogue-Win64-Shipping.exe') == mod['exe_sha256']
assert digest(LIVE / 'Paralogue/Content/Paks/Pak02.pak') == mod['pak02_sha256']
checks.append('protected live game executable and script package hashes remain unchanged; no game was launched or controlled')

result = {'passed': True, 'checks': checks, 'powershell_installer_executed': True,
          'game_controlled': False, 'actual_game_directory_written': False,
          'running_process_simulated': True, 'fresh_game_launch_verified': False}
(ROOT / 'installer-verification.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
