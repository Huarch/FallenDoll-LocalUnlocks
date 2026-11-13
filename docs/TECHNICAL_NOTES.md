# Playtest 本地服装、姿势与角色候选 Mod v0.8.62

## v0.8.62 真实运行中的稀疏角色 ID 修正

本次 UE4SS.log 运行区间 2026-10-20 22:35:44–23:19:28，确认 v0.8.61 加载。local H action entered、local H performer playing 均多次触发，但 Character=31、23、20、10、33、32 全部返回 name=nil、account-role-id=nil；只有 Character=0 和 1 建立 Alet/Erika 身份并请求实验服装恢复。整段未出现直接状态保存成功日志，不能把原生捕获文件中的写入等同于该功能已生效。

检查原脚本 CharacterToRoleID（4968156）只把 Character 字节直接转换为 int；RoleIDToCharacter（4988001）做逆向转换；CharacterToRoleName（4967206）直接以该数值调用 GetFemaleByID。RoleIDToIndex 另行调用 RoleIDToAvatarCharacter，证明头像序号与服装角色身份不是同一字段。此前 v0.8.58/v0.8.61 的 0..9 判断及头像枚举名字查询属于错误假设，旧模拟采用的人造映射未能揭示此错误。

现在保持 U_AC_Suit.character、AvatarData.Character、演员 Character 的读取优先级，但接受字节范围内的稀疏值，并仅通过当前账户角色目录的 ID->Name 确认角色。不存在目录项时拒绝，不猜测序号，不硬编码角色 ID。该辅助同时修复房间/实验状态保存及最终演员的实验服装恢复，没有新增回调、扫描或循环。

针对性模拟改为覆盖真实 ID 集 0、1、10、17、20、23、28、31、32、33，在桌面/VR 两条路径核对房间和实验状态保存、归零、远端拒绝、颜色/原始快照/预设保留；服装接口现有检查通过。这里仍是模拟委托和反射，实际游戏效果待重启确认。只替换 main.lua/wardrobe.lua，本地服装文件和原生模块保留。


## v0.8.61 房间与非 Alet 角色的穿着状态保存

用户明确问题范围是房间内和实验中调整穿着状态。最新日志仅有启动与大厅恢复，未记录本次其他角色调整现场。静态检查确认旧 save_experiment_state 必须拥有本地 HPerformer 才继续，因此普通房间直接返回；原同步路径仍有角色资格与未购项过滤，不能作为所有角色的本地保存保障。

沿用原界面状态委托与一次性完成回调：处于本地实验时读取最终女性参与者；处于普通房间时读取 CustomManager.PlayerAvatar，并验证本地玩家归属。保存仍只合并实际演员上同 GoodID/Type 部件的 Stat，保留服装选择、颜色、原始快照及预设，不调用恢复或换装。存在实验上下文而归属不成立时拒绝回退到普通房间角色。

身份读取对齐原 CustomManager.GetCurrentRoleName：优先 U_AC_Suit.character，随后 AvatarData.Character、演员 Character。再从运行时枚举解析名字并查账户角色目录，避免派生演员上的默认字段造成档案误判。此公共身份辅助也用于最终实验服装恢复；不修改游戏数值或账户内容。

扩充针对性检查：桌面/VR 模拟分别覆盖枚举 0、7、9 与不同账户角色 ID，服装组件为 Galatea/ADA 而演员 Character 保持默认值的情况；验证房间无 HPerformer 也能保存，远端房间角色被拒绝、状态归零、颜色及原始档案/预设保留。原多人归属与重试预算检查通过。模拟结果不等于真实游戏确认，当前未证明其他角色的具体运行时阻断点；后续可由 ROOM/EXPERIMENT CLOTHING STATE 保存日志核对。只替换 wardrobe.lua 和 main.lua，没有新增循环或对象扫描，衣橱更换服装及原生隔离模块保持现有实现。


## v0.8.60 多人角色归属与恢复重试限制

2026-10-13 Room_Club 日志中，19:41:34 至 19:42:39 约 65 秒发生 976 次 VR avatar CustomManager unavailable；角色目录读取计数由 2 增至 986，切回 Room_SinglePCMain 后停止。旧 restore_avatar 在判断关联关系之前失效对象缓存、重新读取目录，失败又调用 on_lifecycle；retry_avatars 所触发的失败因此安排下一批 1/500/1000/2000ms 回调，形成持续反馈。日志能证明重复工作，不能量化其在全部卡顿中的比例。

对照已安装 TCode local_player_action_gate.lua：它只读取 RoomManagerBase.OnLocalPlayerActionChanged 的参数槽 3（H=2、DummyH=4、Idle=0），没有判定具体角色所有权。LocalUnlocks 保留同一事件入口，并在实验完成桥回调中先检查该本地状态门。它不能替代角色归属验证。

原 CustomManager.CacheRuntimeReferences 从 GetPlayerPawn(world,0) 初始化 PlayerAvatar。新归属检查使用同一原生接口；还允许由本地 Pawn 对应 CustomManager 所选择的同世界 H 角色。尚无 Pawn 时，只用原生 IsLocallyControlled 的明确结果做回退；身份未确定的对象不创建观察器。归属验证在目录读取和缓存失效之前执行，远端角色的 BeginPlay 不调度恢复。

本地初始化失败由已有回调和 10 秒恢复周期重试，最多三次，间隔至少两秒。失败不调用 on_lifecycle，等待原因只在变化时记录；预算耗尽后暂停该对象，新的角色 ID、地图或实际出现的本地管理器才能恢复尝试。稳定成功标记保留；本地管理器创建后的已有有限唤醒可附加其 Pawn 的委托，不需要扫描全部 Avatar。

针对性 timed-queue 模拟检查：30 个远端实例不会创建接收器、读取目录或添加定时回调；65 秒缺少 CustomManager 不形成自激循环；新本地管理器能恢复已暂停对象；同角色 ID 的远端对象仍被排除；Idle 下实验完成通知不触发工作。原服装、VR 槽位和实验状态保存接口检查通过。实际桌面/VR 多人帧时间仍待运行验证。只更新 main/events/wardrobe 三个脚本，云端隔离和本地存档保留。


## v0.8.59 实验状态写入当前本地穿搭

静态缓存确认 CustomManager.SetNewCustomWidget 把 NewWidget.UI_InGame_Costume 和 UI_InGame_Customize 的 EventDressSelecterChange 绑定到 OnChangeDressState；后者改变最终角色后调用 SynchronizeClothesEquipment(false)。该同步路径包含 CanWriteRoleClothesToBackend 和 SanitizeWornClothesByOwnership，不能可靠保留本地未购内容。

使用已在启动时注册的原生事件桥，追加观察这两个面板的原状态选择、特殊服饰状态、全部脱下和重置事件。只绑定已由原回调关联到该 CustomManager 的委托。按最终本地 HPerformer、女性参与者索引及角色枚举映射存档身份；一条一次性延迟让原处理器完成，随后从实际演员的 U_AC_Suit.GetWornClothes 读取各部件 Stat。此函数只有一个 Out_WornClothes 输出数组，按照 UE4SS 的输出参数机制传入 Lua table，校验返回数据后只合并同类型、同 GoodID 的状态，不增删已选服装。

保存沿用当前本地档案的颜色与标志，不改原始快照或三档预设。原处理器产生的、可能过滤未购项的捕获通过 overlay.ingest 的可选完整本地替代档案消费，避免后续周期恢复覆盖本次状态。同步已知衣橱会话标记，但不触发生命周期重载、换装或物理刷新。服装面板构造后只进行有限的委托附加尝试，兜底沿用原 10 秒周期，没有新增持续检测。

针对性模拟检查覆盖 Desktop/VR 标志、穿着状态 0/1/2、归零、未购服装与染色保留、原始快照及预设不变、旧捕获不回写、隔离失效和远端 HPerformer 拒绝、保存不调用恢复。原服装接口检查通过。真实游戏界面委托与反射读取尚待用户运行确认；不修改原生隔离模块或游戏缓存。


## v0.8.58 实验服装恢复回归修正

历史会话中，2026-10-05 用户确认 v0.8.49 换装函数方式能产生效果，要求撤回 v0.8.50/v0.8.51 数据刷新方案；v0.8.52 因而恢复 OnRolePresetEquipped。当前仍使用此入口，并在调用期间临时提供最终 HPerformer 与 InHMode 上下文，结束后恢复字段。

v0.8.53 增加的角色身份读取把最终演员 Character 的 E_EnumAvatarCharacter 值直接作为账户 F_Role.ID，两个 ID 域不同。现在从运行时枚举解析角色名，再由账户角色目录映射本地存档 ID。多女性实验优先使用 AnimInstanceList 中的女性列表和 FemaleSelectIndex；只有列表缺失时才回退到 FemaleAnimInstance。

2026-10-11 读取的 VR 日志中，出现一次 Lua::Registry::get_function_ref 的 Ref was not function 错误，随后 LocalUnlocks 未记录实验开始或完成事件；MotionBridge 同一局的实验 action 事件继续触发。该错误无堆栈或 Mod 归属信息，不能据此确定具体失效回调。持久化原生 bridge/action、地图和 BeginPlay Hook 改到主 Lua 启动阶段统一注册；人物设置和服装模块共享 bridge Hook，接收器与原订阅者保持独立。已有工作队列增加 10 秒未完成恢复和过期回调代次检查，正在执行的回调不被替换，没有新增循环或全局扫描。

针对性 Lua 模拟检查覆盖枚举 0 到不同账户 ID 的映射、多女性选择、最终完成前不换装、上下文还原、无待机重复恢复、回调丢失后的队列恢复以及原设置事件的解锁修正。模拟不重现 UE4SS 注册表内部行为，不证明本次引用错误已在运行时消失；实际桌面/VR 实验服装效果均待用户手动验证。只替换 Lua 脚本，不修改签名缓存、本地服装文件或原生隔离模块。


## v0.8.57 本地自动实验开关

按用户指示暂不修改触摸。新增 auto_mode.lua，仅在同世界的唯一 A_ClientHController.HWidgetNew 指向目标面板、MyHPerformer 为本地实验对象时，调用原 U_UI_MenuH.SetAutoModeButtonEnable(true)，同时开放 checkboxMain 和 toggleMode.IsLock。执行前验证该反射方法只有 IsEnable 一个 BoolProperty 参数；稳定开放的控件不重复调用。保存原控件状态，隔离验证失效时恢复。

