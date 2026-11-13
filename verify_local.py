"""Exercise real Lua/JSON/files with a simulated UE UI and native probe.

The native DLL is unchanged. No game process or UI is controlled by this test.
Actual native delegate dispatch and original preset reflection remain
separate runtime checks; the fixture is not evidence they work in the game.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import json,shutil
from lupa import LuaRuntime

ROOT=Path(__file__).resolve().parent
checks=[]
with TemporaryDirectory(prefix='fd-auto-wardrobe-') as folder:
    scripts=Path(folder)/'Scripts'
    shutil.copytree(ROOT/'fd_clothing_guard/Scripts',scripts,ignore=shutil.ignore_patterns('*.dll'))
    save=Path(folder)/'outfits.json'
    lua=LuaRuntime(unpack_returned_tuples=True)
    lua.globals().directory=str(scripts)+'/'
    lua.execute((ROOT/'lua-interface-fixture.lua').read_text(encoding='utf-8'))
    lua.execute('''
        local a=dofile(directory..'arrays.lua')
        local count,total=0,0
        for _,rows in ipairs({array({2,3}),returned_array({2,3}),{2,3}}) do
            a.each(rows,function(row,index) count=count+1;total=total+row;assert(index==1 or index==2) end)
        end
        assert(count==6 and total==15)
        a.each({},function() error('empty result visited') end)
        assert(not pcall(a.each,17,function() end))
        assert(proxy:GetAllRoles().ForEach==nil and proxy:GetAllRoles()[1]:get().ID==1)
    ''')
    checks.append('actual UFunction return shape: Lua sequence of parameter wrappers, unlike remote property TArray; role catalogue and presets use this shape')
    lua.execute((scripts/'main.lua').read_text(encoding='utf-8'),name='@'+str(scripts/'main.lua'))
    lua.execute('manager.IsActived=false;manager.CharacterUIIsOpened=false;ticks(4);assert(bridge_serial==200 and hook_id==4 and #ui.SavePreset:GetBindings()==0)')
    assert not save.exists()
    lua.execute('manager.IsActived=true;manager.CharacterUIIsOpened=true;ticks(2);assert(bridge_serial==205 and hook_id==4)')
    lua.execute('ticks(3);assert(next(keys)==nil and ui.IsShowUnownedCloth)')
    lua.execute('assert(primed==5 and bridge_serial==205)')
    checks.append('inactive player-data loading creates no delegate receivers; persistent hooks are prepared at startup; open Desktop wardrobe binds five events immediately')
    data=json.loads(save.read_text(encoding='utf-8'))
    original=data['roles']['role-id:1']['original']
    assert original['parts']==[{'type':2,'good':111}]
    lua.execute('assert(source_unowned.IsOwned and ui_unowned.IsOwned and #authoritative_inventory.owned_goods==1 and authoritative_inventory.owned_goods[1]==111)')
    checks.append('automatic startup; local manager and UI copies owned; authoritative inventory unchanged; no keys')
    lua.execute('hall_active=true;manager.CharacterUIIsOpened=true;map_post();ticks(2);assert((lobby_restore_calls or 0)==0);manager.IsActived=false;manager.CharacterUIIsOpened=false;ticks(2);assert(lobby_restore_calls==1);ticks(2);assert(lobby_restore_calls==1);hall_active=false;manager.IsActived=true;manager.CharacterUIIsOpened=true;ticks(4)')
    checks.append('title restore skips an open character UI, then rebuilds once after it closes and the local overlay is available')
    # A normal equip must cross the manager ownership check, then persist in
    # the event callback before either a polling tick or a manual save.
    lua.execute('normal_equip_unowned()')
    data=json.loads(save.read_text(encoding='utf-8'))
    assert data['roles']['role-id:1']['current']['parts']==[{'type':2,'good':111},{'type':3,'good':222}]
    assert not data['roles']['role-id:1']['slots']
    lua.execute('displayed_role=2;ui.CurrRole=2;baseline();ticks(3);displayed_role=1;ui.CurrRole=1;baseline();ticks(3);assert(unowned.IsEquipped)')
    assert json.loads(save.read_text(encoding='utf-8'))['roles']['role-id:1']['current']['parts']==[{'type':2,'good':111},{'type':3,'good':222}]
    checks.append('normal equip event automatically saves current before polling/manual save; immediate A-B-A restores it')
    lua.execute('click("save")')
    data=json.loads(save.read_text(encoding='utf-8'))
    assert data['roles']['role-id:1']['slots']['1']['parts']==[{'type':2,'good':111},{'type':3,'good':222}]
    assert data['roles']['role-id:1']['original']==original
    lua.execute('assert(source_unowned.IsOwned and source_owned.IsOwned and ui.Btn_Reset.enabled and not ui.bCannotSave)')
    checks.append('original save button writes isolated preset; original outfit and account inventory unchanged')
    before=save.read_bytes()
    lua.execute('displayed_role=2;baseline();ticks(4)')
    assert save.read_bytes()==before
    lua.execute('ui.CurrRole=2;ticks(3);assert(not unowned.IsEquipped)')
    lua.execute('displayed_role=1;ui.CurrRole=1;baseline();ticks(3);assert(unowned.IsEquipped and color.R==.1)')
    assert json.loads(save.read_text(encoding='utf-8'))['roles']['role-id:1']['original']==original
    checks.append('same-manager A-B-A restore protects original snapshot and local current outfit')
    before=save.read_bytes()
    lua.execute('manager.CharacterUIIsOpened=false;baseline();ticks(3);assert(unowned.IsEquipped)')
    assert save.read_bytes()==before
    lua.execute('manager.CharacterUIIsOpened=true;ticks(3)')
    checks.append('close/reopen restores isolated outfit without overwriting original archive')
    # The precise Func=0 failure from the current game is enforced by the
    # fixture; only a native UWidget function can be registered.
    lua.execute('ticks(20);assert(hook_id==4);assert(#ui.SavePreset:GetBindings()==1 and #ui.LoadPreset:GetBindings()==1)')
    before=save.read_bytes()
    lua.execute('StaticFindObject("/Script/UMG.Widget:ForceLayoutPrepass")(ui);assert(hook_id==4)')
    assert save.read_bytes()==before
    lua.execute('assert(#ui.Equip:GetBindings()==1 and #ui.Unequip:GetBindings()==1 and #ui.preview:GetBindings()==1)')
    checks.append('invalid transient package lookup rejected; class outer used; AS Func=0 avoided; five bridges bind once')
    lua.execute('manager.CharacterUIIsOpened=false;ticks(3);baseline();ticks(15);assert(unowned.IsEquipped and color.R==.1)')
    assert save.read_bytes()==before
    lua.execute('manager.CharacterUIIsOpened=true;ticks(3);baseline();map_post();ticks(3);assert(unowned.IsEquipped)')
    assert save.read_bytes()==before
    lua.execute("baseline();begin_log_count=#logs;begin_post({get=function() return character end});ticks(3)")
    lua.execute("for i=begin_log_count+1,#logs do assert(not logs[i]:find('local restore requested after',1,true)) end")
    lua.execute("manager.CheckedSlotIndex=1;click('load');assert(unowned.IsEquipped)")
    assert save.read_bytes()==before
    checks.append('map hook and late closed-screen cloud refresh restore local; ordinary character BeginPlay does not create a restore lifecycle')
    # Missing unreflected activity/getter data must not reject a fully proven
    # actor/world/role association. Components are resolved via native engine API.
    lua.execute('''
        manager.IsActived=nil
        local old_getter=character.GetSuitCom
        character.CachedSuitCom=nil;character.Character=nil
        character.GetSuitCom=function() error('unreflected AS getter') end
        character.GetComponentsByClass=function() return array({com}) end
        com.GetOwner=function() return character end
        ticks(3);assert(unowned.IsEquipped)
        character.GetSuitCom=old_getter;manager.IsActived=true
    ''')
    assert save.read_bytes()==before
    checks.append('native component fallback without cached component; optional activity/avatar enum not required')
    # Local preset selection follows the original UI instead of a Mod shortcut.
    lua.execute('manager.CheckedSlotIndex=2;character.GetAddress=function() return 303 end;allparts(function(p) p.IsEquipped=false;p.IsPreviewing=false end);poll();click("save");assert(local_tips[#local_tips].message=="服装预设已保存（本地）")')
    assert json.loads(save.read_text(encoding='utf-8'))['roles']['role-id:1']['slots']['2']['parts']==[]
    lua.execute('owned.IsEquipped=true;poll();click("load");assert(not owned.IsEquipped and not unowned.IsEquipped)')
    lua.execute('manager.CheckedSlotIndex=1;click("load");assert(unowned.IsEquipped);ticks(3)')
    lua.execute('manager.CheckedSlotIndex=3;unowned.IsEquipped=false;auto_event();click("save");manager.CheckedSlotIndex=1;click("load");ticks(3)')
    data=json.loads(save.read_text(encoding='utf-8'))['roles']['role-id:1']['slots']
    assert data['1']['parts']==[{'type':2,'good':111},{'type':3,'good':222}]
    assert data['2']['parts']==[]
    assert data['3']['parts']==[{'type':2,'good':111}]
    checks.append('three original UI manual slots save immediately after model identity changes without waiting for background settling; empty and clothed presets restore')
    # Read an existing account preset without calling any writeback function.
    lua.execute('manager.CheckedSlotIndex=4;click("load");assert(owned.IsEquipped and not unowned.IsEquipped and color.R==.8);ticks(3)')
    data=json.loads(save.read_text(encoding='utf-8'))
    assert data['roles']['role-id:1']['original_slots']['4']['parts']==[{'type':2,'good':111}]
    assert data['roles']['role-id:1']['original']==original
    lua.execute('manager.CheckedSlotIndex=1;click("load");ticks(3);assert(unowned.IsEquipped and color.R==.1)')
    lua.execute('assert(account_preset.Index==4);account_preset.WornClothes:ForEach(function(_,e) assert(e:get().ID==111) end)')
    checks.append('original account preset is read-only; isolated overlay never writes account proxy')
    lua.execute('assert(#preset_tips>0);for _,tip in ipairs(preset_tips) do assert(tip.removed and tip.visibility==1) end;assert(manager.LoadSuccTip==nil)')
    checks.append('manual and automatic preview restore remove their original success widgets; no repeated native preset tips')
    # The same file reloads automatically in a new Lua session, without input.
    lua.execute('baseline();calls={}')
    lua2=LuaRuntime(unpack_returned_tuples=True)
    lua2.globals().directory=str(scripts)+'/'
    lua2.execute((ROOT/'lua-interface-fixture.lua').read_text(encoding='utf-8'))
    lua2.execute((scripts/'main.lua').read_text(encoding='utf-8'),name='@'+str(scripts/'main.lua'))
    # One startup poll initializes modules; the next three settle the model.
    lua2.execute('ticks(4);assert(unowned.IsEquipped and next(keys)==nil)')
    checks.append('fresh Mod session restores isolated current outfit automatically')
    # The live VR manager inherits the desktop manager but intentionally keeps
    # IsActived=false while CharacterUIIsOpened=true. All remaining identity,
    # world, role and catalogue gates must still pass before local operations.
    vr_scripts=Path(folder)/'vr-manager'/'Scripts'
    shutil.copytree(scripts,vr_scripts,ignore=shutil.ignore_patterns('guard-*'))
    vr_save=vr_scripts.parent/'outfits.json'
    vr_seed=json.loads(save.read_text(encoding='utf-8'))
    vr_seed['roles']['role-id:1']['current']={
        'parts':[{'type':2,'good':111},{'type':3,'good':222,'stat':2}],
        'colors':[],'flags':{}}
    vr_save.write_text(json.dumps(vr_seed),encoding='utf-8')
    vr=LuaRuntime(unpack_returned_tuples=True)
    vr.globals().directory=str(vr_scripts)+'/'
    vr.execute((ROOT/'lua-interface-fixture.lua').read_text(encoding='utf-8'))
    vr.execute("""
        manager.GetFullName=function() return 'A_VR_PreviewCharacterManager /Game/Core/Map/Room_SingleVRMain.Room_SingleVRMain:PersistentLevel.VRManager' end
        manager.IsActived=false;manager.Character=nil;manager.CharacterUIIsOpened=true
        manager.UsingRoleID=0;manager.SelectedRoleID=0;manager.ClothingList=array({})
        manager.EquippedClothesColors=array({});manager.PreviewClothesColors=array({})
        ui.Character=nil;ui.CurrentAvatarCharacter=0;ui.CurrRole=0;ui.visible=false;avatar.AvatarData.RoleId=1
        room_active=true;vr_mode=true
        plans={}
        for index=0,2 do
            plans[index]=obj('UI_CostumeButtonPlan_C','/Engine/Transient.Plan'..index,600+index)
            plans[index].ClientIndex=index;plans[index].IsLocked=true;plans[index].IsChecked=index==0
            plans[index].Data={SuitList=array({})}
        end
        ui.Plans=array({plans[0],plans[1],plans[2]})
        local inherited_find=FindAllOf
        FindAllOf=function(class)
            if class=='A_PreviewCharacterManager' or class=='A_PreviewCharacterManager_C' then return {} end
            if class=='A_VR_PreviewCharacterManager' or class=='A_VR_PreviewCharacterManager_C' then return {manager} end
            return inherited_find(class)
        end
    """)
    vr.execute((vr_scripts/'main.lua').read_text(encoding='utf-8'),name='@'+str(vr_scripts/'main.lua'))
    vr.execute('ticks(5);assert(unowned.IsEquipped and unowned.Stat==2);assert(#ui.SavePreset:GetBindings()==0 and #ui.LoadPreset:GetBindings()==0);assert(#ui.Btn_Save.OnClicked:GetBindings()==1 and #ui.Btn_Reset.OnClicked:GetBindings()==1);assert(#ui.Equip:GetBindings()==1 and #ui.EventFullDressSelecterChange:GetBindings()==1);assert(not plans[0].IsLocked and not plans[1].IsLocked and not plans[2].IsLocked);assert((room_restore_calls or 0)==1)')
    vr.execute("room_com.CurrentSuitID=111;custom.GetAddress=function() return 399 end;begin_post({get=function() return custom end});ticks(5);assert((room_restore_calls or 0)==1 and room_com.CurrentSuitID==111)")
    vr.execute("""
        ui.visible=true;manager.CheckedSlotIndex=0
        for index=0,2 do plans[index].IsChecked=index==2 end
        pending_capture={roles={{name='role-1',sequence='1',
            original={parts={{good=111,type=2}},colors={},flags={}},
            current={parts={{good=111,type=2},{good=222,type=3,stat=2}},colors={},flags={}}}}}
        auto_event()
        assert(unowned.IsEquipped and unowned.Stat==2)
        click_vr('save')
        assert(local_tips[#local_tips].message=='服装预设已保存（本地）')
    """)
    vr_data=json.loads(vr_save.read_text(encoding='utf-8'))
    assert vr_data['roles']['role-id:1']['current']['parts']==[{'good':111,'type':2},{'good':222,'type':3,'stat':2}]
    assert vr_data['roles']['role-id:1']['slots']['2']['parts']==[{'good':111,'type':2},{'good':222,'type':3,'stat':2}]
    vr.execute("baseline();click_vr('load');assert(unowned.IsEquipped and unowned.Stat==2);assert(local_tips[#local_tips].message=='服装预设已读取（本地）');assert((room_restore_calls or 0)==2);assert(not plans[0].IsLocked and not plans[1].IsLocked and not plans[2].IsLocked)")
    vr.execute("""
        ui.visible=false
        avatar.AvatarData.RoleId=2;avatar_ready();assert((room_restore_calls or 0)==3 and not unowned.IsEquipped)
        baseline();avatar.AvatarData.RoleId=1;avatar_ready()
        assert((room_restore_calls or 0)==4 and unowned.IsEquipped and unowned.Stat==2)
        local new_com=obj('U_AC_Suit','/Game/Experiment.Room:PersistentLevel.Suit',704)
        new_com.InitSuitCompleted=true;new_com.CurrentSuitID=111
        local new_avatar=obj('AvatarPawn_Single_C','/Game/Experiment.Room:PersistentLevel.Avatar',703)
        new_avatar.bAvatarHasInitialized=false;new_avatar.AvatarData={RoleId=1};new_avatar.AC_Suit=new_com
        new_avatar.OnSetAvatarDataFinished=delegate()
        new_avatar.OnAvatarInitialized=delegate()
        new_avatar.EventOnFemaleChanged=delegate()
        avatar=new_avatar;room_com=new_com;custom.PlayerAvatar=new_avatar;vr_room.PlayerAvatar=new_avatar
        baseline();begin_post({get=function() return new_avatar end})
        new_avatar.bAvatarHasInitialized=true;avatar_initialized(new_avatar)
        assert((room_restore_calls or 0)==5 and unowned.IsEquipped and unowned.Stat==2)
        local h_com=obj('U_AC_Suit','/Game/Experiment.Room:PersistentLevel.HSuit',714)
        h_com.InitSuitCompleted=true;h_com.CurrentSuitID=111
        local h_avatar=obj('AvatarPawn_Single_C','/Game/Experiment.Room:PersistentLevel.HAvatar',713)
        h_avatar.bAvatarHasInitialized=false;h_avatar.AvatarData={RoleId=1};h_avatar.AC_Suit=h_com
        -- The current experiment target exposes this field as a TrivialObject:
        -- GetBindings is readable but Add is not callable. The other two
        -- lifecycle delegates must still bind and drive restore.
        h_avatar.OnSetAvatarDataFinished={GetBindings=function() return {} end,
            Add=function() error('attempt to call a TrivialObject value (method Add)') end}
        h_avatar.OnAvatarInitialized=delegate()
        h_avatar.EventOnFemaleChanged=delegate()
        custom.InHMode=true;custom.CurrentSelectFemaleData={Name='role-1'};custom.targetFemale=h_avatar;room_com=h_com
        baseline();begin_post({get=function() return h_avatar end})
        h_avatar.bAvatarHasInitialized=true;avatar_female_changed(h_avatar)
        assert((room_restore_calls or 0)==6 and unowned.IsEquipped and unowned.Stat==2)
    """)
    vr_restart=LuaRuntime(unpack_returned_tuples=True)
    vr_restart.globals().directory=str(vr_scripts)+'/'
    vr_restart.execute((ROOT/'lua-interface-fixture.lua').read_text(encoding='utf-8'))
    vr_restart.execute("manager.GetFullName=function() return 'A_VR_PreviewCharacterManager /Game/Core/Map/Room_SingleVRMain.Room_SingleVRMain:PersistentLevel.VRManager' end;manager.IsActived=false;manager.Character=nil;manager.CharacterUIIsOpened=false;manager.UsingRoleID=0;manager.SelectedRoleID=0;manager.ClothingList=array({});manager.EquippedClothesColors=array({});manager.PreviewClothesColors=array({});ui.Character=nil;ui.CurrentAvatarCharacter=0;ui.CurrRole=0;avatar.AvatarData.RoleId=1;room_active=true;vr_mode=true")
    vr_restart.execute((vr_scripts/'main.lua').read_text(encoding='utf-8'),name='@'+str(vr_scripts/'main.lua'))
    vr_restart.execute('ticks(5);assert(unowned.IsEquipped and unowned.Stat==2 and (room_restore_calls or 0)==1)')
    checks.append('exact VR manager discovery binds native save/load and clothing events; all three slots work; initialized room and H-mode avatars restore after role return or experiment load')
    # Continue testing in the reloaded session.
    lua=lua2
    before=save.read_bytes();count=len(lua.globals().calls)
    lua.execute('native_ready=false;click("save");click("load");ticks(3)')
    assert save.read_bytes()==before and len(lua.globals().calls)==count
    lua.execute('native_ready=true')
    checks.append('guard failure prevents every automatic/UI mutation and save')
    # Failed restoring and missing local presets cannot release save protection.
    lua.execute('character.GetAddress=function() return 33 end;baseline();missing_function="OnRolePresetEquipped";ticks(5)')
    assert save.read_bytes()==before
    lua.execute('missing_function=nil;manager.CheckedSlotIndex=99;click("load");owned.IsEquipped=false;ticks(4);click("save")')
    assert save.read_bytes()==before
    lua.execute('manager.CheckedSlotIndex=1;click("load");ticks(3);assert(unowned.IsEquipped)')
    checks.append('failed restore keeps files; original apply button can retry a valid local preset')
    before=save.read_bytes()
    lua.execute('character.GetAddress=function() return 44 end;unowned.GoodID=333;baseline();ticks(5)')
    assert save.read_bytes()==before
    checks.append('missing item preserves isolated and original saved profiles')
    assert not any('local wardrobe error' in message for message in lua.globals().logs.values()),list(lua.globals().logs.values())
    # Recycled wardrobe objects reset the filter without changing their address.
    lua.execute('manager.CharacterUIIsOpened=true;ui.IsShowUnownedCloth=false;ticks(4);assert(ui.IsShowUnownedCloth)')
    checks.append('same wardrobe object rebuilt: unowned visibility is reapplied every time')
    before=save.read_bytes()
    lua.execute('unowned.GoodID=222;baseline();manager.IsActived=false;manager.CharacterUIIsOpened=false;room_active=true;map_post();ticks(4);assert(room_restore_calls==1 and room_com.CurrentSuitID==222)')
    assert save.read_bytes()==before
    lua.execute('room_com.CurrentSuitID=111;ticks(4);assert(room_restore_calls==1);avatar.GetAddress=function() return 333 end;room_com.GetAddress=function() return 444 end;ticks(15);assert(room_restore_calls==2)')
    lua.execute('''
        local h_com=obj('U_AC_Suit','/Game/DesktopExperiment.Room:PersistentLevel.HSuit',814)
        h_com.InitSuitCompleted=true;h_com.CurrentSuitID=111
        local h_avatar=obj('AvatarPawn_Single_C','/Game/DesktopExperiment.Room:PersistentLevel.HAvatar',813)
        h_avatar.bAvatarHasInitialized=false;h_avatar.AvatarData={RoleId=1};h_avatar.AC_Suit=h_com
        h_avatar.OnSetAvatarDataFinished=delegate()
        h_avatar.OnAvatarInitialized=delegate()
        h_avatar.EventOnFemaleChanged=delegate()
        custom.InHMode=true;custom.CurrentSelectFemaleData={Name='role-1'};custom.targetFemale=h_avatar;room_com=h_com
        baseline();begin_post({get=function() return h_avatar end})
        ticks(4)
        assert(room_restore_calls==3 and unowned.IsEquipped)
        local h2_com=obj('U_AC_Suit','/Game/DesktopExperiment.Room:PersistentLevel.HSuit2',816)
        h2_com.InitSuitCompleted=true;h2_com.CurrentSuitID=111
        local h2_avatar=obj('AvatarPawn_Single_C','/Game/DesktopExperiment.Room:PersistentLevel.HAvatar2',815)
        h2_avatar.bAvatarHasInitialized=false;h2_avatar.AvatarData={RoleId=1};h2_avatar.AC_Suit=h2_com
        h2_avatar.OnSetAvatarDataFinished=delegate()
        h2_avatar.OnAvatarInitialized=delegate()
        h2_avatar.EventOnFemaleChanged=delegate()
        baseline();custom.targetFemale=h2_avatar;custom.CurrentSelectFemaleData={Name='role-1'}
        -- The verified RoomManagerBase local action event marks formal H entry
        -- after deployment selection. It must create a distinct restore
        -- lifecycle even when the role index and source address match.
        room_com=h2_com;custom.FemaleSelectIndex=0
        local performer=obj('A_HPerformer','/Game/DesktopExperiment.Room:PersistentLevel.HPerformer',817)
        performer.IsMyHPerformer=true;performer.EventOnPlaying=delegate()
        local visible=obj('A_CharacterAlet','/Game/DesktopExperiment.Room:PersistentLevel.VisibleAlet',818)
        visible.Character=1 -- CharacterToRoleID preserves this sparse account ID
        visible.AC_Suit=h2_com
        visible.GetClass=function()
            local class=obj('Class','/Script/Angelscript.A_CharacterFemale',10818)
            class.GetSuperStruct=function() return nil end
            return class
        end
        local other=obj('A_CharacterGalatea','/Game/DesktopExperiment.Room:PersistentLevel.OtherFemale',819)
        other.Character=7;other.AC_Suit=h2_com;other.GetClass=visible.GetClass
        -- The direct first-female field must not override the selected second
        -- participant. Its enum resolves another account role/profile.
        performer.AnimInstanceList=array({other,visible});performer.FemaleAnimInstance=other
        custom.FemaleSelectIndex=1;custom.HPerformer=nil
        -- Runtime logs show EventOnPlaying can precede the reflected InHMode
        -- publication. The exact local performer identity must still route the
        -- original preset callback through its H-character branch temporarily.
        custom.InHMode=false;expect_forced_h=true
        local_action_changed(2);ticks(4)
        -- The early local action marks the lifecycle but must not dress the
        -- source actor that HPerformer is about to replace.
        assert(room_restore_calls==3 and not unowned.IsEquipped)
        begin_post({get=function() return performer end})
        h_performer_playing(performer);ticks(4)
        assert(room_restore_calls==4 and unowned.IsEquipped and custom.InHMode==false and custom.HPerformer==nil)
        expect_forced_h=false
        local_action_changed(0)
        custom.InHMode=false;custom.CurrentSelectFemaleData=nil;custom.targetFemale=nil;custom.FemaleSelectIndex=0
    ''')
    assert save.read_bytes()==before
    lua.execute('for _,tip in ipairs(preset_tips) do assert(tip.removed) end;assert(custom.LoadSuccTip==nil)')
    checks.append('Desktop room restores once; final experiment resolves its sparse role ID through the account catalogue, honors selected female over direct first participant, and restores original manager context without idle repeats')
    lua.execute('room_active=false;manager.IsActived=true;manager.CharacterUIIsOpened=true')
    # A missed VR clothing delegate is recovered by the ten-second guard pass.
    before=save.read_bytes()
    lua.execute("""
        manager.IsActived=false;manager.CharacterUIIsOpened=false;room_active=true;vr_mode=true
        custom.CustomWidget=obj('Widget','/Engine/Transient.RoomPanel',550)
        custom.CustomWidget.IsVisible=function() return true end
        pending_capture={roles={{name='role-1',sequence='1',
            original={parts={{good=111,type=2}},colors={},flags={}},
            current={parts={{good=222,type=3},{good=111,type=2}},colors={},flags={}}}}}
        ticks(10)
    """)
    recovered=json.loads(save.read_text(encoding='utf-8'))
    assert recovered['roles']['role-id:1']['current']['parts']==[{'good':111,'type':2},{'good':222,'type':3}]
    fixed=save.read_bytes()
    lua.execute('ticks(5)');assert save.read_bytes()==fixed
    lua.execute("pending_capture.pid=999;pending_capture.roles[1].sequence='2';pending_capture.roles[1].current.parts={};ticks(3)")
    assert save.read_bytes()==fixed
    lua.execute("pending_capture.pid=777;native_ready=false;ticks(2)");assert save.read_bytes()==fixed
    lua.execute("native_ready=true;pending_capture=nil;room_active=false;manager.IsActived=true;manager.CharacterUIIsOpened=true")
    before=save.read_bytes()
    checks.append('missed VR clothing capture is consumed only by the ten-second recovery pass; stale PID, duplicate sequence and failed guard cannot overwrite local data')
    # Storage refuses corrupt data, failed flushes and original-archive overwrite.
    lua.globals().storage_path=str(scripts/'storage.lua');lua.globals().save_path=str(save)
    lua.execute(r'''
        s=dofile(storage_path).open(save_path,dofile(directory..'json.lua'),print)
        assert(s.seed_original('role-id:1',{parts={}}));assert(#s.original('role-id:1').parts==1)
        local fopen=io.open
        io.open=function(path,mode)
            local f,why=fopen(path,mode)
            if f and path==save_path..'.tmp' and mode=='wb' then
                return {write=function(_,data) return f:write(data) end,
                    flush=function() return nil end,close=function() return f:close() end}
            end
            return f,why
        end
        assert(not s.put('role-id:1',{parts={},colors={},flags={}}));assert(#s.get('role-id:1').parts==2)
        io.open=fopen
    ''')
    assert save.read_bytes()==before
    checks.append('original archive is immutable; failed flush preserves file and in-memory current')
    backup=Path(str(save)+'.bak');good=backup.read_bytes()
    save.write_text('corrupt primary')
    lua.execute('s=dofile(storage_path).open(save_path,dofile(directory.."json.lua"),print);assert(s.get("role-id:1"));assert(s.put("role-id:1",s.get("role-id:1")))')
    assert backup.read_bytes()==good
    save.write_text('bad primary');backup.write_text('bad backup')
    lua.execute('s=dofile(storage_path).open(save_path,dofile(directory.."json.lua"),print);assert(not s.writable());assert(not s.put("role-id:1",{}))')
    assert save.read_text(encoding='utf-8')=='bad primary'
    checks.append('corrupt primary recovery preserves valid backup; two bad copies stay read-only')
    # Reproduce the exact v0.5 context blocker in a separate session: even all
    # component access paths failing must not prevent clothing/dye capture.
    no_com_scripts=Path(folder)/'no-component'/'Scripts'
    shutil.copytree(scripts,no_com_scripts,ignore=shutil.ignore_patterns('guard-*'))
    no_com_save=no_com_scripts.parent/'outfits.json'
    lua3=LuaRuntime(unpack_returned_tuples=True)
    lua3.globals().directory=str(no_com_scripts)+'/'
    lua3.execute((ROOT/'lua-interface-fixture.lua').read_text(encoding='utf-8'))
    lua3.execute('character.CachedSuitCom=nil;character.Character=nil;character.GetSuitCom=function() error("unreflected") end;character.GetComponentByClass=function() error("unreflected") end')
    lua3.execute((no_com_scripts/'main.lua').read_text(encoding='utf-8'),name='@'+str(no_com_scripts/'main.lua'))
    lua3.execute('ticks(4);normal_equip_unowned()')
    captured=json.loads(no_com_save.read_text(encoding='utf-8'))['roles']['role-id:1']['current']
    assert len(captured['parts'])==2 and captured['colors'][0]['values'][0]['color']['R']==.1
    assert not captured['flags']
    lua3.execute('displayed_role=2;ui.CurrRole=2;baseline();ticks(3);displayed_role=1;ui.CurrRole=1;baseline();ticks(3);assert(unowned.IsEquipped and color.R==.1)')
    checks.append('all optional suit getters unavailable: automatic clothing/dye save and role restore still work; flags omitted')
    rejected_scripts=Path(folder)/'prime-unavailable'/'Scripts'
    shutil.copytree(scripts,rejected_scripts,ignore=shutil.ignore_patterns('guard-*'))
    lua4=LuaRuntime(unpack_returned_tuples=True)
    lua4.globals().directory=str(rejected_scripts)+'/'
    lua4.execute((ROOT/'lua-interface-fixture.lua').read_text(encoding='utf-8'))
    lua4.execute('missing_function="K2_TimerExists"')
    lua4.execute((rejected_scripts/'main.lua').read_text(encoding='utf-8'),name='@'+str(rejected_scripts/'main.lua'))
    lua4.execute('ticks(140);assert(#ui.SavePreset:GetBindings()==0 and #ui.LoadPreset:GetBindings()==0 and bridge_serial==328 and next(keys)==nil)')
    checks.append('missing engine prime refuses delegate Add; native guards remain; failed rooted objects capped at 128')
    # Lost engine dispatch used to leave pending=true forever. Reproduce that
    # failure without pretending to reproduce UE4SS's registry internals.
    lua5=LuaRuntime(unpack_returned_tuples=True)
    lua5.globals().directory=str(scripts)+'/'
    lua5.execute((ROOT/'lua-interface-fixture.lua').read_text(encoding='utf-8'))
    lua5.execute('''
        local original_hook=RegisterHook
        RegisterHook=function(...)
            assert(not inside_game,'persistent hook registered during game callback')
            return original_hook(...)
        end
        ExecuteInGameThread=function(f)
            queued=function()
                inside_game=true;local okay,problem=pcall(f);inside_game=false
                assert(okay,problem)
            end
        end
    ''')
    lua5.execute((scripts/'main.lua').read_text(encoding='utf-8'),name='@'+str(scripts/'main.lua'))
    lua5.execute('''
        local lost=queued
        assert(hook_id==4 and bridge_serial==200)
        poll();local replacement=queued;assert(replacement~=lost)
        lost();assert(bridge_serial==200) -- expired closure cannot initialize/apply
        replacement();assert(bridge_serial>200 and hook_id==4)
        local applied=bridge_serial;lost();assert(bridge_serial==applied)
    ''')
    checks.append('persistent hooks registered before game work; lost dispatch recovers at existing ten-second interval; expired callback cannot replay mutations')
result={'passed':True,'checks':checks,'game_controlled':False,'lua_json_io_real':True,
        'ue_reflection_simulated':True,'native_delegate_registration_and_dispatch_simulated':True,
        'original_account_preset_schema_simulated':True,'native_probe_simulated':True,
        'actual_game_automatic_restore_and_ui_preset_verified':False}
(ROOT/'local-verification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
