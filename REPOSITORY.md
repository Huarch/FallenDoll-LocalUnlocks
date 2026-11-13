# FallenDoll-LocalUnlocks

Private archive of the independent Fallen Doll Playtest local unlock Mod, v0.8.76 for Playtest 0.9.1 (source snapshot and native helpers; no new release package).

## Install

Use the complete package in `dist/FDLocalUnlocks-Playtest-v0.8.53-with-UE4SS.zip`, or run `Install-ClothingGuard.ps1` from this repository on the supported Windows installation. Pass `-GameRoot` for a different installation path. The installer validates the exact game build, backs up the existing Mod and preserves local save files. A manual game restart is required. The complete package installs the verified Playtest UE4SS runtime when needed, preserves existing settings/shared Lua files and other Mods, and backs up replaced runtime files. An unrelated dwmapi.dll loader is refused. UE4SS is retained when uninstalling only this Mod.

See README.md for features, isolation rules, rollback and performance changes. This repository is independent of the public MotionBridge and MotionBridge-GameMod repositories.

## Offline Lua verification

Python 3 and the dependency in requirements-dev.txt are required. Run:

```powershell
python -m pip install -r requirements-dev.txt
python verify_local.py
python verify_presets.py
python verify_customization.py
python verify_tattoos.py
python verify_customization_names.py
python verify_startup_lua.py
python verify_pose_interface.py
python verify_notifications.py
python verify_performance.py
```

Native build and fixture scripts require Windows x64 clang with the MinGW toolchain. v0.8.63 rebuilds the appearance and pose helpers with the wide near-memory allocator already used by the clothing helper. Do not run the three native builds concurrently because they share an output directory. Performance verification uses the prior payload under regression/v087 only as comparison inputs; preset verification uses regression/wardrobe-v088.lua so it also works after new commits and from extracted packages. The active runtime payload is fd_clothing_guard at the repository root. Do not install the regression payload.

The recorded performance reductions are simulated Lua call counts, not measured FPS gains. Actual rendering, server progression acceptance and Desktop/VR behavior require separate game testing.

The repository and distribution exclude local outfit/appearance saves, game packages, signed script caches and live diagnostic responses. Third-party license notices remain included.

## Complete package

Run `python verify_installer.py` to check fresh installation, updates, loader conflicts and save preservation in isolated game-directory fixtures. No game is launched. Then run `python package_with_ue4ss.py` to build the complete asset using the original Mod ZIP and the hash-verified UE4SS inputs. Compatibility source and license details are in THIRD_PARTY_NOTICES.md.