不会切换 checkbox 的选中状态，不设置控制器 AutoMode，不调用原自动播放或账户成长接口。玩家操作原开关后，既有 EventChangeAutoMode/ChangeAutoMode 执行原播放流程，CanAutoPlaySP 的动画和运行条件保留。GetRoleFavor、IsPartner 及实验初始数值均不修改。

面板/控制器创建通知只唤醒此 UI 模块，随后有两次一次性初始化回调；这些创建通知不会主动执行服装恢复。地图与实验生命周期复用现有唤醒，兜底复用原 10 秒恢复周期；稳定对象查询使用事件失效缓存，没有新增周期循环。

针对性模拟检查通过：本地/同世界/唯一拥有关系、重复刷新无新对象扫描与设置、原开关状态不被主动切换、原界面重锁纠正、隔离失效恢复、反射签名变化拒绝。服装流程原检查通过。真实桌面/VR 控件和播放效果尚待确认。

## v0.8.56 原设置按钮与角色切换事件恢复

2026-10-10 v0.8.55 日志确认可见性观察器已注册、Talon 与 ADA 均执行过解锁，且一次人物外观写入确已被隔离并本地保存。但新的 Talon 实例快照仍显示毛发/纹身开关为 HitTestInvisible、对应锁定提示为 Visible，纹身选择器 IsLock=true、IsEnabledChange=false、MaxIndex=6。v0.8.7 原脚本通过重复界面检查重新开放控件；v0.8.55 的 UWidget.SetVisibility 观察器未覆盖现场的原刷新路径。缓存中的相关调用是 AngelScript CALLSYS，反射 Hook 注册成功不能证明会捕获这些直接调用。

改用现有原生事件桥：每个人物设置面板共用一个根化原生接收器，绑定原开关/颜色按钮及纹身左右按钮的 OnClicked、EventChangeFemaleCharacter、EventResetDefault、EventChangeHiraColor。原按钮回调继续执行，修正经一次性延迟后排队到游戏线程，合并同一回调中的多个通知。保留 OnSliderChange 的真实管理器订阅者，以兼容纹身角色/世界验证。设置专用事件控制器不注册地图、实验、登录或角色创建观察器。

移除 v0.8.55 的全局 SetVisibility Hook。稳定面板不创建重复接收器，不新增常驻轮询或对象扫描；事件修正仅处理已识别的面板控件，不调用角色重建/换装。真实亲密等级、账户购买与人物外观本地隔离保留原逻辑。检查覆盖绕过反射 setter 的原回调重锁、Talon/ADA 切换、事件合并、原订阅者保留、隔离失效及服装现有流程；实际运行效果待用户手动重启后验证。

## v0.8.55 原人物设置刷新后纹身重新锁定

同日确认大厅恢复调用 `StartChangeCharacter_Delayed` 实际先经 `GetRolesSystemProxy.GetCurrentRole` 和 `SetDisplayedRole` 重设显示角色，然后调用预览管理器 `ChangeCharacter`。运行日志显示预览 ADA（ID33）后大厅恢复请求转成 Alet（ID0），因此开放角色面板时不应调用此函数。大厅恢复现在要求关联 `previewCharacterManager.CharacterUIIsOpened=false`；面板打开或状态未知时不发出重建请求。窗口内换装仍走既有服装回调。

2026-10-10 桌面版开放的 ADA 设置面板只读快照确认：纹身选择器仍绑定四个 Mod 原生桥，但 `IsLock=true`、`IsEnabledChange=false`、`MaxIndex=6`，桌面左右按钮禁用；纹身开关和颜色按钮为 HitTestInvisible，锁定提示为 Visible。日志此前已确认十样式解锁执行过，因此实际问题是原设置刷新覆盖了本地控件状态。缓存代码还确认阴毛开关原回调结束时会调用 `RefreshColorButtonClickState`，该刷新依据真实亲密功能重新锁定纹身控件。

增加原生 `UWidget.SetVisibility` 的后置观察。仅查已识别设置控件的地址映射，状态偏离本地交互目标时排队一次修正；同一次原刷新中的多个变化合并。原刷新结束后再次验证外观隔离，再恢复开关、锁定层和已有十项纹身选择器。稳定控件及无关控件不排队，没有新增定时器或对象扫描。锁定提示使用 Hidden，避免 HitTestInvisible 仍绘制提示图层。

针对检查覆盖原刷新重锁、回调合并、无关控件、隔离失效恢复和既有十项纹身选择及本地化逻辑。模拟检查通过；修复实际效果等待用户手动重启后验证。

安装包位于 [dist](../dist/)，仓库验证说明见 [REPOSITORY.md](../REPOSITORY.md)。

安装目录仍为独立的 `ue4ss/Mods/fd_clothing_guard`。默认开启，没有快捷键。仅支持清单中指定哈希的当前 Playtest；不适用于 Demo、Legacy049。Desktop/VR 各自的实际使用结果需分别确认。

## v0.8.53 VR 最终实验角色恢复

实验角色不使用衣橱预设入口。`A_HPerformer.GenerateCharacter` 生成最终角色后调用 `RefreshFemale`；后者通过 GameState 的 `GetPlayerRoles(PlayerID, Character)` 从 `RoomRolesList` 复制完整 `F_CharacterSetting`，再依次执行角色的服装、人物设置、穿着状态和颜色初始化。

VR 中实验入口和 `HPerformer.EventOnPlaying` 已实测触发，但 `CustomManager.CurrentSelectFemaleData` 没有提供可用身份，而且 VR 衣橱控件在部署后仍可能报告可见，使换装函数在调用前被静默跳过。本版在 `EventOnPlaying` 后直接从 HPerformer 最终女性角色读取 `Character`，并对该 VR 最终实验周期忽略残留的衣橱可见标记。实际套用仍走 `A_CustomManager.OnRolePresetEquipped`，并在调用后恢复管理器原始字段。

## v0.8.49 最终角色列表与换装入口上下文

v0.8.48 实测中 `EventOnPlaying` 已成功触发，但没有执行任何服装写入。原因是完成事件的 HPerformer 尚未写入 `CustomManager.HPerformer`，按字段地址匹配管理器会提前退出。

解包脚本确认 `A_HPerformer.RefreshFemale` 从 `RoomRolesList` 取得 `F_CharacterSetting` 后直接调用最终女性角色的 `ChangeSuit`、`RefreshCustomizationParts`、`RefreshDressState` 和颜色刷新。`A_CustomManager.OnRolePresetEquipped` 能执行同一组可见角色入口，但 `GetCurrentSelectFemale` 要求 `InHMode` 和 `HPerformer` 同时有效。本版按同一世界关联唯一的本地 HPerformer，从其 `AnimInstanceList` 选择 `FemaleSelectIndex` 对应的 `A_CharacterFemale`，并仅在调用期间补齐 `CustomManager.HPerformer` 与 H 分支状态，随后恢复原值。

## v0.8.48 本地 HPerformer 目标选择

v0.8.47 实测确认 `EventOnPlaying` 已绑定并在最终角色生成后触发，但同一时点 `A_CustomManager.InHMode` 仍为 false。旧恢复判断因此忽略实验分支；动作退出后十秒恢复才以普通房间角色执行。

本版保存触发事件的本地 HPerformer 地址，只匹配持有同一 HPerformer 的 CustomManager。调用原始 `OnRolePresetEquipped` 期间临时启用其 H 角色选择分支，使 `GetCurrentSelectFemale` 从最终 `AnimInstanceList` 选择女性角色；调用结束后立即恢复原始 `InHMode` 值。该处理只发生一次，不增加扫描。

## v0.8.47 HPerformer 最终角色完成事件

解包脚本确认 `A_HPerformer.OnRep_CardID` 依次执行 `GenerateCharacter`、`PlayAnim` 和 `ClientInit`，最后广播零参数 `EventOnPlaying`。此前的 `RoomManagerBase.OnLocalPlayerActionChanged` 发生在这个流程之前；在该时点应用服装会写到即将被最终实验角色替换的源对象。

本版保留本地动作 2/4 作为实验生命周期起点，但在收到该动作后暂停实验恢复。Mod 通过原有原生控件桥连接本地 HPerformer 的 `EventOnPlaying`，仅当 `IsMyHPerformer` 为真时建立最终角色就绪令牌。恢复随后使用已有即时、1 ms、500 ms、1000 ms 和 2000 ms 有限确认，不增加常驻扫描。每次正式进入和每次最终角色生成都有独立令牌，较早的源角色恢复不能抑制最终角色的恢复。

## v0.8.46 RoomManager 本地动作事件

v0.8.45 实测日志没有出现 `experiment female BeginPlay` 恢复信号。实验演员创建时 `A_CustomManager.InHMode` 尚未形成可用匹配，说明角色创建仍早于正式实验状态，不能作为完成事件。

MotionBridge 的 Playtest 运行时已经通过 `/Script/Paralogue.RoomManagerBase:OnLocalPlayerActionChanged` 识别本地玩家是否进入 H：回调第 3 个参数是新动作枚举，2 为 H、4 为 Dummy H、0 为退出。本次日志中 action 2 位于最终一组演员生成之后，并早于对应 H Montage 被确认约半秒。LocalUnlocks 现在独立 Hook 同一游戏事件，在 2/4 的非活动到活动转换时建立新的实验恢复令牌，并使用既有即时、500 ms、1000 ms 和 2000 ms 有限确认；0 只关闭状态。角色 BeginPlay 不再触发实验恢复，也没有新增定时扫描。

## v0.8.45 可见实验角色创建事件

v0.8.44 实测中原生保护和本地服装读取覆盖均正常，但部署实验时没有收到 `EventChangeRoomPresetSlot`、`OnSetAvatarDataFinished` 或 `EventOnFemaleChanged`。日志只记录了最终可见的 `A_CharacterAlet` 与男性参与者 BeginPlay，说明此前使用的服装管理器选择事件不属于实际部署链路。

同一场景中，房间 Avatar 已经完成一次本地恢复；实验管理器可能继续使用相同源 Avatar 地址。旧恢复令牌只有角色 ID 和源 Avatar 地址，因此即使十秒兜底后来识别到 H 模式，也会把它判断为已恢复。本版在 H 模式令牌中加入最新可见女性 `A_Character` 的地址，并在该角色 BeginPlay 后安排有限确认。男性参与者、非 H 模式角色及普通衣橱重建不会触发这条路径。每个实际实验角色实例只恢复一次，没有新增常驻扫描。

## v0.8.44 完整安全近地址窗口

