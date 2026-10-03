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
    lua.execute('manager.IsActived=false;manager.CharacterUIIsOpened=false;ticks(4);assert(bridge_serial==200 and hook_id==0 and #ui.SavePreset:GetBindings()==0)')
    assert not save.exists()
    lua.execute('manager.IsActived=true;manager.CharacterUIIsOpened=true;ticks(2);assert(bridge_serial==200 and hook_id==0)')
    lua.execute('ticks(3);assert(next(keys)==nil and ui.IsShowUnownedCloth)')
    lua.execute('assert(primed==5 and bridge_serial==205)')
    checks.append('player-data loading and unsettled wardrobe create no observers; all five engine weak serials primed before Add')
    data=json.loads(save.read_text(encoding='utf-8'))
    original=data['roles']['role-id:1']['original']
    assert original['parts']==[{'type':2,'good':111}]
    lua.execute('assert(source_unowned.IsOwned and ui_unowned.IsOwned and #authoritative_inventory.owned_goods==1 and authoritative_inventory.owned_goods[1]==111)')
    checks.append('automatic startup; local manager and UI copies owned; authoritative inventory unchanged; no keys')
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
    lua.execute('ticks(20);assert(hook_id==2);assert(#ui.SavePreset:GetBindings()==1 and #ui.LoadPreset:GetBindings()==1)')
    before=save.read_bytes()
    lua.execute('StaticFindObject("/Script/UMG.Widget:ForceLayoutPrepass")(ui);assert(hook_id==2)')
    assert save.read_bytes()==before
    lua.execute('assert(#ui.Equip:GetBindings()==1 and #ui.Unequip:GetBindings()==1 and #ui.preview:GetBindings()==1)')
    checks.append('invalid transient package lookup rejected; class outer used; AS Func=0 avoided; five bridges bind once')
    lua.execute('manager.CharacterUIIsOpened=false;ticks(3);baseline();ticks(3);assert(unowned.IsEquipped and color.R==.1)')
    assert save.read_bytes()==before
    lua.execute('manager.CharacterUIIsOpened=true;ticks(3);baseline();map_post();ticks(3);assert(unowned.IsEquipped)')
    assert save.read_bytes()==before
    lua.execute('baseline();begin_post({get=function() return character end});ticks(3);assert(unowned.IsEquipped)')
    assert save.read_bytes()==before
    checks.append('map/model hooks and late closed-screen cloud refresh restore local without replacing files')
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
    lua.execute('manager.CheckedSlotIndex=2;allparts(function(p) p.IsEquipped=false;p.IsPreviewing=false end);poll();click("save")')
    assert json.loads(save.read_text(encoding='utf-8'))['roles']['role-id:1']['slots']['2']['parts']==[]
    lua.execute('owned.IsEquipped=true;poll();click("load");assert(not owned.IsEquipped and not unowned.IsEquipped)')
    lua.execute('manager.CheckedSlotIndex=1;click("load");assert(unowned.IsEquipped);ticks(3)')
    lua.execute('manager.CheckedSlotIndex=3;unowned.IsEquipped=false;auto_event();click("save");manager.CheckedSlotIndex=1;click("load");ticks(3)')
    data=json.loads(save.read_text(encoding='utf-8'))['roles']['role-id:1']['slots']
    assert data['1']['parts']==[{'type':2,'good':111},{'type':3,'good':222}]
    assert data['2']['parts']==[]
    assert data['3']['parts']==[{'type':2,'good':111}]
    checks.append('three original UI manual slots independent of automatic current; empty and clothed presets restore')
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
    lua.execute('room_com.CurrentSuitID=111;ticks(4);assert(room_restore_calls==2);avatar.GetAddress=function() return 333 end;ticks(4);assert(room_restore_calls==3)')
    assert save.read_bytes()==before
    lua.execute('for _,tip in ipairs(preset_tips) do assert(tip.removed) end;assert(custom.LoadSuccTip==nil)')
    checks.append('inactive preview manager: actual room avatar restore on scene/model recreation and late cloud reset; no save overwrite')
    lua.execute('room_active=false;manager.IsActived=true;manager.CharacterUIIsOpened=true')
    # Native arguments from the room's own UI bypass preview-manager events.
    before=json.loads(save.read_text(encoding='utf-8'))
    lua.execute("""
        manager.IsActived=false;manager.CharacterUIIsOpened=false;room_active=true
        custom.CustomWidget=obj('Widget','/Engine/Transient.RoomPanel',550)
        custom.CustomWidget.IsVisible=function() return true end
        pending_capture={roles={{name='role-1',sequence='1',
            original={parts={{good=111,type=2}},colors={},flags={}},
            current={parts={{good=222,type=3},{good=111,type=2}},colors={},flags={}}}}}
        -- Room native captures are consumed by the bounded 2s background probe.
        ticks(4)
    """)
    captured=json.loads(save.read_text(encoding='utf-8'))
    assert captured['roles']['role-id:1']['current']['parts']==[{'good':111,'type':2},{'good':222,'type':3}]
    assert captured['roles']['role-id:1']['original']==before['roles']['role-id:1']['original']
    assert captured['roles']['role-id:1']['slots']==before['roles']['role-id:1']['slots']
    fixed=save.read_bytes()
    lua.execute('ticks(5)');assert save.read_bytes()==fixed
    lua.execute("pending_capture.pid=999;pending_capture.roles[1].sequence='2';pending_capture.roles[1].current.parts={};ticks(3)")
    assert save.read_bytes()==fixed
    lua.execute("pending_capture.pid=777;native_ready=false;ticks(2)");assert save.read_bytes()==fixed
    lua.execute("native_ready=true;pending_capture=nil;room_active=false;manager.IsActived=true;manager.CharacterUIIsOpened=true")
    before=save.read_bytes()
    checks.append('native room UI autosave canonically sorted and persisted without preview events; slots/original kept; repeated, wrong-process and unguarded captures refused')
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
result={'passed':True,'checks':checks,'game_controlled':False,'lua_json_io_real':True,
        'ue_reflection_simulated':True,'native_delegate_registration_and_dispatch_simulated':True,
        'original_account_preset_schema_simulated':True,'native_probe_simulated':True,
        'actual_game_automatic_restore_and_ui_preset_verified':False}
(ROOT/'local-verification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
