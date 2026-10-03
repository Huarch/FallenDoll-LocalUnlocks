"""Original slot indices and UI dispatch order; no game process is controlled."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import shutil
from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent
checks = []

def session(scripts):
    lua = LuaRuntime(unpack_returned_tuples=True)
    lua.globals().directory = str(scripts) + '/'
    lua.execute((ROOT / 'lua-interface-fixture.lua').read_text(encoding='utf-8'))
    lua.execute('''
        FText=function(text) return text end
        preset_notices={}
        local load_module=dofile
        dofile=function(path)
            local module=load_module(path)
            if path:match('notifications%.lua$') then
                local open=module.open
                module.open=function(log)
                    local controller=open(log)
                    local notice=controller.preset_saved
                    controller.preset_saved=function(key)
                        local role,slot=key:match('^(.*)|([^|]+)$')
                        local file=assert(io.open(directory..'../outfits.json','rb'))
                        local data=load_module(directory..'json.lua').decode(file:read('*a'));file:close()
                        assert(data.roles[role].slots[slot],'save notification must follow disk commit')
                        preset_notices[#preset_notices+1]=key
                        return notice(key)
                    end
                    return controller
                end
            end
            return module
        end
        plans={}
        for index=0,3 do
            local plan=obj('U_UI_CostumeButtonPlan','/Engine/Transient.Plan'..index,300+index)
            plan.ClientIndex=index;plan.IsLocked=true;plan.Data={SlotIndex=index,SuitList=array({})}
            plan.title='LOCKED';plans[index]=plan
            local middle=obj('U_HorizonScrolling_MiddleText','/Engine/Transient.Label'..index,500+index)
            local label=obj('RichTextBlock','/Engine/Transient.Text'..index,600+index)
            local plain=obj('TextBlock','/Engine/Transient.PlainText'..index,700+index)
            middle.Text='LOCKED';middle.UseRichText=false
            label.text='LOCKED';plain.text='LOCKED'
            local function get(self) return {ToString=function() return self.text end} end
            label.GetText=get;plain.GetText=get
            label.SetText=function(self,text) self.text=tostring(text);label_writes=(label_writes or 0)+1 end
            plain.SetText=function(self,text) self.text=tostring(text);plan.title=self.text;label_writes=(label_writes or 0)+1 end
            middle.RichTextBlock_Text=label;middle.TextBlock_106=plain;plan.HorizonScrolling_MiddleText=middle
        end
        ui.Plans=array({plans[0],plans[1],plans[2],plans[3]})
        manager.CheckedSlotIndex=0
        local find=StaticFindObject
        StaticFindObject=function(path)
            if path=='/Script/Angelscript.U_UI_CostumeButtonPlan:Setup'
                or path=='/Script/Angelscript.U_UICostume:BanSaveBtn' then return nil end
            return find(path)
        end
        unrelated_plan=obj('U_UI_CostumeButtonPlan','/Engine/Transient.OtherPage',400)
        unrelated_plan.ClientIndex=0;unrelated_plan.IsLocked=true
        function choose(index)
            local plan=plans[index]
            if plan.IsLocked then return false end -- original CheckSuitPresetSlot
            manager.CheckedSlotIndex=index
            ui.Btn_Save.enabled=true;ui.Btn_Reset.enabled=false -- OnChecked_Slot
            ticks(4)
            return true
        end
        function ui_click(kind)
            local button=kind=='save' and ui.Btn_Save or ui.Btn_Reset
            if not button.enabled then return false end
            click(kind)
            -- Original EventBind_Btn_Save_OnClicked runs this AFTER Broadcast.
            ui.Btn_Save.enabled=false;ui.Btn_Reset.enabled=false
            ticks(4)
            return true
        end
    ''')
    lua.execute((scripts / 'main.lua').read_text(encoding='utf-8'), name='@' + str(scripts / 'main.lua'))
    lua.execute('ticks(5)')
    return lua

with TemporaryDirectory(prefix='fd-presets-') as folder:
    folder = Path(folder)
    old = folder / 'old/Scripts'
    scripts = folder / 'new/Scripts'
    for target in (old, scripts):
        shutil.copytree(ROOT / 'fd_clothing_guard/Scripts', target, ignore=shutil.ignore_patterns('*.dll'))
    prior = (ROOT / 'regression/wardrobe-v088.lua').read_bytes()
    (old / 'wardrobe.lua').write_bytes(prior)
    baseline = session(old)
    baseline.execute('''
        assert(plans[0].IsLocked and plans[1].IsLocked and plans[2].IsLocked)
        assert(not choose(1) and manager.CheckedSlotIndex==0)
        -- The observed game session clicked an empty slot; Load blocked the
        -- controller permanently, so a later Save never reached storage.
        click('load');ticks(4);click('save');ticks(4)
    ''')
    baseline_data = json.loads((old.parent / 'outfits.json').read_text())
    assert not baseline_data['roles']['role-id:1']['slots']
    checks.append('v0.8.8 reproduces locked original slots and empty Load preventing subsequent Save')

    lua = session(scripts)
    save = scripts.parent / 'outfits.json'
    lua.execute('''
        for index=0,2 do
            local middle=plans[index].HorizonScrolling_MiddleText
            assert(not plans[index].IsLocked and plans[index].title=='Preset '..(index+1))
            assert(middle.Text==plans[index].title and middle.RichTextBlock_Text.text==plans[index].title)
        end
        assert(plans[3].IsLocked and unrelated_plan.IsLocked)
        assert(ui.Btn_Save.enabled and not ui.Btn_Reset.enabled)
    ''')
    checks.append('only original UI indices 0/1/2 unlock via local widget fields and native labels; unreflected Setup/BanSave are unavailable')

    before = save.read_bytes()
    lua.execute("click('load');ticks(4);assert(ui.Btn_Save.enabled);assert(ui_click('save'))")
    assert json.loads(save.read_text())['roles']['role-id:1']['slots']['0']['parts'] == [{'type': 2, 'good': 111}]
    checks.append('missing original/local preset keeps the active outfit/controller; first Save then succeeds')
    lua.execute('''
        assert(choose(1));allparts(function(p) p.IsEquipped=false;p.IsPreviewing=false end)
        auto_event();assert(ui_click('save'));assert(ui.Btn_Save.enabled and ui.Btn_Reset.enabled)
        assert(choose(2));unowned.IsEquipped=true;auto_event();assert(ui_click('save'))
    ''')
    slots = json.loads(save.read_text())['roles']['role-id:1']['slots']
    expected = {'0': [{'type': 2, 'good': 111}], '1': [], '2': [{'type': 3, 'good': 222}]}
    assert {key: slots[key]['parts'] for key in expected} == expected
    checks.append('all three real slots independently save owned, empty and unowned local outfits')
    checks.append('post-Broadcast native button disabling is repaired even with bCannotSave already false')
    lua.execute('''
        assert(#preset_notices==3,'notices='..#preset_notices..' logs='..table.concat(logs,' ; '))
        assert(preset_notices[1]=='role-id:1|0' and preset_notices[2]=='role-id:1|1' and preset_notices[3]=='role-id:1|2')
        auto_event();ticks(4);assert(#preset_notices==3,'automatic saves must stay silent')
        local open=io.open
        io.open=function(path,mode)
            if path:match('outfits%.json%.tmp$') and mode=='wb' then return nil,'simulated disk write failure' end
            return open(path,mode)
        end
        click('save');io.open=open;assert(#preset_notices==3,'failed disk commit must not report success')
    ''')
    checks.append('manual save notifies only after disk commit for each slot; automatic saves and failed writes stay silent')

    for index in range(3):
        lua.execute(f"assert(choose({index}));assert(ui_click('load'))")
        data = json.loads(save.read_text())
        assert data['roles']['role-id:1']['current']['parts'] == expected[str(index)]
        assert {key: data['roles']['role-id:1']['slots'][key]['parts'] for key in expected} == expected
    checks.append('load applies each exact original UI slot and persists current without overwriting other presets')
    lua.execute('''
        for index=0,2 do
            plans[index].IsLocked=true;plans[index].title='LOCKED'
            local middle=plans[index].HorizonScrolling_MiddleText
            middle.Text='LOCKED';middle.RichTextBlock_Text.text='LOCKED';middle.TextBlock_106.text='LOCKED'
        end
        ui.Btn_Save.enabled=false;ui.Btn_Reset.enabled=false;ui.bCannotSave=false;ticks(1)
        for index=0,2 do assert(not plans[index].IsLocked and plans[index].title=='Preset '..(index+1)) end
        assert(ui.Btn_Save.enabled and ui.Btn_Reset.enabled)
    ''')
    checks.append('late original SetupSlots and disabled native button state recover without relying on purchase callbacks')
    lua.execute('''
        -- Plain mode is the actual reported UI. The lock flag can already be
        -- false when the game's wrapper updates its text again.
        for index=0,2 do
            local middle=plans[index].HorizonScrolling_MiddleText
            middle.Text='LOCKED';middle.TextBlock_106.text='LOCKED';middle.RichTextBlock_Text.text='LOCKED'
        end
        ticks(1)
        for index=0,2 do assert(plans[index].title=='Preset '..(index+1)) end
        plans[0].HorizonScrolling_MiddleText.Text='预设 1';ticks(1)
        for index=0,2 do
            local middle=plans[index].HorizonScrolling_MiddleText
            assert(middle.Text=='预设 '..(index+1) and middle.TextBlock_106.text==middle.Text and middle.RichTextBlock_Text.text==middle.Text)
        end
    ''')
    checks.append('ordinary visible text, hidden rich text and wrapper FString all recover with an already-cleared lock flag; original localized title format retained')
    lua.execute('''
        local changes=0
        for _,button in ipairs({ui.Btn_Save,ui.Btn_Reset}) do
            local original=button.SetIsEnabled
            button.SetIsEnabled=function(self,value) changes=changes+1;original(self,value) end
        end
        local setup_calls=0
        for _,name in ipairs(calls) do if name=='Setup' then setup_calls=setup_calls+1 end end
        local before_labels=label_writes
        ticks(100)
        local after=0
        for _,name in ipairs(calls) do if name=='Setup' then after=after+1 end end
        assert(changes==0 and after==setup_calls)
        assert(label_writes==before_labels,'steady observation must not write label text again')
        assert(#authoritative_inventory.owned_goods==1 and authoritative_inventory.owned_goods[1]==111)
        assert(account_preset.Index==4 and plans[0].Data.SlotIndex==0)
    ''')
    checks.append('steady observation makes no repeated UI writes; account inventory and slot DTOs remain unchanged')
    restarted = session(scripts)
    for index in range(3):
        restarted.execute(f"assert(choose({index}));assert(ui_click('load'))")
        assert json.loads(save.read_text())['roles']['role-id:1']['current']['parts'] == expected[str(index)]
    checks.append('fresh Lua session loads the same three disk presets without cloud slot records')
    restarted.execute('displayed_role=2;ui.CurrRole=2;baseline();ticks(4);assert(choose(0));assert(not ui.Btn_Reset.enabled)')
    assert {key: json.loads(save.read_text())['roles']['role-id:1']['slots'][key]['parts'] for key in expected} == expected
    checks.append('another character starts with empty local slots without loading or altering previous role presets')
    before = save.read_bytes()
    restarted.execute("native_ready=false;click('save');for index=0,2 do plans[index].IsLocked=true end;ui.Btn_Save.enabled=false;ticks(5);assert(plans[0].IsLocked and not ui.Btn_Save.enabled and #preset_notices==0)")
    assert save.read_bytes() == before
    checks.append('fresh guard failure prevents new slot unlocking, button re-enabling and local save changes')

report = {'passed': True, 'checks': checks, 'game_controlled': False,
          'ue_reflection_simulated': True, 'ui_dispatch_order_from_signed_cache': True,
          'real_game_slots_verified': False}
(ROOT / 'preset-verification.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
print(json.dumps(report, indent=2))