本次实际启动中，原生保护层连续八次在第一个 `ClothesEquip` Hook 返回 `MH_ERROR_MEMORY_ALLOC`。状态记录为 `allocator=both_failed`、`virtualalloc2_win32=8`，随后按安全规则回滚并停用全部本地解锁。游戏程序、目标字节和安装文件哈希均正确；失败发生在跳板内存分配阶段，与 v0.8.43 的 Lua 实验事件修改无关。

旧分配器只在目标函数前后约 1 GiB 内寻找跳板，而当前 UE 启动布局可能保留整个窗口。本版将范围扩展到保留一个分配粒度余量的完整 signed rel32 可达区间；目标函数到 MinHook relay 的五字节相对跳转仍在 x64 的有效范围内。`VirtualAlloc2` 继续负责原子地址选择，固定地址扫描继续作为兼容回退。七项 Hook 仍作为同一批次验证和启用，任一失败都会移除已创建 Hook 并核对原始字节。

## v0.8.43 实验首次部署服装恢复

实际日志显示实验目标已经写入 `A_CustomManager.targetFemale`，但直到十秒兜底才被发现。首次部署仍使用女性角色索引 0；旧版仅在 `FemaleSelectIndex` 数值变化时处理 `EventChangeRoomPresetSlot`，因此忽略了这次原始选择完成事件。

本版在 H 模式下处理原始 `EventChangeRoomPresetSlot`，即使索引不变也安排即时、500 ms、1000 ms 和 2000 ms 的有限确认。广播发生在 `OnAvatarFemaleChanged` 前，延迟确认会在 `targetFemale`、`CurrentSelectFemaleData` 和服装组件就绪后调用本地覆盖入口。普通预设槽点击即使广播同一事件，也会被角色与 Avatar 恢复令牌拦截，不重复套用服装。

同次日志还显示实验 Avatar 的 `OnSetAvatarDataFinished` 在运行时为不可调用的 `TrivialObject`。旧版把三个委托放在同一个保护块内，第一个失败后会跳过 `OnAvatarInitialized` 和 `EventOnFemaleChanged`。现在三个委托分别尝试并记忆不可用项；一个失败不会影响另外两个，也不会在十秒兜底中反复分配桥接对象。没有增加常驻检测。

## v0.8.42 原生 Hook 近地址分配

实际日志显示本次启动在服装逻辑运行前停用：`MH_CreateHook` 对第一个 `ClothesEquip` 目标连续八次返回 `MH_ERROR_MEMORY_ALLOC`，最终状态为 `hook_batch_failed_rolled_back`。目标字节与程序哈希均已通过，说明失败位于 MinHook 的近地址跳板分配；重复同一 `VirtualQuery` 与固定地址 `VirtualAlloc` 扫描无法改变该进程中的结果。

本版在 Windows 10 RS4 及更高版本优先使用动态解析的 `VirtualAlloc2`，由内核在目标函数前后 1 GiB 的可达范围内原子选择地址，并保留 MinHook 原扫描作为兼容回退。状态文件增加实际分配方式和 `VirtualAlloc2` 错误码。七个 Hook 仍作为一个批次启用，任一创建、排队或应用失败都会移除已创建 Hook、恢复目标字节并保持 LocalUnlocks 停用。

## v0.8.41 H 动画角色切换恢复

`A_CustomManager.OnChangeFemaleCharacter` 只更新 `FemaleSelectIndex`，广播 `EventChangeRoomPresetSlot`，随后由 `OnAvatarFemaleChanged` 把 H Performer 当前角色实例已有的 `AC_Suit.Data` 和 `DIYState` 写入 `CurrentSelectFemaleData`。该链路没有调用 `RolesSystemProxy.GetRoleWornClothes` 或 `OnRolePresetEquipped`，因此角色切换后沿用场景实例服装，不会主动读取本地穿搭。

本版连接原有 `EventChangeRoomPresetSlot`，仅在 `FemaleSelectIndex` 实际变化时安排既有的有限生命周期确认。确认阶段等待 `targetFemale` 和服装组件就绪，再通过原有 `OnRolePresetEquipped` 本地覆盖读取对应角色配置。相同角色、槽位变化和重复广播均被忽略；没有新增常驻循环。

## v0.8.40 运行时入口修正与实验漏事件恢复

v0.8.39 的实际日志显示 `A_ChangeRoomManager:StartChangeCharacter` 没有运行时反射对象，所有大厅重建请求都在调用前失败。精确缓存显示它只负责保存两个动画标志并设置计时器；真正执行角色读取、`GetDisplayedFemaleAppearance` 和 `ChangeCharacter` 的 `StartChangeCharacter_Delayed` 是运行时可调用的零参数函数。本版直接使用后者。

同次实验日志显示三个 Avatar 都成功绑定 `EventOnFemaleChanged`，但部署期间没有收到广播，说明实验目标越过广播点后才被观察。本版在原有生命周期任务与十秒兜底中读取 `A_CustomManager.InHMode`、`CurrentSelectFemaleData.Name`、`targetFemale` 和已初始化的服装组件，并按目标地址只恢复一次。事件若及时到达仍使用相同路径，不增加新的轮询频率。

## v0.8.39 大厅展示角色与实验完成事件

标题大厅的实际展示角色由 `A_ChangeRoomManager.StartChangeCharacter` 创建。旧版只尝试在不活动的预览管理器中恢复，所以本地选项能够出现在服装窗口，人物模型却保持云端穿搭。本版在本地读取覆盖发布完成后，针对 Title 地图的当前 `DisplayedRole` 调用游戏自身的重建入口；角色和管理器地址相同期间只调用一次。

实验部署还会在 Avatar 初始化之后设置当前女性角色。`A_AvatarPawn.OnFemaleChanged` 在该步骤完成后广播 `EventOnFemaleChanged`，而 `A_CustomManager` 此时已提供 `CurrentSelectFemaleData.Name` 与 `targetFemale`。本版在该事件后对实际实验角色调用原有穿搭入口，避免早期恢复被后续部署覆盖。测试夹具验证事件顺序、目标身份和单次大厅重建；实际游戏视觉结果仍需手动重启确认。

## v0.8.38 大厅与实验恢复入口

实际日志显示大厅已经找到本地角色记录并进入 `settling`，但短生命周期预览管理器只产生一个有效样本，未达到原来的三个稳定样本，所以没有调用整套穿搭入口。现在仅在登录、地图、房间或 Avatar 生命周期事件中，对同时具有不可变原始备份和当前本地记录的角色，在第一个有效模型上应用本地穿搭；普通模型重建、换装和手动保存仍走原来的稳定保护。

实验创建的新 Avatar 已安装 `OnSetAvatarDataFinished` 桥接，但实际没有收到该广播。解包逻辑和运行时反射均显示同一类还提供 `OnAvatarInitialized`。本版同时绑定两个事件；正常顺序中前一个事件成功后会忽略紧随其后的初始化事件，实验只发后一个事件时则由它进入同一恢复路径。所有补偿均由事件和有限延迟任务触发，没有新增常驻高频循环。

## v0.8.37 登录与 VR 角色生命周期

解包脚本确认 Desktop 登录链在 `A_LoginManager` 上通过零参数 `EventLoginComplete` 广播完成；`HandlePlayerDataPullCompleted` 负责设置玩家数据完成状态。LocalUnlocks 现在在 LoginManager BeginPlay 时连接该完成事件，并在原生隔离层晚启动时扫描已经存在的 LoginManager 与角色管理器。登录完成、地图和角色生命周期均安排有限的即时、500 ms、1000 ms 和 2000 ms 确认，用于发布本地目录并完成三次稳定验证。

VR 不依赖服装窗口。`A_AvatarPawn.ApplyDeferredAnimInstanceClasses` 在服装组件与物理参数初始化后广播 `OnSetAvatarDataFinished`；Mod 继续将该事件作为主恢复入口，对监听前已经初始化的 Avatar 立即补处理。`U_UICostume` 创建只负责可见目录、按钮和手动预设的补偿刷新。

## v0.8.36 Desktop 窗口稳定确认

实际日志显示本地读取覆盖已经让服装窗口显示退出前的选择，但只出现 `role transition; waiting for stable model/catalog`，没有 `LOCAL RESTORED`。窗口创建的即时处理和 500 ms 延迟最多提供两个稳定样本，而恢复保护要求三个；十秒兜底到来时管理器已经非活动，因此没有调用角色的整套穿搭入口。

本版在同一次 `U_UICostume` 创建事件后增加 1000 ms 的第三次单次确认。三个样本一致后才使用原生 `A_PreviewCharacterManager.OnRolePresetEquipped` 应用本地穿搭。该任务只随窗口创建发生，不形成常驻检测。

## v0.8.35 启动隔离恢复与角色生成时机

本地 `outfits.json` 在进程启动时即可读取，但此时登录页没有 Desktop 角色，VR 也要进入场景后才会生成操作角色。因此穿搭应用继续绑定到 Avatar 初始化和地图/角色生命周期：Desktop 登录后恢复，VR 进入场景并生成操作角色后恢复。

一次实测启动中，原生保护层在首个 Hook 创建阶段返回 `MH_ERROR_MEMORY_ALLOC`，状态为 `hook_batch_rolled_back_retry_pending`。服装记录已经保存，但安全门使 Lua 解锁与恢复模块没有启动。本版在该状态下增加仅限启动阶段的一秒查询；实际 Hook 尝试仍由原生端的退避和八次上限控制。保护层成功或返回不可重试状态后，一秒查询立即停止，不进入游戏期维护。

## v0.8.34 Desktop 按钮绑定与实验恢复

本次实际测试运行于 `Room_SinglePCMain`。日志中原生 `ClothesSavePreset` 与 `ClothesEquipPreset` 计数增加，但没有 `SavePreset`、`LoadPreset` 或换装委托桥接日志。原因是 Desktop 的委托安装仍要求 `controller.can_save` 完成后台稳定判断；维护间隔已降为十秒后，这会使面板打开后的按钮在数十秒内没有本地监听。

现在开放的 Desktop 衣橱只要已经验证实际角色、DisplayedRole/UI 角色一致、非空服装目录和原生隔离状态，就立即绑定保存、载入、穿上、脱下和预览委托。恢复失败后的保护仍由显式保存处理器执行，不会用不确定模型覆盖已有本地档位。三个槽位的本地 UI 状态也不再等待后台稳定样本。

