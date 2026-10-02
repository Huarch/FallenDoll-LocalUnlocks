# FallenDoll Local Unlocks · v0.8.8

Fallen Doll **Playtest** 本地解锁 Mod，默认开启，无快捷键。完整包已包含兼容 UE4SS，仅支持安装脚本校验通过的游戏版本。

## 功能

- 本地使用全部服装、10 个角色和 604 个有动作资源的姿势。
- 开放亲密等级限制的人物设置，包括阴毛、发色、指甲和已有纹身选项。
- 穿搭、染色、人物外观自动本地保存，支持原有三个服装预设槽和角色/场景恢复。
- 首次进入时提示内容已解锁，自动读取穿搭不重复弹窗。

## 安装与更新

1. 从 [Releases](https://github.com/Huarch/FallenDoll-LocalUnlocks/releases/latest) 下载并解压 `FDLocalUnlocks-Playtest-v0.8.8-with-UE4SS.zip`。
2. 在解压目录打开 PowerShell，运行：

   ```powershell
   .\Install-ClothingGuard.ps1
   ```

   游戏目录不在默认位置时，增加 `-GameRoot "游戏目录"`。已安装同版 UE4SS 时，正在运行的游戏可增加 `-StageForNextLaunch` 暂存 Mod 更新；首次安装或更新 UE4SS 需先退出游戏。
3. 手动启动或重启游戏后生效。

完整包自动安装 UE4SS 和 Mod；已有 UE4SS 配置、其他 Mod 和本地存档会保留。纯 Mod 包适用于已有兼容 UE4SS 的安装。

## 存档隔离

所有服装、染色、服装预设和人物外观保存均留在本地，不覆盖或上传账户原有外观。真实购买状态和亲密等级不变，经验、亲密度及成长同步沿用游戏逻辑。

本地文件位于 `ue4ss/Mods/fd_clothing_guard/`：

- `outfits.json`：穿搭与服装预设。
- `appearance-local.bin`：人物外观。
- 对应 `.bak` 文件用于恢复备份。

未购操作角色的选择只保留在当前游戏进程；服务端是否接受未购内容的成长由服务器决定。

卸载时先退出游戏，再运行 `Uninstall-ClothingGuard.ps1`。下次启动恢复原账户外观，本地存档保留在卸载备份中。UE4SS 会保留，供其他 Mod 使用。

## v0.8.8 更新

减少大厅后台状态落盘、对象查找、角色目录读取及重复界面设置。解锁、本地保存、云端隔离规则保持不变，不修改游戏 EXE、PAK 或签名缓存。

已通过离线回归检查；实际帧率改善及 Desktop/VR 表现需分别确认。

技术记录见 [docs/TECHNICAL_NOTES.md](docs/TECHNICAL_NOTES.md)，开发与验证说明见 [REPOSITORY.md](REPOSITORY.md)。
