# Playtest 亲密功能覆盖检查

检查日期：2026-10-10。依据当前客户端解包的签名脚本缓存、现有 v0.8.56 源码和本次运行日志。此文件记录检查结果，不表示以下功能已经在游戏中全部解锁；本次没有修改运行代码。

## 枚举中的九个入口

`E_AffinityUnlockEntry` 包含九个有效值及 MAX 结束标记。`GetUnlockAffinityLevel` 的实际跳转表对应如下：

| ID | 枚举 | 原等级门槛 | 当前代码覆盖与缺口 |
|---|---|---:|---|
| 0 | Nail | 1 | 指甲/脚趾甲自定义按钮和颜色依赖已有本地 UI 处理。 |
| 1 | Tattoo | 7 | 旧纹身入口；门槛函数走默认值 7，本次未找到当前界面对该 ID 的实际调用。不能直接视为另一套可用纹身目录。 |
| 2 | PubicHair | 4 | 阴毛开关和颜色依赖已有本地 UI 处理。 |
| 3 | BallGag | 4 | 口塞入口存在于枚举；本次未找到统一亲密判断中对此 ID 的实际调用。服装本地可用不等于该入口的独立亲密限制已覆盖。 |
| 4 | Touch | 3 | 未覆盖。预览管理器的 IsOpenRoleHaoGanLv 使用此值；触摸还受 IsCanTouchCharacter、模式、待机动画和触摸时段等条件影响。 |
| 5 | WombTattoo | 5 | 当前人物设置及两个管理器的 GetUnlockTattoo 实际使用此值；既有十项目录扩展和按钮处理属于这条路径。 |
| 6 | WeddingDress | 6 | 未覆盖其亲密判断。已找到待机管理器 IsMaxHaoGan 引用此值；实际婚纱操作入口仍需进一步定位。 |
| 7 | HairColor | 1 | 发色/高光按钮已有本地 UI 处理。 |
| 8 | BreastSize | 4 | 胸部大小滑块已有解锁处理，保留角色本来不支持时的隐藏状态。 |

等级来自缓存字节码：GetUnlockAffinityLevel 位于 4894737；枚举定义位于约 13817313。枚举名称是代码名称，不是对实际可用资源、完整界面或 VR 操作效果的保证。

## 自动实验

自动模式使用另一条路径，不属于上述九项枚举：

1. A_ClientHController.UpdateAutoModeButtonState（6763075）遍历参与角色，跳过不能转为 Avatar 的对象。
2. 对可用 Avatar 调用 BPL_HLibrary.IsPartner（7477207），读取真实 GetRoleFavor，判断等级至少为 2。
3. 任意一位满足条件就启用自动模式按钮；无人满足则调用 U_UI_MenuH.SetAutoModeButtonEnable(false)。
4. 此 UI 方法同时处理 checkboxMain.SetIsEnabled 和 toggleMode.SetUnlock。已有 Mod 没有覆盖这两个状态。
5. OnAutoModeToggleStateChanged 经 EventChangeAutoMode 进入 U_ClientHSpeedCom.ChangeAutoMode，更新控制器 AutoMode。
6. CanAutoPlaySP 另有动画状态、角色状态等条件。开放自动模式按钮不应绕过这些真实运行条件。

本地候选方案是开放原自动模式控件并沿用原事件回调，不修改全局 IsPartner、真实 GetRoleFavor 或成长数据。这里确认的是已检查的客户端路径，尚未单独验证 VR 控件及服务端最终行为。

## 触摸及账户边界

A_PreviewCharacterManager.TouchCharacter（5600988）依据触摸允许状态、界面模式、碰撞结果、待机状态及 IsOpenRoleHaoGanLv 分支选择反应。等级 3 的 Touch 条件还与 IdleCom 的 IsAffinityTimeHead/IsAffinityTimeBreast 等状态一起使用；原代码包含普通反应和亲密时段反应，不能把所有触摸都简化为一个等级开关。

OnTouchCharacter（5613756）会订阅 OnRoleTouched 并调用 RolesSystemProxy.TouchRole。这是账户接口调用证据，不能把整条触摸路径视为纯本地视觉功能；本次未调用该接口或验证服务端响应。

后续实现需要分开处理本地输入/动作与成长请求：正常、真实符合条件的成长请求继续沿用原逻辑；仅虚拟开放的角色及反应不伪造账户亲密增长或奖励。

## 应保留原计算的内容

还找到 GetRoleFavor 的其他使用者：BPL_HLibrary.IsCrush（等级至少 5）、实验 GetInitialEcstasy、亲密面板与升级/赠礼回调、药剂相关 UI。IsCrush 被实验状态/数值显示控件调用。因此不能通过全局伪造亲密等级同时开放全部内容。

真实等级、经验、赠礼消耗、升级、礼盒领奖、实验初始数值和正常成长同步继续沿用游戏逻辑。口塞、婚纱和旧纹身入口仅确认到上述证据范围，未宣称完整实现。

## 当前运行证据

本次日志确认 v0.8.56 加载，并出现 `LOCAL settings original event completed -> hair/tattoo controls reopened`。这证明新面板事件已实际触发，不能据此推定所有未购角色、全部功能或 VR 均成功。

原检查结论：当时 v0.8.56 主要覆盖五类外观 UI 入口及纹身目录，触摸和自动实验尚未实现。

后续 v0.8.57 已加入原自动实验开关的本地开放，实际效果待验证。用户要求触摸暂不制作。口塞、婚纱等级入口及旧纹身入口仍需要分别核对，不能用“亲密相关全部解锁”概括现状。