Desktop 实验恢复沿用已初始化 Avatar 的即时路径，并支持同世界唯一 `InHMode` 管理器及匹配的 `CurrentSelectFemaleData.Name`。原生 `A_CustomManager.OnRolePresetEquipped` 自身会在 H 模式下选择 `HPerformer` 的当前女性角色并刷新服装、穿着状态和颜色。

## v0.8.33 VR 精确管理器与实验角色

v0.8.32 实际日志中 `ClothesSavePreset` 与 `ClothesEquipPreset` 的拦截计数增加，但没有任何 VR 按钮桥接日志。本版 UE4SS 的 `FindAllOf` 是精确类查询，父类 `A_PreviewCharacterManager` 不会返回 `A_VR_PreviewCharacterManager` 实例。现在两类分别查询并按对象地址去重，实际 VR 管理器可以绑定保存、载入及换装委托。

进入实验时日志出现新 Avatar 的桥接安装，但没有后续 `OnSetAvatarDataFinished` 回调，说明该对象在观察器安装前已越过广播点。绑定时会检查 `bAvatarHasInitialized` 并只触发一次同一恢复路径；Avatar BeginPlay 另安排一次两秒重试。`InHMode` 下实验女性角色由 `HPerformer` 管理，不一定等于 `CustomManager.PlayerAvatar`，因此按同世界唯一 H 模式管理器及 `CurrentSelectFemaleData.Name` 关联后，继续调用游戏原生 `OnRolePresetEquipped`，由游戏自己的 H 模式分支更新当前实验角色。

## v0.8.32 VR 角色加载事件与本地穿搭

当前 Playtest 的 `A_AvatarPawn.ApplyDeferredAnimInstanceClasses` 在服装组件重新应用、胸部物理参数恢复并设置 `bAvatarHasInitialized=true` 后，依次广播 `OnSetAvatarDataFinished` 和 `OnAvatarInitialized`。本版将前者作为 VR 自动恢复的主入口：委托到达时按该 Avatar 反查同世界且持有它的 `A_CustomManager`，读取 `AvatarData.RoleId`，再应用该角色在共享 `outfits.json` 中的当前穿搭。

恢复令牌使用角色 ID 与 Avatar 地址。同一 Avatar 上的普通换装不会重复恢复；切换角色后再切回、或新实验创建新 Avatar 并完成初始化时会建立新恢复周期。换装面板可见且同角色 Avatar 因换装重建时保留当前选择，避免旧穿搭覆盖用户刚完成的操作。10 秒房间检查仅是漏事件兜底。

VR 自动保存监听 `Equip`、`Unequip`、`preview`、`EventFullDressSelecterChange` 和 `EventResetAllClothState` 原始界面委托。原生拦截层提供本次写入参数，Lua 仅在事件后提交对应角色的当前穿搭；漏掉委托时，10 秒守护握手可按递增序号补消费一次。三个预设卡片仅修改当前 UI 的本地锁定状态，保存和载入继续由 `Btn_Save.OnClicked` 与 `Btn_Reset.OnClicked` 触发，不修改账户槽位或云端数据。

## v0.8.31 Desktop 手动预设保存

实际日志确认预设 2、3 的按钮委托和槽位索引均正常，但换装或载入后的控制器处于 `settling`，手动保存会等待三次后台样本。维护间隔为十秒，因此显式保存被错误暂停数十秒，槽位没有生成，随后载入只能报告无本地预设。

手动保存现使用同一次按钮事件中已验证的开放界面、DisplayedRole/UI 角色一致性、非空服装目录和原生隔离状态，直接快照当前穿搭并写入所选槽位。后台稳定门仍用于自动保存和关闭界面恢复，避免过渡模型覆盖当前本地穿搭。成功通知只在本地文件提交完成后显示。

## v0.8.30 VR 单次恢复边界

v0.8.29 把 VR 自动恢复全部跳过，导致云端服装读取被隔离后没有本地流程初始化实际角色。现在以同世界 `A_VR_RoomManager` 地址和 `RoleId` 作为恢复生命周期：首次进入房间、切换角色或进入新的 VR 场景时恢复一次。

普通换装可能短暂移除或重建 `A_CustomManager`、Avatar 和服装组件，但稳定的 VR 房间实例不变；已完成标记会跨过这些重建，不重复调用整套预设路径。同场景部署或更换实验也不建立新的服装恢复周期。手动预设载入完成后同步更新同一标记，后续维护不会重放旧穿搭。

## v0.8.29 VR 自动恢复取消

同世界存在有效 `A_VR_RoomManager` 时，该 `A_CustomManager` 被明确识别为 VR 房间。`restore_room` 在读取或应用任何本地穿搭前直接退出并清除该管理器的临时恢复状态，因此启动、地图、角色、Avatar、服装组件及房间管理器生命周期均不会在 VR 自动调用整套预设应用。

VR 的实际 `Btn_Save.OnClicked` 与 `Btn_Reset.OnClicked` 手动档位路径保留。Desktop 房间没有同世界 VR 管理器，继续使用原有自动保存和单次自动恢复。该判断不依赖地图名称或界面语言。

## v0.8.28 自动恢复边界

实际日志显示普通换装期间服装写入计数增加后仍出现 `ROOM RESTORE REQUESTED`。恢复令牌原先包含 Avatar 和 `AC_Suit` 组件地址，而游戏可以在同一角色换装时重建这些对象；广泛的 `PreviewCharacterManager`、`BaseAnimCharacter` BeginPlay 信号也会清空房间状态，因此同一角色会被错误识别为新生命周期。

本版将房间状态继续按实际 `CustomManager` 实例隔离，但恢复令牌只使用 `role-id:<ID>`。BeginPlay 唤醒仅接受实际 `CustomManager` 与 `ChangeRoomManager`；预览管理器和角色模型创建不再清空恢复状态。VR 使用 `UICostume:IsVisible()` 判断真实编辑状态，面板可见时跳过恢复且保留原状态，因此关闭同一角色的换装面板不会补触发恢复。地图加载、房间管理器重建和实际角色 ID 变化仍可建立新的单次恢复。

## v0.8.27 VR 按钮事件与待机调度

VR 的 `UICostume.SavePreset`、`LoadPreset` 逻辑委托在实际管理面板中不会分发，因此 v0.8.26 临时读取原生守护计数。v0.8.27 改为连接实际 `Btn_Save.OnClicked` 和 `Btn_Reset.OnClicked` 多播委托；原游戏处理和云端写入拦截仍照常运行，本地保存或载入在同一次按钮点击中完成。三个按钮的原始锁定样式不修改。

主循环不再每 0.5 秒或 1 秒向游戏线程投递工作。衣橱构建、换装按钮、保存/载入、地图加载和角色创建通过事件唤醒；衣橱构建有一次 500 ms 初始化重试，地图或角色生命周期有一次 2 秒稳定恢复。两者都是单次回调。除此之外只保留每 10 秒一次的恢复检查，用于补偿遗漏的对象创建或守护状态变化。

原生捕获文件只在服装参数确实发生变化后写一次；Lua 仅在手动保存按钮事件中消费 VR 捕获，所以普通 VR 换装不会写入 `outfits.json`。离线测试覆盖实际按钮委托、单次绑定、三个档位、部件状态、通知、十秒恢复周期和云端隔离；真实 VR 按钮分发及物理表现仍需手动重启确认。

## v0.8.26 VR 手动档位与按需检查

v0.8.25 实际日志中 `ClothesSavePreset` 和 `ClothesEquipPreset` 计数都已增加，但没有进入本地 VR 保存/载入日志。旧上下文先从 `A_VR_RoomManager.PlayerAvatar` 出发，再要求 `A_CustomManager.PlayerAvatar` 与其对象地址完全相同；实际运行中的两个引用没有通过这层关联，因此保存提示来自游戏原流程，本地载入则在应用和通知前退出。

本版在手动动作到达时，直接查找同世界唯一、非 H 模式且持有已初始化 `PlayerAvatar` 的 `A_CustomManager`，再从该 Avatar 的 `RoleId` 建立共享 `role-id:<ID>`。载入使用该 CustomManager 的整套预设回调，原生提示被静默清理后由 Mod 显示一次本地载入通知，避免提示路径随 VR Viewport 不同而丢失。

VR 普通换装不再自动写入 `outfits.json`。原生服装参数只暂存在进程内存中；仅当用户点击保存档位时，原生探测才生成带当前 nonce 的捕获文件，Lua 随后将它写入当前穿搭和所选档位。VR 面板不可见时不检查预设计数；可见时每 2 秒检查一次，只执行缓存对象读取和一次守护状态请求，不运行 VR 服装目录、解锁按钮或预览角色扫描。按钮及锁定样式保持游戏原状。

Desktop 保存、载入和自动保存仍由原按钮委托直接触发。VR/desktop 都继续使用同一个 `outfits.json`；VR 场景和角色生命周期恢复保留，空闲房间兜底扫描为 5 秒。

针对性验证覆盖 VR 原按钮样式不变、手动保存、实际 Avatar 载入、部件状态、保存/载入通知以及无 VR 自动保存；UE 对象和通知为模拟，真实 VR 结果需安装后确认。

## v0.8.25 部件穿着状态与检查频率

`F_IDAndStat` 的第三个 32 位字段是服装部件穿着状态。旧版原生捕获只保存 ID 和部位，二进制覆盖又把该字段固定为 0，所以整套服装能够保存和恢复，解开或半脱状态会丢失。本版捕获并验证 0–2 的原生状态；0 继续省略以兼容旧 JSON，1–2 写入可选 `stat` 字段，覆盖恢复时再原样编码。原账户预设的同一字段也会进入只读本地副本。

基础观察器改为每 1 秒一次。衣橱可见或生命周期后的四秒稳定期内，每秒处理界面和恢复；原生服装状态最多每 2 秒核对一次。衣橱不可见时，完整衣橱/房间扫描每 5 秒一次。角色/姿势及人物设置原生健康检查每 10 秒一次，角色名称目录每 30 秒兜底刷新一次；换装按钮、保存、载入、地图载入和角色创建仍由既有事件立即触发。

VR 手动载入回到实际操作角色所属的 `A_CustomManager.OnRolePresetEquipped`，该路径会消费完整 `F_IDAndStat` 并保留原生成功提示。自动场景恢复仍静默且每个角色/Avatar/组件生命周期只执行一次。

针对性验证覆盖本地二进制覆盖中的非零状态、VR 档位保存和载入后的状态值、旧预设兼容及新的调度间隔。真实 Desktop/VR 视觉结果需在安装后分别确认。

## v0.8.24 VR 实际角色载入路径

