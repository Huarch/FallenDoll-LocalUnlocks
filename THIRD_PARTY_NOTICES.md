# Third-party notices

## UE4SS

The optional bundled Playtest runtime uses the official RE-UE4SS experimental package `zDEV-UE4SS_v3.0.1-1093-gba2efd55.zip`, with the locally built UE 5.7 compatibility DLL from [Huarch/RE-UE4SS commit 063a61c](https://github.com/Huarch/RE-UE4SS/commit/063a61c2f7131f5412cb87f652c788b05de52cc4). The related reflected-property layout is from [Huarch/UEPseudo commit a3c0881](https://github.com/Huarch/UEPseudo/commit/a3c0881c5abdbc31b81e53c9ce50ce451e5ad06b).

UE4SS is licensed under MIT. Its original license is included at `ue4ss-runtime/ue4ss/LICENSE`. The compatibility DLL handles UE 5.7 struct returns and FName validation; it is not a game executable or asset.

Only the loader, runtime DLL, default configuration, required shared Lua files and Playtest FName signature are bundled. No other Mods, crash dumps, logs, symbols, user saves or game data are included.

The Mod's MinHook and JSON license notices remain in `fd_clothing_guard/`.
