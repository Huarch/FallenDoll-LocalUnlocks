[CmdletBinding()]
param([string]$GameRoot = 'D:\SteamLibrary\steamapps\common\Operation Lovecraft Fallen Doll Playtest')
$ErrorActionPreference = 'Stop'
$root = [IO.Path]::GetFullPath($GameRoot).TrimEnd('\')
$mods = Join-Path $root 'Paralogue\Binaries\Win64\ue4ss\Mods'
$target = [IO.Path]::GetFullPath((Join-Path $mods 'fd_clothing_guard'))
$stateFile = Join-Path $target 'install-state.json'
if (!(Test-Path -LiteralPath $stateFile)) { throw 'No owned clothing guard installation found.' }
$state = Get-Content -LiteralPath $stateFile -Raw | ConvertFrom-Json
if ($state.game_root -ne $root -or [IO.Path]::GetDirectoryName($target) -ne [IO.Path]::GetFullPath($mods)) {
    throw 'Recorded installation does not match the exact owned Mod directory.'
}
$exe = Join-Path $root 'Paralogue\Binaries\Win64\Paralogue-Win64-Shipping.exe'
$running = @(Get-CimInstance Win32_Process -Filter "Name = 'Paralogue-Win64-Shipping.exe'" | Where-Object { $_.ExecutablePath -eq $exe })
if ($running.Count -gt 0) { throw 'Close this game manually before uninstalling; native guards cannot be safely unloaded during the session.' }
$backup = Join-Path $root ('FDClothingGuard-backups\uninstall-' + (Get-Date -Format 'yyyyMMdd-HHmmss-fffffff'))
New-Item -ItemType Directory -Path $backup -Force | Out-Null
# Resolve and verify the exact owned child before any recursive operation.
$resolved = (Resolve-Path -LiteralPath $target).ProviderPath
if ($resolved -ne $target -or (Get-Item -LiteralPath $target).Attributes -band [IO.FileAttributes]::ReparsePoint) {
    throw 'Unexpected resolved target or reparse point; refusing recursive removal.'
}
Copy-Item -LiteralPath $target -Destination (Join-Path $backup 'fd_clothing_guard') -Recurse
$modsFile = Join-Path $mods 'mods.txt'
Copy-Item -LiteralPath $modsFile -Destination (Join-Path $backup 'mods-before.txt')
$lines = @(Get-Content -LiteralPath $modsFile | Where-Object { $_ -notmatch '^\s*fd_clothing_guard\s*:' })
[IO.File]::WriteAllLines($modsFile, $lines, [Text.UTF8Encoding]::new($false))
Remove-Item -LiteralPath $target -Recurse -Force
Write-Output ('Removed local wardrobe/pose/role/appearance helpers; local outfit, appearance files and logs preserved in ' + $backup)
Write-Output 'Next manual launch restores original pose/role/appearance reads and normal clothing/appearance writes. Withdrawn outfit Mods remain disabled.'