v0.8.23 实际日志捕获到 13 次 `ClothesEquipPreset`，13 次均进入本地载入分支，但全部只证明 `A_CustomManager.OnRolePresetEquipped` 已被调用。该同名回调依赖 CustomManager 的内部 `ClothingList`、`EquippedClothing` 并逐件比较；连续 VR 载入后，这些编辑器状态可能与实际操作角色脱节，因此日志显示成功但画面不再变化。该回调开头创建的提示又被自动恢复使用的静默包装移除，后加的普通 Viewport 通知在 VR 中不可见。

缓存中另一个 `A_PreviewCharacterManager.OnRolePresetEquipped` 是 VR 管理器继承的原路径：它读取本地覆盖后的整套服装和颜色，构建 `F_CharacterSetting`，随后直接调用 `PlayerAvatar.ChangeSuit`、`RefreshSuitState`、`RefreshCustom` 和服装颜色刷新，并在完成后调用管理器自己的 `ShowLoadSuccTip`。本版仅将 VR 面板的手动载入切换到该路径，并保留其原生成功提示。关闭面板后的场景/角色生命周期恢复仍使用静默的 CustomManager 路径，不增加通知或重复恢复。

针对性验证覆盖 VR 手动载入使用 preview manager、实际角色服装变化、原生成功提示未被清理，以及房间恢复计数不因手动载入增加。真实 VR 视觉结果仍需重启验证。

## v0.8.23 VR 档位分发与单次恢复

实际运行日志显示，VR 点击保存和载入时，原生 `ClothesSavePreset`、`ClothesEquipPreset` 计数持续增加，但继承的零参数 `UICostume.SavePreset`、`LoadPreset` 委托没有触发 Mod 回调。因此上一版虽然解锁了三个按钮，却没有收到真正的载入操作。本版读取既有原生守护状态中的两个计数，将新增操作映射到当前 `CheckedSlotIndex`；保存仍在本地文件提交成功后通知，载入仍使用本地档位并应用到实际操作角色，不写入账户预设。

日志还显示，每次原生换装自动保存后都会再次出现 `ROOM RESTORE REQUESTED`。原因是恢复令牌包含完整穿搭内容，用户每换一件服装都会被当作需要重新恢复，随后再次调用整套预设路径，形成可见的快速切换。`OnRolePresetEquipped` 经缓存逻辑确认仍是实际角色整套穿搭入口；本版保留该入口，但恢复令牌只使用角色、Avatar 和服装组件身份，每个生命周期只调用一次。普通换装、染色及其本地自动保存不会重放整套预设；换角色、重建 Avatar、切换场景时仍会恢复。

针对性验证覆盖 VR 原生保存/载入计数、三个本地档位、角色实际应用，以及服装 ID 变化不会触发第二次房间恢复。UE 反射和原生计数在测试中为模拟；真实 VR 按钮和视觉切换仍需重启验证。

## v0.8.22 VR 实际角色换装面板

实际 VR 只读检查确认，管理换装面板打开时 `A_VR_PreviewCharacterManager.ClothingList`、染色数组和 `UICostume.CurrentItemDatas` 均为空；三个 `UI_CostumeButtonPlan_C` 控件及 `CheckedSlotIndex` 仍然存在。此前逻辑要求非空服装目录，导致档位解锁、按钮绑定和本地读取均不会执行。

本版将 VR 面板视为实际操作角色的控制界面：要求同世界唯一的已初始化 `A_VR_RoomManager.PlayerAvatar`，再要求唯一且指向同一角色的 `A_CustomManager`。当前穿搭继续由原生拦截捕获到共享 `outfits.json`；手动保存先吸收最新捕获再写入对应本地档位，手动载入和启动恢复通过实际角色的 `OnRolePresetEquipped` 路径应用。VR 管理器长期为真的 `CharacterUIIsOpened` 不再阻断该实际角色恢复，桌面预览编辑门控保留。

针对性 Lua/JSON 校验覆盖空 VR 目录、三个锁定档位、本地保存、载入和重启恢复；UE 反射与真实按钮分发仍需重启后的 VR 实测确认。

## v0.8.21 VR 操作角色身份与桌面互通

实际 VR 只读检查确认：角色面板选择 ID 31 时只有 `WantToSelectRole=31`；完成操作角色切换后，预览管理器、角色面板和衣橱字段均回到 0。与此同时，同世界 `A_VR_RoomManager.PlayerAvatar` 指向已初始化的 `AvatarPawn_Single_C`，其 `AvatarData.RoleId=31`。因此界面字段不保存最终操作角色身份，实际玩家角色才是权威来源。

本版在 VR 中要求同世界唯一、已初始化的 `PlayerAvatar`，使用其 `RoleId` 建立角色键，并用实际角色及其 `AC_Suit` 进行恢复验证。角色键格式仍为 `role-id:<角色ID>`，文件仍是同一个 `outfits.json`，因此桌面与 VR 的当前穿搭和三个预设档位直接互通。桌面继续使用原显示角色路径。

## v0.8.19 VR 无预览角色指针

v0.8.18 的实际 VR 日志进一步确认 `A_VR_PreviewCharacterManager.Character` 与其 `UICostume.Character` 均为空；同时原生服装事件连续写入本地当前穿搭，证明服装目录与染色状态仍由管理器维护。旧上下文因此阻止了本地恢复、UI 事件绑定和三个档位接管。

本版允许精确的 VR 管理器在没有反射角色指针时，依靠管理器关联的服装 UI、同一世界、显示角色或当前 UI 角色及非空服装目录建立上下文。模型组件仅用于三个组件专属颜色开关；组件不可见时不再让它们阻止服装和染色恢复。桌面上下文未放宽，云端写入拦截不变。

## v0.8.18 VR 预览角色来源

v0.8.17 的实际 VR 日志证明自动保存事件已触发并写入本地文件，但恢复和 UI 档位仍停在 `Character absent`。原因是 `A_VR_PreviewCharacterManager.Character` 在该界面为空；实际预览模型由对应 `UICostume.Character` 持有。`UICostume.CurrentAvatarCharacter` 经签名缓存确认是枚举值，不能当作 Actor。

本版仅在精确的 VR 管理器上使用同一服装界面的有效 `Character` 作为模型来源，并继续校验 UI、世界、显示角色和服装目录。桌面管理器仍要求自身 `Character` 有效。模型来源同时用于本地状态令牌、颜色标志读取、恢复验证、自动保存和三个预设档位。离线测试使用 `manager.Character=nil` 的 VR 结构覆盖重启读取、自动保存、保存及载入；真实 VR 仍需重启验证。

## v0.8.17 VR 衣橱本地状态

实际 VR 日志显示 `A_VR_PreviewCharacterManager` 的 `CharacterUIIsOpened=true`，同时其继承字段 `IsActived=false`。旧逻辑先按该字段退出，所以没有进入本地当前穿搭恢复、自动保存事件绑定及三个预设档位处理；原生服装云端写入拦截仍处于就绪状态。

本版仅对精确的 `A_VR_PreviewCharacterManager` 放宽该继承字段门控。角色模型、UI、世界、显示角色和服装目录仍需全部通过原校验；普通桌面管理器的 `IsActived=false` 仍会被拒绝。离线测试覆盖 VR 当前穿搭跨 Lua 会话读取、穿搭事件自动保存、档位保存与载入。实际 VR 显示和跨场景结果需手动重启验证。

## v0.8.14 纹身名称跟随游戏语言

用户报告完整目录名称变为英文。v0.8.13 实际日志已确认从 `/Script/Angelscript.E_EnumAvatarCharacter` 建立十项目录；名称问题来自 Mod 直接写入英文角色标识。当前签名脚本的原 `GetUnlockTattoo` 对实际角色名调用 `GetLanguage`，Celia 使用键 `CELIA`。`GetLanguage` 进一步调用当前 `U_BP_TranslationSystem.FindTheMatchSubStr`，根据系统 Language 字段选取原翻译，空语言项沿用游戏自己的英文回退。

本版使用同一翻译方法及角色键。当前进程只读反射确认 Key 为 NameProperty、MatchStr 为 FString 输出、ReturnValue 为 BoolProperty，实际调用前再次校验。原实现可能在输出有效文本时返回 false，因此以有效的 MatchStr 为准。仅选择属于当前 UI 的翻译子系统；缓存按实例和语言变化重建，稳定界面不重复翻译查询、对象枚举或文字设置。翻译暂不可用时保留原控件文字并记录原因，不强制写入英文。

十四组纹身离线检查包括完整十项本地化、CELIA 键、中文/日文/英文切换、翻译实例重建、有效 false 返回和稳定界面无重复查询。模拟文本用于验证路由；实际语言名称以游戏翻译表为准，新的界面显示仍需手动重启确认。图案编号、真实亲密度、云端隔离、原生 DLL 和本地外观文件格式保持不变。

## v0.8.13 运行时角色名称转换回退

用户报告新增目录未生效。当前 Playtest 的日志确认 v0.8.12 已加载且外观隔离就绪，但人物设置在读取角色名后提前退出。外部 VM_READ 检查确认当前 UI 的 `CustomData.Name` 和 `FemaleData.Name` 都是有效的 YanShi，实际纹身上限仍为 6，而非完整目录的 9；因此问题发生在 Lua 字符串转换阶段。

本版保留正常 `FString:ToString` 路径；失败或返回空值时，将原 FString 交给原生纯比较函数 `KismetStringLibrary.EqualEqual_StriStri`，仅接受十个既有角色名。当前进程只读反射已确认它的原生入口及 A/B 两个 StrProperty 和 BoolProperty 返回签名，Lua 使用前再次校验。当前角色缓存每次使用仍重新比较原数据，切换角色不沿用旧身份；未知值拒绝操作。父人物设置与纹身模块共享该解析函数。无真实亲密 getter、账户数值、原生拦截或保存格式变更。

后续旧日志显示角色名变为可用后，原模块仍未建立目录。原版枚举仅查询 `/Script/Paralogue` 且未找到时无日志返回。本版补充 `/Script/Angelscript` 和严格的枚举对象名称查找，仍逐项核对十个真实 ID、拒绝结束标记和歧义对象。找不到目录时记录具体原因，成功时记录实际枚举来源。

增加实际 Lua userdata 的 ToString 抛错复现，通过 YanShi/ADA 的父 UI 与纹身完整选择路径，并确认编号 9 可分发、未知角色停止操作、稳定角色避免重复扫描全部名称。补充 AngelScript 包与对象名称查找检查。纯原生比较和 UMG 分发采用模拟；本版实际图案仍需手动重启验证。

