"""Build the complete Release asset from verified Mod and UE4SS inputs."""
from pathlib import Path
import hashlib
import json
import zipfile

ROOT = Path(__file__).resolve().parent
mod = json.loads((ROOT / 'package-manifest.json').read_text(encoding='utf-8'))
base = ROOT / 'dist' / ('FDLocalUnlocks-Playtest-v' + mod['version'] + '.zip')
output = ROOT / 'dist' / ('FDLocalUnlocks-Playtest-v' + mod['version'] + '-with-UE4SS.zip')
runtime = json.loads((ROOT / 'ue4ss-runtime-manifest.json').read_text(encoding='utf-8'))
assert runtime['patched_dll_sha256'] == 'fe439e413adeb048b38243a0e3ea878459b7f879237e20b56845ea121f5316e5'
assert len(runtime['payload']) == 7
replacements = ('README.md', 'REPOSITORY.md', 'Install-ClothingGuard.ps1', 'package-manifest.json')
extra = ('Install-UE4SS.ps1', 'ue4ss-runtime-manifest.json', 'THIRD_PARTY_NOTICES.md',
         'package_with_ue4ss.py', 'verify_installer.py', 'installer-verification.json')
with zipfile.ZipFile(base) as old, zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as new:
    assert old.testzip() is None
    for name, digest in mod['payload'].items():
        path = 'fd_clothing_guard/' + name.replace('\\', '/')
        assert hashlib.sha256(old.read(path)).hexdigest() == digest, path
    for item in old.infolist():
        if item.filename not in replacements:
            new.writestr(item, old.read(item.filename))
    for name in replacements + extra:
        new.write(ROOT / name, name)
    for name, digest in runtime['payload'].items():
        path = ROOT / 'ue4ss-runtime' / name.replace('\\', '/')
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, name
        new.write(path, 'ue4ss-runtime/' + name.replace('\\', '/'))

with zipfile.ZipFile(output) as z:
    assert z.testzip() is None and len(z.namelist()) == len(set(z.namelist()))
    assert len([name for name in z.namelist() if name.lower().endswith('.dll')]) == 5
    for prefix, manifest in (('fd_clothing_guard/', mod), ('ue4ss-runtime/', runtime)):
        for name, digest in manifest['payload'].items():
            assert hashlib.sha256(z.read(prefix + name.replace('\\', '/'))).hexdigest() == digest
    assert z.read('README.md') == (ROOT / 'README.md').read_bytes()
    assert not any(name.endswith(('.pak', '.Cache', '.pdb', '.dmp', '.log')) or any(
        part in name for part in ('outfits.json', 'appearance-local.bin', 'fd_tcode_probe', 'FallenDollPlaytestNR')) for name in z.namelist())
    assert not any(name.startswith('ue4ss-runtime/ue4ss/Mods/') and not name.startswith('ue4ss-runtime/ue4ss/Mods/shared/') for name in z.namelist())

checksums = []
for path in (base, output):
    checksums.append(hashlib.sha256(path.read_bytes()).hexdigest() + '  ' + path.name)
(ROOT / 'dist/SHA256SUMS.txt').write_text('\n'.join(checksums) + '\n', encoding='utf-8')
result = {'passed': True, 'archive': output.name, 'sha256': hashlib.sha256(output.read_bytes()).hexdigest(),
          'mod_payload_count': len(mod['payload']), 'ue4ss_runtime_count': len(runtime['payload']),
          'patched_ue4ss_sha256': runtime['patched_dll_sha256'], 'other_mods_and_user_files_excluded': True,
          'game_controlled': False, 'fresh_game_launch_verified': False}
(ROOT / 'complete-package-verification.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
