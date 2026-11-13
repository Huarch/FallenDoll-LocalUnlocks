
    logs,keys,calls={}, {}, {}
    print=function(s) logs[#logs+1]=s end
    Key={F7=7,F8=8,F9=9,F11=11}
    RegisterKeyBind=function() error('Mod shortcuts are forbidden') end
    ExecuteInGameThread=function(f) if defer then queued=f else f() end end
    mock_time=1790920800
    os.time=function() return math.floor(mock_time) end
    LoopAsync=function(milliseconds,f) poll=function() mock_time=mock_time+milliseconds/1000;return f() end end
    native_ready=true
    native_blocked={equip=0,color=0,save=0,load=0}
    local json=dofile(directory..'json.lua')
    package.loadlib=function(_,symbol)
        return function()
            local h=assert(io.open(directory..'guard-request.txt','rb'));local nonce=h:read('*a');h:close()
            local out=assert(io.open(directory..'guard-response.json','wb'))
            out:write(json.encode({schema=1,version='0.5.2-wide-near-memory-candidate',nonce=nonce,
                overlay_nonce=nonce,pid=777,process_created='123456',ready=native_ready,mode='block_all_clothing_calls',
                exe_sha256='290760a7b8c57d4a841fb3484f3159aec8f3164cb9a797e185c60f851b51f57d',
                error='fixture guard not ready',blocked={ClothesEquip=native_blocked.equip,
                    ClothesModifyColor=native_blocked.color,ClothesSavePreset=native_blocked.save,
                    ClothesEquipPreset=native_blocked.load}}));out:close()
            if pending_capture then
                local f=assert(io.open(directory..'wardrobe-capture.json','wb'))
                f:write(json.encode({schema=1,pid=pending_capture.pid or 777,process_created='123456',nonce=nonce,roles=pending_capture.roles}));f:close()
            end
        end
    end
    function obj(class,name,addr)
        return {GetFullName=function() return class..' '..name end,
            GetAddress=function() return addr end,IsValid=function() return true end,
            GetWorld=function() return world end,
            GetClass=function() return obj('Class','/Script/Angelscript.'..class,addr+10000) end}
    end
    world=obj('World','/Game/Title.Title',900)
    function array(rows)
        return {ForEach=function(_,f) for i,row in ipairs(rows) do f(i,{get=function() return row end}) end end}
    end
    function returned_array(rows)
        local result={}
        for i,row in ipairs(rows) do result[i]={get=function() return row end} end
        return result
    end
    ui=obj('U_UICostume','/Engine/Transient.Widget',1)
    ui.CurrRole=1; ui.IsShowUnownedCloth=false;ui.bCannotSave=true
    ui.IsVisible=function() if ui.visible~=nil then return ui.visible end return manager and manager.CharacterUIIsOpened==true end
    ui.Btn_Save=obj('U_Button','/Engine/Transient.SaveButton',76)
    ui.Btn_Reset=obj('U_Button','/Engine/Transient.LoadButton',77)
    ui.Btn_Reset.enabled=false
    ui.Btn_Reset.SetIsEnabled=function(self,enabled) self.enabled=enabled end
    ui.Btn_Reset.GetIsEnabled=function(self) return self.enabled==true end
    ui.Btn_Save.enabled=false
    ui.Btn_Save.SetIsEnabled=function(self,enabled) self.enabled=enabled end
    ui.Btn_Save.GetIsEnabled=function(self) return self.enabled==true end
    hooks={};hook_id=0
    RegisterHook=function(path,pre,post)
        assert(not path:find('/Script/Angelscript.',1,true),'AS Func=0 hook rejected as in actual game')
        hooks[path]={pre=pre,post=post};hook_id=hook_id+2;return hook_id-1,hook_id
    end
    function local_action_changed(action)
        local hook=assert(hooks['/Script/Paralogue.RoomManagerBase:OnLocalPlayerActionChanged'])
        local value={get=function() return action end}
        hook.pre(nil,nil,nil,value)
    end
    function h_performer_playing(performer)
        for _,binding in ipairs(performer.EventOnPlaying:GetBindings() or {}) do
            local hook=assert(hooks['/Script/UMG.Widget:ForceLayoutPrepass'])
            local context={get=function() return binding.Object end}
            hook.pre(context);hook.post(context)
        end
    end
    RegisterLoadMapPostHook=function(callback) map_post=callback end
    RegisterBeginPlayPostHook=function(callback) begin_post=callback end
    EInternalObjectFlags={RootSet=0x40000000}
    bridge_serial=200
    StaticConstructObject=function(class,outer,name,flags,internal)
        assert(class:GetFullName()=='Class /Script/UMG.Button' and name==0 and flags==0)
        assert(outer:GetFullName()=='Package /Script/UMG' and internal==EInternalObjectFlags.RootSet)
        bridge_serial=bridge_serial+1
        local result=obj('Button','/Engine/Transient.NativeBridge',bridge_serial)
        result.HasAnyInternalFlags=function(_,flag) return flag==internal end
        return result
    end
    function delegate()
        local values={}
        return {Add=function(_,o,name)
            assert(o.engine_weak_serial,'v0.6 native crash: weak serial allocation via soft path is forbidden')
            values[#values+1]={Object=o,FunctionName={ToString=function() return name end}}
        end,GetBindings=function() return values end,
            Clear=function() error('original button delegate must never be cleared') end,
            Remove=function() error('original button delegate must never be removed') end}
    end
    ui.SavePreset=delegate();ui.LoadPreset=delegate();ui.Equip=delegate();ui.Unequip=delegate();ui.preview=delegate()
    ui.EventFullDressSelecterChange=delegate();ui.EventResetAllClothState=delegate()
    ui.Btn_Save.OnClicked=delegate();ui.Btn_Reset.OnClicked=delegate()
    function click(kind)
        -- The original game UI event still executes; its native cloud write
        -- is independently blocked by the production guard.
        original_ui_calls=(original_ui_calls or 0)+1
        local source=kind=='save' and ui.SavePreset or ui.LoadPreset
        for _,binding in ipairs(source:GetBindings() or {}) do
            local hook=assert(hooks['/Script/UMG.Widget:ForceLayoutPrepass'])
            local context={get=function() return binding.Object end}
            hook.pre(context);hook.post(context)
        end
    end
    owned={GoodID=111,Type=2,Stat=0,IsEquipped=true,IsPreviewing=false}
    unowned={GoodID=222,Type=3,Stat=0,IsEquipped=false,IsPreviewing=false}
    source_owned={IsOwned=true,Inclusion=array({owned})}
    source_unowned={IsOwned=false,Inclusion=array({unowned})}
    ui_unowned={IsOwned=false,Inclusion=array({{GoodID=222,Type=3}})}
    ui.CurrentItemDatas=array({ui_unowned})
    com=obj('U_AC_Suit','/Game/Title.Title:PersistentLevel.Suit',2)
    com.ApplyColorToAll=false;com.ApplyGlossinessToAll=false;com.CustomClothColor=true
    character=obj('A_BaseAnimCharacter','/Game/Title.Title:PersistentLevel.Character',3)
    character.Character=0;character.GetSuitCom=function() return com end;ui.Character=character
    manager=obj('A_PreviewCharacterManager','/Game/Title.Title:PersistentLevel.Manager',4)
    manager.Character=character;manager.UICostume=ui;manager.CharacterUIIsOpened=true;manager.IsActived=true
    manager.ClothingList=array({{Clothing=array({source_owned,source_unowned})}});manager.CheckedSlotIndex=1
    color={R=.1,G=.2,B=.3,A=1};roughness=.7
    function color_rows()
        manager.EquippedClothesColors=array({})
        manager.PreviewClothesColors=array({{ApparelPart=3,CustomColorIndex=array({0}),
            CustomColor=array({color}),CustomColorRoughness=array({roughness})}})
    end
    color_rows()
    character.CachedSuitCom=com
    character.GetComponentByClass=function() return com end
    authoritative_inventory={owned_goods={111}}
    room=obj('ChangeRoomManagerBase','/Game/Core/Map/Title.Title:PersistentLevel.Room',5)
    room.previewCharacterManager=manager
    room.EventChangeCharacter=delegate()
    hall_active=false
    displayed_role=1;room.GetDisplayedRole=function() error('not reflected in this game') end
    setmetatable(room,{__index=function(_,k) if k=='DisplayedRole' then return {ID=displayed_role,Index=0,Name='role-'..displayed_role} end end})
    account_preset={Index=4,WornClothes=array({{ID=111}}),ClothesColors={
        Colors=array({{Type=6,IndexArray=array({0}),ColorArray=array({{R=.8,G=.2,B=.3,A=1}}),RoughnessArray=array({.7})}}),
        bApplyToAll=false,bApplyGlossinessToAll=false,bCustomClothColor=true}}
    proxy=obj('RolesSystemProxy','/Engine/Transient.AccountProxy',88)
    proxy.GetAllRoles=function() return returned_array({{ID=1,Name='role-1'},{ID=2,Name='role-2'}}) end
    proxy.GetClothesPresetPlans=function(_,role_name)
        assert(role_name=='role-'..displayed_role);return returned_array({account_preset})
    end
    FindAllOf=function(c)
        if c=='U_UICostume' or c=='UICostume_C' then return {ui} end
        if c=='A_PreviewCharacterManager' or c=='A_PreviewCharacterManager_C' then return {manager} end
        if c=='RolesSystemProxy' then return {proxy} end
        if c=='A_ChangeRoomManager' then return hall_active and {room} or {} end
        if c=='ChangeRoomManagerBase' then return rooms_absent and {} or {room} end
        return {}
    end
    function allparts(f) f(owned);f(unowned) end
    StaticFindObject=function(path)
        if path=='/Script/Engine.Default__GameplayStatics' then return obj('GameplayStatics',path,997) end
        if path=='/Script/Engine.GameplayStatics:GetPlayerPawn' then
            return setmetatable({IsValid=function() return true end},{__call=function(_,library,context,index)
                assert(library:GetAddress()==997 and index==0)
                return avatar
            end})
        end
        if path=='/Script/Angelscript.U_AC_Suit:GetWornClothes' then
            return setmetatable({IsValid=function() return true end,GetAddress=function() return 999 end,
                ForEachProperty=function(_,visit)
                    visit({GetFName=function() return {ToString=function() return 'Out_WornClothes' end} end,
                        GetClass=function() return {GetFName=function() return {ToString=function() return 'ArrayProperty' end} end} end})
                end},{__call=function(_,component,out)
                    assert(type(out)=='table','OUT array needs a table')
                    for i,row in ipairs(experiment_state_rows or {}) do out[i]={get=function() return row end} end
                end})
        end
        if path=='/Script/Paralogue.E_EnumAvatarCharacter' then
            local enum=obj('Enum',path,998)
            enum.GetNameByValue=function(_,value)
                -- Fixture enum 0 resolves account ID 1, not account ID 0.
                return 'E_EnumAvatarCharacter::'..(avatar_enum_names or {[0]='role-1',[7]='role-2'})[value]
            end
            return enum
        end
        if path=='/Script/UMG.Button' then local class=obj('Class',path,991);class.GetOuter=function() return obj('Package','/Script/UMG',992) end;return class end
        if path=='/Script/UMG.Default__WidgetBlueprintLibrary' then return obj('WidgetBlueprintLibrary',path,995) end
        if path=='/Engine/Transient' then error("GetPackageNameFromLongName: Name wasn't long.") end
        if path=='/Script/Engine.Default__KismetSystemLibrary' then return obj('KismetSystemLibrary',path,994) end
        if path=='/Script/Angelscript.U_AC_Suit' then return obj('Class',path,993) end
        local name=path:match(':([^:]+)$')
        if name=='UnequipClothingInternal' or name=='EquipClothing_Internal' or name=='RefreshEquipped' or name=='GetDisplayedRole' then return nil end
        if missing_function==name then return nil end
        return setmetatable({IsValid=function() return true end},{__call=function(_,o,...)
            calls[#calls+1]=name;local args={...}
            if name=='K2_TimerExists' then
                assert(o:GetAddress()==994 and args[2]=='ForceLayoutPrepass' and #args==2)
                args[1].engine_weak_serial=true;primed=(primed or 0)+1;return false
            elseif name=='BanSaveBtn' then ui.bCannotSave=args[1];ui.Btn_Save.enabled=not args[1]
            elseif name=='Setup' and path:find('U_UI_CostumeButtonPlan',1,true) then
                assert(args[2]==o.Data,'slot must retain its existing UI data')
                o.IsLocked=args[1];o.title=args[1] and 'LOCKED' or ('PRESET'..(o.ClientIndex+1))
            elseif name=='EventBind_Button_ShowCloth_OnClicked' then ui.IsShowUnownedCloth=not ui.IsShowUnownedCloth
            elseif name=='StartChangeCharacter_Delayed' then
                assert(o==room and #args==0)
                lobby_restore_calls=(lobby_restore_calls or 0)+1
            elseif name=='OnRolePresetEquipped' then
                preset_tips=preset_tips or {}
                local tip=obj('U_UI_TopTips','/Engine/Transient.PresetTip',800+#preset_tips)
                tip.StopAllAnimations=function() end
                tip.SetVisibility=function(self,value) self.visibility=value end
                tip.RemoveFromParent=function(self) self.removed=true end
                preset_tips[#preset_tips+1]=tip;o.LoadSuccTip=tip
                local profile=assert(mock_overlay(args[1]),'missing native profile')
                if o==custom then
                    if expect_forced_h then
                        assert(o.InHMode==true,'experiment restore did not select H branch')
                        assert(o.HPerformer and o.HPerformer:IsValid(),'experiment restore did not supply HPerformer')
                    end
                    room_restore_calls=(room_restore_calls or 0)+1;room_com.CurrentSuitID=222
                    allparts(function(p) p.IsEquipped=false;p.IsPreviewing=false end)
                    for _,part in ipairs(profile.parts) do
                        allparts(function(p) if p.GoodID==part.good then p.IsEquipped=true;p.Stat=part.stat or 0 end end)
                    end
                    return
                end
                allparts(function(p) p.IsEquipped=false;p.IsPreviewing=false end)
                for _,part in ipairs(profile.parts) do allparts(function(p) if p.GoodID==part.good then p.IsEquipped=true;p.Stat=part.stat or 0 end end) end
                for k,v in pairs(profile.flags) do com[k]=v end
                for _,group in ipairs(profile.colors) do for _,v in ipairs(group.values) do color=v.color;roughness=v.roughness;color_rows() end end
            elseif name=='Create' and path=='/Script/UMG.WidgetBlueprintLibrary:Create' then
                local_tips=local_tips or {}
                local tip=obj('U_UI_TopTips','/Engine/Transient.LocalTip',900+#local_tips)
                local text={SetText=function(_,value) tip.message=value end,IsValid=function() return true end}
                tip.CommonRichTextBlock_Text=text;tip.Intro=obj('Animation','/Engine/Transient.Intro',950+#local_tips)
                tip.StopAllAnimations=function() end;tip.SetRenderOpacity=function(self,value) self.opacity=value end
                tip.SetVisibility=function(self,value) self.visibility=value end
                tip.AddToViewport=function(self) self.added=true end;tip.PlayAnimation=function() end
                tip.RemoveFromParent=function(self) self.removed=true end
                local_tips[#local_tips+1]=tip;return tip
            elseif name=='OnChangeApplyColorToAll' then com.ApplyColorToAll=args[1]
            elseif name=='OnChangeApplyGlossinessToAll' then com.ApplyGlossinessToAll=args[1]
            elseif name=='OnChangeCustomClothColor' then com.CustomClothColor=args[1]
            elseif name=='OnChangeClothColor' then
                assert(args[1]==3 and args[2]==0);color={R=args[3].R,G=args[3].G,B=args[3].B,A=args[3].A};color_rows()
            elseif name=='OnChangeClothRoughness' then roughness=args[3];color_rows()
            elseif name=='OnShopRefresh' then
                ui_refreshes=(ui_refreshes or 0)+1
            elseif name=='ClearPreview' then allparts(function(p) p.IsPreviewing=false end)
            elseif name=='RefreshRole' then owned.IsEquipped=true;unowned.IsEquipped=false
            elseif name=='RefreshEquipped' then assert(args[3]==0 and args[4]==0)
            elseif name=='ForceLayoutPrepass' then
                local hook=hooks[path]
                if hook then local remote={get=function() return o end};hook.pre(remote);hook.post(remote) end
            else error('Unexpected game operation '..name) end
        end})
    end
    function click_vr(kind)
        -- UButton multicast bindings run in insertion order. The game's own
        -- handler reaches the blocked native writer before our added observer.
        original_ui_calls=(original_ui_calls or 0)+1
        if kind=='save' then native_blocked.save=native_blocked.save+1
        else native_blocked.load=native_blocked.load+1 end
        local source=kind=='save' and ui.Btn_Save.OnClicked or ui.Btn_Reset.OnClicked
        for _,binding in ipairs(source:GetBindings() or {}) do
            local hook=assert(hooks['/Script/UMG.Widget:ForceLayoutPrepass'])
            local context={get=function() return binding.Object end}
            hook.pre(context);hook.post(context)
        end
    end
    LoadAsset=function() return obj('Class','/Game/UI_TopTips_C',996) end
    FText=function(value) return value end
    function auto_event(source)
        for _,binding in ipairs((source or ui.Equip):GetBindings() or {}) do
            local hook=assert(hooks['/Script/UMG.Widget:ForceLayoutPrepass'])
            local context={get=function() return binding.Object end}
            hook.pre(context);hook.post(context)
        end
    end
    function normal_equip_unowned()
        assert(ui_unowned.IsOwned,'UI would show purchase instead of equip')
        assert(source_unowned.IsOwned,'normal game manager ownership check rejected')
        unowned.IsEquipped=true;unowned.IsPreviewing=false
        assert(unowned.IsEquipped and not unowned.IsPreviewing)
        auto_event()
    end
    function baseline()
        owned.IsEquipped=true;owned.IsPreviewing=false;owned.Stat=0;unowned.IsEquipped=false;unowned.IsPreviewing=false;unowned.Stat=0
        color={R=.9,G=.2,B=.3,A=1};color_rows()
    end
    function ticks(n) for _=1,n do poll() end end

-- Actual binary file crossing the Lua/native boundary; UE visuals remain simulated.
function mock_overlay(role_name)
    local f=assert(io.open(directory..'wardrobe-overlay.bin','rb'));local data=f:read('*a');f:close()
    assert(data:sub(1,8)=='FDOVL007');local at=9;local n;n,at=string.unpack('<I4',data,at);at=at+n
    local ready,count;ready,count,at=string.unpack('<I4I4',data,at)
    for i=1,count do
        n,at=string.unpack('<I4',data,at);local name=data:sub(at,at+n-1);at=at+n
        local mask,bits,parts;mask,bits,parts,at=string.unpack('<I4I4I4',data,at)
        local p={parts={},colors={},flags={}}
        for j=1,parts do
            local id,kind,stat;id,kind,stat,at=string.unpack('<i4I4i4',data,at)
            p.parts[j]={good=id,type=kind};if stat~=0 then p.parts[j].stat=stat end
        end
        for j,k in ipairs({'ApplyColorToAll','ApplyGlossinessToAll','CustomClothColor'}) do if (mask & (1 << (j-1)))~=0 then p.flags[k]=(bits & (1 << (j-1)))~=0 end end
        local groups;groups,at=string.unpack('<I4',data,at)
        for j=1,groups do
            local kind,values;kind,values,at=string.unpack('<I4I4',data,at);local g={part=3,values={}}
            for k=1,values do
                local index,r,green,b,a,rough;index,r,green,b,a,rough,at=string.unpack('<I4fffff',data,at)
                local round=function(x) return math.floor(x*1000000+.5)/1000000 end
                g.values[k]={index=index,color={R=round(r),G=round(green),B=round(b),A=round(a)},roughness=round(rough)}
            end
            p.colors[j]=g
        end
        if name==role_name then return p end
    end
end
room_com=obj('U_AC_Suit','/Game/Room.Room:PersistentLevel.Suit',304)
room_com.InitSuitCompleted=true;room_com.CurrentSuitID=111
    avatar=obj('AvatarPawn_Single_C','/Game/Room.Room:PersistentLevel.Avatar',303)
    avatar.bAvatarHasInitialized=true;avatar.AvatarData={RoleId=1};avatar.AC_Suit=room_com
    avatar.OnSetAvatarDataFinished=delegate()
    avatar.OnAvatarInitialized=delegate()
    avatar.EventOnFemaleChanged=delegate()
custom=obj('A_CustomManager','/Game/Room.Room:PersistentLevel.Custom',302)
custom.PlayerAvatar=avatar;custom.InHMode=false;custom.FemaleSelectIndex=0
custom.EventChangeRoomPresetSlot=delegate()
vr_room=obj('A_VR_RoomManager','/Game/Room.Room:PersistentLevel.VRRoom',305)
vr_room.PlayerAvatar=avatar
vr_mode=false
local find=FindAllOf
    FindAllOf=function(c)
    if c=='A_CustomManager' or c=='A_CustomManager_C' then return room_active and {custom} or {} end
    if c=='A_VR_RoomManager' or c=='A_VR_RoomManager_C' then return vr_mode and {vr_room} or {} end
        return find(c)
    end
    function avatar_ready(target)
        target=target or avatar
        for _,binding in ipairs(target.OnSetAvatarDataFinished:GetBindings() or {}) do
            local hook=assert(hooks['/Script/UMG.Widget:ForceLayoutPrepass'])
            local context={get=function() return binding.Object end}
            hook.pre(context);hook.post(context)
        end
    end
    function avatar_initialized(target)
        target=target or avatar
        for _,binding in ipairs(target.OnAvatarInitialized:GetBindings() or {}) do
            local hook=assert(hooks['/Script/UMG.Widget:ForceLayoutPrepass'])
            local context={get=function() return binding.Object end}
            hook.pre(context);hook.post(context)
        end
    end
    function avatar_female_changed(target)
        target=target or avatar
        for _,binding in ipairs(target.EventOnFemaleChanged:GetBindings() or {}) do
            local hook=assert(hooks['/Script/UMG.Widget:ForceLayoutPrepass'])
            local context={get=function() return binding.Object end}
            hook.pre(context);hook.post(context)
        end
    end
    function room_role_changed()
        for _,binding in ipairs(custom.EventChangeRoomPresetSlot:GetBindings() or {}) do
            local hook=assert(hooks['/Script/UMG.Widget:ForceLayoutPrepass'])
            local context={get=function() return binding.Object end}
            hook.pre(context);hook.post(context)
        end
    end