## v0.8.12 完整纹身选择器

当前签名缓存的 `GetUnlockTattoo` 按角色亲密功能过滤十个头像对应样式，原左右回调每次重新生成该过滤列表。单独解除按钮锁定不能开放完整目录。本版只接管当前可见人物设置 `WG_Selecter_TattooStyle` 的四个原生按钮；按当前客户端枚举验证十个真实 ID，不包含枚举结束标记。使用真实外观数据将 ID 映射到界面索引及名称，保留其他按钮绑定。显示开关不受本模块接管。

点击前重新确认原生外观隔离就绪、活动角色、管理器与 UI 的世界和拥有关系，并验证原 `OnCustomChange` 的 byte/double 签名；通过原 `OnSliderChange` 广播类型 18 和真实图案 ID。大厅和场内仍由各自原管理器应用外观，既有 `SetRoleAppearance` 隔离记录到 `appearance-local.bin`。不修改真实亲密 getter、成长、账户所有权、游戏 EXE、PAK 或签名缓存，三个原生 DLL 保持原字节。

使用已验证的原生 `ForceLayoutPrepass` 桥和弱引用准备流程，不注册内部 AngelScript 函数 Hook。仅删除选择器自己的原按钮绑定；失败恢复原处理，无法确认解绑的桥对象不复用。枚举、函数签名及桥对象在本 Lua 会话缓存，稳定界面不重复设置文字、按钮或事件绑定。

离线验证覆盖完整编号循环、Desktop/VR 按钮分发、外观文件保存和重载、角色/世界变化、隔离失败及原处理恢复。模拟控件不能证明真实图案渲染；游戏内图案及跨场景恢复仍需手动验证。

## v0.8.11 本地保存成功通知

原 UI 手动保存路径仅在 `storage.put` 成功提交本地文件后调用 `preset_saved`，使用与读取相同的 TopTips Blueprint 显示“服装预设已保存（本地）”，四秒后清理。重复提示按操作、角色、槽位分别去重两秒，保存与读取不会相互抑制。自动保存、写入失败和隔离模块未就绪不显示保存成功提示。

通过 11 组通知和 13 组预设模拟检查，包括实际 Lua 写文件完成后触发提示、磁盘失败无成功提示及自动保存安静。未修改原生 DLL 或本地数据格式；新提示的真实界面效果需手动重启确认。

## v0.8.10 方案按钮文字修正

用户已确认 v0.8.9 三个方案保存、读取正常，但按钮仍显示锁定。当前进程只读检查确认 `HorizonScrolling_MiddleText.UseRichText=false`，实际显示的是 `TextBlock_106`；上一版仅更新隐藏的 `RichTextBlock_Text`。

本版同时更新容器 `Text` FString 和两个原生文字控件，沿用首槽原有的本地化编号格式。文字恢复不再依赖 `IsLocked` 从 true 变 false，原界面刷新文字后也能纠正。缓存标题和子控件地址，相同状态不重复调用文字设置。未改动保存、读取、云端隔离或原生 DLL。

通过 12 组实际 Lua 模拟检查，覆盖普通文字显示、已解锁标志下的文字重置、中文编号以及稳定界面无重复设置。本次新文字效果仍需手动重启游戏验证；上一版保存、读取已由用户验证。

## v0.8.9 本地三个服装方案

保留云端外观写入隔离，三个方案直接保存到每个角色的 `outfits.json` 槽位键 `0`、`1`、`2`，与自动穿搭 `current` 分开。载入有本地数据的槽位时直接应用本地值；原账户方案只作只读回退，未找到方案时不修改穿搭，也不阻断后续保存。

- 当前已签名脚本确认 `SetupSlots` 会锁定未由账户数据提供的方案；仅开放当前衣橱 `Plans` 中 `ClientIndex=0/1/2` 的本地控件，不修改账户方案 DTO、购买状态或角色成长数值。
- 当前游戏进程只读反射显示 `U_UI_CostumeButtonPlan:Setup` 与 `U_UICostume:BanSaveBtn` 不存在可调用 UFunction。本版直接调整反射 UI 字段与原生 UMG 控件，避免依赖这些内部 AngelScript 函数。方案标题使用当前原资源的 `HorizonScrolling_MiddleText.RichTextBlock_Text`。
- 原保存按钮在广播后将保存/读取控件禁用；本版读取实际按钮可用状态并恢复，只在状态不同的时候写入，不等待被隔离的服务器成功回调。
- 空槽没有本地或原方案时，保留当前穿搭与活动控制器；真正应用失败时仍暂停覆盖并保留文件。

三个原生 DLL、四条服装云端写入拦截、外观隔离与成长同步逻辑保持原字节。通过 11 组新槽位回归、24 组衣橱回归、9 组通知检查及后台开销回归；控件分发和反射调用采用模拟，真实保存/读取仍需手动验证。

## v0.8.8 大厅后台开销优化

用户已确认 v0.8.7 的服装、角色、姿势与亲密等级相关人物设置全部本地可用。本次基于该工作版本调整后台重复工作，不重新编译三个原生 DLL，不修改游戏 EXE、PAK、签名缓存，也不改变真实成长同步及本地文件保存格式。

- 500ms 的轻量观察继续运行。服装、外观的无操作后台探测改为每四轮一次（正常调度约两秒）；姿势/角色状态仍每十轮一次。删除主循环中重复的服装探测。手动保存/读取、自动事件保存、实际穿搭恢复、本地数据发布和场景/相关对象生命周期变化继续立即执行全新进程身份与请求校验。
- 缓存仅保存本次 Lua 会话内已经验证的响应；首次启动、探测未就绪或失败时不复用成功状态，继续尝试。服装覆盖数据变化时立即重新探测；并非跳过原生云端拦截。外观探测失效后的控件恢复最多等待四轮，之后失败重试恢复每轮执行。
- 对象查询结果最多复用两秒；空结果最多一秒。每次使用都检查对象有效性，失效即重新查询；查询错误不缓存。场景/相关 BeginPlay 信号以及衣橱操作立即清除衣橱对象缓存。角色字段与当前服装状态继续每轮读取。
- 十个角色的目录关系每五秒核对一次，目录未出现时每轮重试，场景/相关对象变化时立即刷新。服装覆盖数据只在角色映射、本地文件内容或临时覆盖变化时重新编码；相同请求标识的捕获文件只处理一次。
- 人物设置仍每轮检查当前角色和依赖开关，但可见性、透明度与锁定属性仅在实际值不一致时设置。游戏重新锁定/刷新界面时，下一轮仍会纠正；阴毛开关关闭时颜色控件依然隐藏。
- 预览窗口的穿戴/脱下事件仍立即写入独立本地存档，三个预设槽、原始穿搭备份、云端写入阻断规则不变。仅通过房间原生界面捕获的修改在下一次后台探测消费，正常调度最多四轮；原生模块持续阻止上传并保留最新捕获。

同一私有模拟环境运行新旧实际 Lua 脚本，稳定大厅、100 轮（名义 50 秒）的计数对照如下。模拟原生响应与 UI 不代表真实游戏耗时或帧率。

| 操作 | v0.8.7 | v0.8.8 |
|---|---:|---:|
| 服装/外观/角色状态探测合计 | 220 | 60 |
| 角色目录读取 | 100 | 10 |
| 对象查找 | 700 | 210 |
| 服装覆盖文件写入 | 110 | 25 |
| 设置界面可见且未改变时的可见性/透明度设置 | 5300 | 0 |

后台状态探测减少约 73%，对象查询减少 70%，角色读取减少 90%。本次通过 24 项衣橱/存档检查、8 项人物控件/隔离检查、6 项 FString 检查、4 项启动流程检查、6 项角色接口检查、9 项通知检查及 5 组性能/缓存检查。所有检查均未操作游戏；三个 DLL 与 v0.8.7 字节相同。真实大厅帧率及 Desktop/VR 切换表现需手动启动后确认。

更新脚本完整备份现有独立 Mod，保留 outfits.json、appearance-local.bin 及各自备份。已经加载的进程不会自动更新；请手动重新启动游戏。上一版仍保留于 v0.8.7 输出目录，可用其安装脚本回退运行文件，不覆盖本地保存。

## v0.8.7 人物设置角色名识别修正

2026-10-02 的实际 v0.8.6 会话（PID 9748）已确认两个原生解锁模块 ready=true，角色/姿势模块第二次安装成功，人物外观模块首次安装成功；启动通知也实际执行。因此本次人物设置未解锁不再归因于原生安装失败。日志没有出现 LOCAL customization controls enabled，且外观本地写入/读取计数为零。

已检查 UE4SS StrProperty Get 实现：返回 LuaType::FString 对象；安装版本的 Types.lua 明确提供 FString:ToString()，返回 UTF-8 Lua 字符串。旧 customization.lua 直接要求 CustomData.Name 或 FemaleData.Name 的 type 为 string，会在 FString 返回时静默退出。

- 新版使用 FString:ToString() 显式转换角色名，并继续要求其属于十个标准角色；兼容普通 Lua 字符串。
- 名字为空、转换失败、未知角色或隐藏的界面不开放设置。只在人物外观隔离模块 ready=true 时调整当前人物界面的控件。
- 保留阴毛开关与颜色、头发/高光、指甲和既有纹身控件的处理；开关关闭时依赖的颜色控件仍收起。后续原界面刷新会再次应用本地交互状态。
- 缺少人物设置实例或无法识别角色时记录去重的 CUSTOMIZATION waiting 日志，不新增游戏弹窗。
- 三个原生 DLL、挂钩数量、真实亲密度/经验/成长同步、存档隔离、通知策略均保持 v0.8.6 原样。本次只调整角色名识别、诊断和版本标识。

本次通过 6 项真实 Lua userdata 对照检查和 8 项人物控件/隔离接口检查。旧脚本可用同一个 userdata 复现“模块就绪但控件处理被跳过”；新脚本可解析并开放本地控件，同时覆盖房间角色、原界面重新锁定后的应用、开关依赖、隐藏界面、转换失败/未知名字、日志去重与隔离失效恢复。测试中的 UI 仍是模拟对象；本次没有操控游戏，真实人物设置显示及应用仍需手动打开该窗口确认。

## v0.8.6 角色与人物设置启动恢复

2026-10-02 13:29 的实际 v0.8.5 会话（PID 27820）显示服装隔离正常，但角色/姿势模块报 pose_hook_batch_failed_rolled_back，人物外观模块报 appearance_hook_batch_failed_rolled_back；两者 ready=false，后续读取和设置计数为零。这证明两个模块安装失败并回滚；旧版未记录具体失败阶段/状态，无法据此断言是哪一个系统调用失败。

- 新角色/姿势 helper `fd_pose_unlock_v04.dll`（native 0.4.0）和人物外观 helper `fd_appearance_local_v02.dll`（native 0.2.0）保留原有全部数据与请求处理，只改挂钩安装和启动探测。
- 对内存分配或内存保护的临时安装错误，只有撤销、移除全部已创建挂钩并关闭该 helper 的 MinHook，同时验证全部目标/辅助函数原始 32 字节一致后，才能安排重试。等待时间为 1、2、4、8 秒，后续间隔 8 秒；最多八次。实际重试受 Lua 探测间隔影响。
- 角色/姿势十个挂钩、人物外观两个挂钩均作为各自完整批次安装。原始字节不匹配、初始化异常或回滚不完整时不重试；发生部分挂钩残留则保留模块，不尝试卸载。
- Lua 保留有效待重试控制器，继续探测；不再因第一次失败永久返回空控制器。角色本地可用和人物设置只在实际隔离模块 ready=true 后启用；失败不伪造“已解锁”的启动通知。
- 状态文件增加 retryable、install_attempts、install_phase、install_index、install_status、install_win32；原生日志记录状态名和阶段，便于下一次真实启动继续定位。
- 真实亲密度、经验、成长回调和相关原始放行规则不变。没有提高或固定账户亲密等级；只恢复原本的人物设置本地解锁入口。

本次私有测试通过 15 项真实 MinHook 启动回滚/重试检查、27 项原生角色/姿势处理检查、11 项原生外观处理检查、6 项 Lua/角色接口检查和 8 项人物设置/启动探测检查。衣橱恢复、人物控件应用、保存、通知脚本与 v0.8.5 字节相同；12 个姿势/角色/外观原始请求处理函数的源代码也保持原样。本次未操作实际游戏。新 helper 的实际启动恢复和界面效果需下一次手动启动确认。

## v0.8.5 通知调整

- 登录、切换角色、切换场景和迟到的云端读取导致的自动穿搭恢复静默执行，不显示“预设读取成功”。应用和校验原样执行，不因通知去重而跳过恢复。
- 手动读取预设成功并本地保存后，显示一次“服装预设已读取（本地）”。同角色、同预设槽在两秒内的重复回调不重复提示；后续主动读取可再次提示。
- 每次游戏启动，本地隔离、角色/姿势和人物外观模块都验证就绪且可用衣橱/房间界面上下文已出现时，显示一次“本地内容已解锁：服装、角色、姿势与人物设置”，六秒后收起。角色/场景变化不重复提示；模块验证失败时不显示成功通知。
- 使用原始游戏的 TopTips 蓝图和原生 UMG 接口。仅清理 Mod 调用的预设恢复回调在对应管理器上创建的 LoadSuccTip，不处理其他错误、奖励或系统通知。Mod 自建提示自行清理。
- 通知是本地可用状态说明；不新增购买、成长或存档请求。本次三个原生 DLL 与 v0.8.4 字节相同，不改签名缓存。

## 功能与隔离

- 服装部分保留 v0.7.2：未购服装的本地拥有显示、穿搭/染色自动本地保存、原有三个预设槽、角色与场景恢复，以及四条服装云端写入拦截。服装 helper v05 保留 v0.8.2 的启动恢复和安装诊断，本次不重新编译或改动其字节。
- 姿势：读取当前安装包的 HM_TableAnimCard 和 TableHAnim，补全 604 个具有对应非空动画引用的卡牌 ID。617 张卡中的 13 张缺失或空动作记录不新增解锁。保留真实已拥有的其他 ID。
- `GetPlayerOwnedCards` 仅补全调用者返回副本的 AllCards / OwnerCards；原始卡牌映射、LearnCards 和 NoReadCards 保留。登录时原始卡牌目录为空，则暂不补全。
- `GetClientCardList` 的反射 getter 返回独立副本；真实卡牌数据已出现后，允许补全空的本地客户端返回列表。不会调用 SetClientCardList 写入缓存。
- 虚拟卡的 LearnOneCard / ReadOneCard 不执行原始研究扣费或已读请求。真实已拥有/已研究的卡牌保持原调用。
- 角色：`GetAllRoles` 返回引擎目录中的 10 个角色的深复制，FString 使用引擎构造与析构。原始角色 DTO 与目录不变。
- 角色锁定由其通行证的 IsPremium 判断：本地将 11001–11010 对应的角色通行证查询结果视为可用。该共享查询也可能让相应通行证界面显示高级状态；真实购买状态未修改。
- 为隔离上述共享状态，角色通行证真实未购买时，高级/一键领奖请求在原始请求入口被阻止；单独的免费领奖和真实已购通行证领奖保持原调用。
- 操作角色：按角色对应的原始通行证 IsPremium 查询结果判断真实解锁，不再将账户中的角色外观/资料记录当作购买证明。仅同一个客户端实例中、原始查询明确可用的角色保持原有设置流程；未购角色的 `SetCurrentRoleByName` 请求不发送，选择保存在 Mod 内存里。`GetCurrentRole` 返回选中角色的原始目录记录，并通过原有本地 `OnCurrentRoleChanged` 回调刷新操作角色和 UI。迟到的当前角色刷新在该代理上继续使用本地选择，其他代理与事件保持原样。
- 当前操作角色的本地选择仅保留在本次游戏进程内；下一次启动仍先读取原账户角色。服装继续独立本地持久保存。
- 不主动调用购买、研究、授予角色、领取奖励或上传本地存档接口。不改 EXE、PAK、AngelScript 缓存或签名校验。

## 亲密等级限制与人物外观

v0.8.4 已实现：直接调整当前人物设置界面的本地交互状态，不覆盖 GetRoleFavor，不提高真实亲密等级，不新增赠礼、升级或领奖请求。阴毛显示开关和颜色、头发/高光、指甲自定义及相关已有外观控件可在本地操作。阴毛关闭时颜色控件仍收起，开启后可用；角色不支持的滑块仍保持隐藏，纹身列表保持原有内容及数量。

v0.8.4 为隔离外观上传新增的独立 helper（当前启动恢复版本为 `fd_appearance_local_v02.dll`）：拦截 SetRoleAppearance，仅捕获当前角色的四组外观值数组，不执行原始服务器请求；GetRoleAppearance 先走原读取初始化，再将有效本地外观复制到调用者的返回缓冲。账户角色 DTO 和真实亲密数据不修改。登录快照尚未就绪时不套用本地值。

人物界面仅在该 helper 的精确 EXE/入口字节校验、进程身份和请求响应校验均通过后开放。失败时不新增解锁；后续探测失效则恢复已调整的本地控件状态。所有外观保存请求，包括真实已解锁项目，均被本地隔离。画面会通过原有预览和设置流程改变；服务器保存成功通知不会被伪造。

## 正常游玩数值同步

本地隔离范围是服装、染色、服装预设、人物外观和虚拟角色选择。亲密度/经验读取、亲密度变化与升级回调、赠礼、亲密礼盒等成长接口保留原游戏路径；人物设置解锁仅改变控件状态，不抬高或固定真实亲密等级。服务端返回的真实成长数据不被 Mod 本地值覆盖。

真实已拥有/已研究卡牌的研究和已读请求、真实已购角色通行证的领奖请求，以及单独免费领奖均保留原调用。虚拟未购卡牌的研究/已读请求，以及未购角色通行证的高级或一键领奖仍被拦截，以免本地可用标记影响账户请求。未购角色或虚拟卡牌的游玩是否计入成长仍取决于服务器的所有权校验，不能承诺本地解锁使其获得服务端成长权限。

2026-10-02 静态审查确认 19 个挂钩入口不包含 GetRoleFavor、亲密变化/升级回调或 ClaimRoleFavorBox；当时已安装的 17 个载荷与 v0.8.4 清单匹配。v0.8.5 仅增加通知脚本并调整调用与就绪状态读取，不改变该拦截范围。此结论说明 Mod 的拦截范围，实际服务端接受和数值同步仍需要真实游玩日志确认。

## 本地保存

服装仍保存至 `ue4ss/Mods/fd_clothing_guard/outfits.json`（以及恢复用 `.bak`）。安装不覆盖这两个文件。人物外观保存至同一 Mod 目录的 `appearance-local.bin`，备份为 `appearance-local.bin.bak`。文件仅包含按 10 个标准角色索引保存的有界数值/开关/颜色/部件数组，不保存指针或亲密数据；启动时校验大小、版本、EXE 哈希、校验值和数组内容，主文件损坏可尝试备份。安装不覆盖这些本地文件。

姿势和角色从当前目录自动生成本地可用读取结果，不写入购买存档，不增加独立购买记录文件。

## 安装与卸载

运行 `Install-ClothingGuard.ps1`。游戏正在运行时，可用 `-StageForNextLaunch` 暂存下次启动所需文件；不会关闭、启动或操作游戏，也不会在本次会话热加载。

安装时备份到游戏目录的 `FDClothingGuard-backups/install-*`。服装 helper v05 保持原字节；安装新的版本化角色/姿势 helper v04 和外观 helper v02，保留现有旧 DLL，供下次手动启动加载。若已有同名新 DLL 与候选文件不同，需先手动退出游戏。

卸载时先手动退出游戏，再运行 `Uninstall-ClothingGuard.ps1`。它备份并移除整个独立 Mod；下次手动启动后读取原始账户状态。备份中的 outfits.json 和 appearance-local.bin 不上传云端。也可在退出游戏后用安装备份回退整个 Mod 文件夹。

## 既有角色修正与本次验证范围

2026-10-02 的 v0.8.2 会话已确认服装和姿势/角色 helper 均 ready=true，角色列表和解锁查询有实际调用；但服务器错误仍出现，未购角色设置拦截计数为零。这次已不是此前的启动挂钩失败。

查阅原始签名脚本后，确认 RoleIsUnlocked / IsRoleKnownLocked 使用角色对应的通行证 IsPremium，而非 GetAllRoles 中是否存在角色记录。原始 DTO 可以包含尚未解锁角色的外观/资料；v0.8.1/v0.8.2 的旧判断可能因此把未购角色设置请求误送服务器。

v0.8.3 在本地可用状态覆盖之前记录原始 IsPremium 结果。设置角色时，仅相同客户端实例中已观察到的原始肯定结果允许走原设置流程；未购或尚未查询的标准角色仅在本地选择，不发送该请求。角色资料副本只用于确认登录数据已加载，不再证明购买状态。另新增设置入口、真实放行和未解析入口的独立计数及日志，便于确认是否存在遗漏路径。

v0.8.3 的角色/姿势和 v0.8.2 的服装 helper 生产 DLL 本次均保持字节相同。2026-10-02 读取到的 v0.8.3 会话记录（PID 36380）已经显示 1 次未购角色设置拦截、17 次本地角色读取，且 forwarded=0；这仅证明该会话角色入口拦截已执行，不能证明实际模型或实验播放正常。

v0.8.4 已执行 11 项原生外观检查、7 项真实 Lua 人物控件/接口检查和 2 项真实 Lua 启动流程检查。包括两个精确入口的安装回滚、源数据保持不变、独立返回副本、不同角色隔离、本地文件重载、冷登录不套用、损坏文件恢复、非有限值/超长数组拒绝，以及失效响应恢复控件状态。全部在私有测试进程执行，没有启动、重启或操作游戏。

v0.8.5 本次执行了 9 项通知检查、24 项服装恢复/保存回归、4 项启动门控检查、7 项人物设置/就绪状态检查和 4 项角色/姿势接口检查。均使用实际 Lua 模块与私有模拟界面/响应；通知蓝图显示、动画及实际游戏回调未经过真实游戏操作确认。更新后的服装测试模拟了原回调创建的提示，并确认自动/手动预览和房间恢复后清理对应提示；测试夹具已对齐 helper v05 的响应版本与启动等待时序。

**真实游戏中的新提示、外观界面、模型、跨场景/重启恢复仍需手动测试。** 下次手动启动确认 v0.8.8 loaded 及 APPEARANCE local isolation active；阴毛开关或颜色更改后，appearance-response.json 的 blocked_writes、local_saves 应增长，角色或场景读取后 local_reads 应增长。错误计数 capture_errors 和 appearance-native.log 可区分捕获或文件写入失败。

## 维护

### v0.8.63 外观及实验模块启动分配

2026-10-20 最近一次游戏会话中，外观模块在第一个 `SetRoleAppearance` 入口创建 Hook 时连续八次返回 `MH_ERROR_MEMORY_ALLOC`，完整回滚后停用；Lua 因隔离未就绪而不开放人物设置。实验／角色模块第六次尝试才就绪，不能据此推定提前构建的卡片面板已经重新读取解锁状态。

两项构建现在链接 `native/minhook_buffer.c`，与服装模块一致：使用完整可达 rel32 范围，优先 VirtualAlloc2，由系统在范围内选择空闲地址；旧系统保留原扫描回退。没有增加游戏 Hook 目标、扫描、定时器或重试次数。启动日志记录分配器模式及错误，原生 ABI 和 Lua 状态版本保持兼容。服装模块、本地存档和签名游戏资源未更换。

实验目录仍为 604 项，另外 13 张卡缺少匹配的有效女性动作引用，保持排除。此次修正启动可靠性，不宣称已经找到用户遇到的具体锁定卡片；还需要卡片编号／名称以及未拥有或场景限制类型。原生启动、隔离和 Lua 接口针对性检查通过，实际游戏面板与播放效果待验证。

`verify_customization_names.py` 以 `regression/customization-v086.lua` 为旧脚本对照，检查真实 userdata 的角色名读取；对照脚本不属于安装载荷。`verify_unlock_startup.py` 检查两个解锁 helper 的完整回滚、限次重试和入口字节拒绝。`verify_notifications.py` 检查通知去重、原预设提示清理和提示生命周期。`build_appearance.py` 构建外观 helper；`verify_appearance.py`、`verify_customization.py` 检查本次新增逻辑。`build.py` 构建服装启动恢复 helper；`build_pose.py` 构建角色/姿势 helper。`verify_pose.py`、`verify_pose_interface.py`、`verify_local.py` 分别检查新原生逻辑、Lua/native 接口和服装回归。生成目录与私有测试文件不进入分发包。编译好的生产 DLL 只导出两个 Lua 入口，没有测试导出。
## v0.8.54 人物设置角色名缺失时的本地解锁

2026-10-08 桌面版日志确认外观隔离已启用，但人物设置的 `CustomData.Name` 无法转换或匹配，通用外观解锁因此提前返回。签名缓存的 `BndEvt_Button_PubicHairVisible_OnButtonClicked` 直接切换开关并广播 `OnSliderChange`；按钮操作不读取亲密度，实际角色由原管理器确定。

角色名不可读时，通用控件改为验证 `OnSliderChange` 的全部订阅者、原管理器类型、同世界和精确的面板拥有关系。通过后解除阴毛、发色等已有通用控件限制；不能确认拥有关系则等待。纹身目录仍要求明确的角色身份。人物设置创建后增加两个一次性初始化回调，没有新增常驻扫描或定时循环。真实亲密度及云端隔离沿用既有路径。

验证只覆盖实际 Lua 与模拟控件的缺失角色名、两种管理器、错误拥有者/世界/订阅者、隔离失效恢复。实际游戏面板效果待手动启动确认。

## v0.8.68 新版服装组件的本地预设

2026-11-12 的只读现场确认，预览管理器仍存在，但 UICostume 和 CheckedSlotIndex 已移至 U_PreviewCharacterCostumeCom。旧的 ClothingList/染色数组不再是公开反射字段；原逻辑要求旧管理器目录可读后才绑定按钮，因此云端守护记录到保存、载入请求，本地按钮流程却没有执行。

新增 component_presets.lua，按实际 CostumeCom 的面板关系接入原按钮 OnClicked，并确认原按钮处理器先运行。保存从被阻断的 ClothesSavePreset 实际参数捕获完整 WornClothes 与 ClothesColors，在同进程、同 nonce、角色、档位及新序列校验后写共享 outfits.json。包括未穿、半穿等 Stat，空穿搭也可保存。三个槽位沿用原数据格式，不上传账户预设。载入发布本地档位，经仍存在的 OnRolePresetEquipped 转发到原服装组件，并保持其异步资源加载所需的本地数据。仅提交成功才通知保存成功。原云端回包无法抵达时，释放本地按钮等待状态。

预览管理器、服装组件和服装面板的构造信号只安排三次初始化检查，失效对象发现缓存，不标记新的角色恢复周期；没有新增常驻扫描。原生四项服装云端阻断、外观隔离、TCode 均保留。

针对性验证：真实原生捕获与实际 Lua/JSON 文件存储覆盖三个槽位、空穿搭、穿着状态、过期/错误角色/错误槽位拒绝、成功通知和待机不重复应用。桌面实机保存/载入以及 VR 真实应用仍待重启后确认。

## v0.8.69 当前按钮类型、通知和新增服装部件

v0.8.68 的真实日志定位到两处入口失败：新 Btn_Save/Btn_Reset 是 WBP_Common_Button_C（U_UI_Button / CommonButtonBase），并无旧 UButton.OnClicked 委托，实际 EventClicked 的原订阅者是 UICostume.EventBind_Btn_Save_OnClicked / EventBind_Btn_Reset_OnClicked。改为按已有真实订阅关系选择 EventClicked，并保留旧 OnClicked 兼容；接在原处理器后，不扫描点击状态。

旧 TopTips Blueprint 资源无法加载。当前服装管理器 WidgetCharacter 的原根控件只读确认为 CanvasPanel，新增原生 Border/TextBlock 提示后备，使用现有面板根画布，避免猜测资源路径。提示不拦截输入；到期通过一次性回调清理，不新增周期任务。

同时确认 EClothesType 新增 Misc7=17、Misc8=18（MAX=19），原始部分角色穿着数组已有 18 项。旧 parts_json 的 17 项上限及 type<=16 会拒绝整套穿搭，甚至影响未使用新配件时的默认空部件。原生捕获、原生读取覆盖、Lua 存储编码和角色穿着状态捕获同步支持 0..18 / 19 项，新增两部件染色映射为界面部件 14、15。服装云端阻断保留，未更改任何账户进度同步。

针对性检查覆盖真实 DLL 捕获 18 行输入、新部件保存载入及旧存档兼容，实际 events.lua 以现场按钮结构验证原事件先于本地事件、重复绑定去重，实际 notifications.lua 验证无需旧资源的提示与单次移除。新版本真实游戏点击和可见提示仍需重启后确认。

## v0.8.70 预览发现及委托可调用对象兼容

v0.8.69 日志确认新原生捕获已成功写出当前进程穿搭，未再出现格式拒绝，但没有本地按钮绑定成功记录。移除对 GetBindings 必须为 Lua function 的假设，使用受保护调用兼容引擎的可调用对象，并在无法识别原按钮订阅者时输出实际原因。

预览管理器除构造事件缓存外，还从已经观察到的 A_ChangeRoomManager.previewCharacterManager 直接获取；该原生反射关系在当前现场存在，避免初次查询为空后持续遗漏后创建的管理器。面板归属以管理器 CostumeCom.UICostume 及组件 Owner 的直接关系确定，不再要求 GameInstance 长期持有的 UserWidget 缓存世界与管理器世界相同。未增加全局查询频率、定时任务或重复穿搭应用。新增状态变化日志标明发现数量、具体上下文等待原因和按钮委托失败原因。

针对性检查额外覆盖 GetBindings 以可调用对象提供、预览类查询持有空缓存但大厅引用有效，以及 UI 自身缓存世界不同；三个档位的本地文件与新增部件检查沿用上一版。真实游戏的事件触发、通知和穿搭显示仍需重启后确认。

本次同时核对了实际 outfits.json：当前角色的新穿搭确已于本次进程写入，预设槽仍停留在旧数据。新增 EventChangeCharacterApplied 完成事件的零参数观察器，将当前本地穿搭应用到已完成加载的角色。登录期间 UI 的 CurrRole 可能尚未更新，因此关闭面板的恢复以同世界大厅 previewCharacterManager 的 DisplayedRole 为准；要求角色服装组件 InitSuitCompleted。每个管理器、角色和实际 Character 身份只应用一次，普通换装与已载入预设标记为当前状态，维护检查不重放；旧 StartChangeCharacter_Delayed 对新组件布局停止执行。未初始化完成时不应用，也不覆盖文件。补充针对性检查覆盖关闭面板登录、UI 角色仍旧、加载完成事件去重，以及更换 Character 后仅恢复一次。
