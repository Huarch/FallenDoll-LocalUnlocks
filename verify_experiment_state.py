"""Targeted local-state event regression; simulated UE, no game interaction."""
from pathlib import Path
from tempfile import TemporaryDirectory
import copy
import json
import shutil
from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent
from itertools import product
for mode, (role_enum, role_id, role_name) in product(('Desktop', 'VR'), ((0, 0, 'Alet'), (1, 1, 'Erika'), (10, 10, 'Anya'), (17, 17, 'Celia'), (20, 20, 'Elizabeth'), (23, 23, 'Juzi'), (28, 28, 'Talon'), (31, 31, 'Galatea'), (32, 32, 'YanShi'), (33, 33, 'ADA'))):
    with TemporaryDirectory(prefix='fd-experiment-state-') as folder:
        scripts = Path(folder) / 'Scripts'
        shutil.copytree(ROOT / 'fd_clothing_guard/Scripts', scripts,
                        ignore=shutil.ignore_patterns('*.dll'))
        save = Path(folder) / 'outfits.json'
        original = {'parts': [{'good': 111, 'type': 2}], 'colors': [], 'flags': {'CustomClothColor': False}}
        current = {'parts': [{'good': 111, 'type': 2}, {'good': 222, 'type': 3}],
                   'colors': [{'part': 3, 'values': [{'index': 0, 'color':
                       {'R': .1, 'G': .2, 'B': .3, 'A': 1}, 'roughness': .7}]}],
                   'flags': {'CustomClothColor': True}}
        slot = copy.deepcopy(current)
        save.write_text(json.dumps({'schema': 1, 'roles': {f'role-id:{role_id}': {
            'current': current, 'original': original, 'slots': {'0': slot}}}}), encoding='utf-8')
        lua = LuaRuntime(unpack_returned_tuples=True)
        lua.globals().directory = str(scripts) + '/'
        lua.execute((ROOT / 'lua-interface-fixture.lua').read_text(encoding='utf-8'))
        lua.globals().vr_mode = mode == 'VR'
        lua.globals().test_enum = role_enum
        lua.globals().test_role = role_id
        lua.globals().test_name = role_name
        lua.execute('''
            manager.IsActived=false;manager.CharacterUIIsOpened=false;room_active=true
            proxy.GetAllRoles=function() return returned_array({{ID=test_role,Name=test_name}}) end
            avatar_enum_names={[0]='role-1',[test_enum]=test_name}
            avatar.AvatarData.RoleId=test_role;room_com.character=test_enum
            performer=obj('A_HPerformer','/Game/Room.Room:PersistentLevel.Performer',820)
            performer.IsMyHPerformer=true;performer.EventOnPlaying=delegate()
            female=obj('A_CharacterAlet','/Game/Room.Room:PersistentLevel.VisibleAlet',821)
            female.Character=0;female.AC_Suit=room_com
            female.GetClass=function()
                local cls=obj('Class','/Script/Angelscript.A_CharacterFemale',822)
                cls.GetSuperStruct=function() return nil end;return cls
            end
            performer.AnimInstanceList=array({female})
            custom.HPerformer=performer;custom.InHMode=true
            custom.CurrentSelectFemaleData={Name=test_name};custom.targetFemale=female
            panel=obj('Widget','/Engine/Transient.NewWidget',823)
            adjust=obj('Widget','/Engine/Transient.DressAdjust',824)
            adjust.IsVisible=function() return true end
            adjust.EventDressSelecterChange=delegate()
            adjust.EventResetClothState=delegate()
            custom.engine_weak_serial=true -- original engine binding already has a serial
            adjust.EventDressSelecterChange:Add(custom,'OnChangeDressState')
            adjust.EventResetClothState:Add(custom,'ResetAllClothState')
            panel.UI_InGame_Customize=adjust;custom.NewWidget=panel
            local original_find=FindAllOf
            FindAllOf=function(kind)
                if kind=='A_HPerformer' then return {performer} end
                return original_find(kind)
            end
            function state_event(source)
                for _,binding in ipairs(source:GetBindings()) do
                    if binding.FunctionName:ToString()=='ForceLayoutPrepass' then
                        local hook=hooks['/Script/UMG.Widget:ForceLayoutPrepass']
                        local context={get=function() return binding.Object end}
                        hook.pre(context);hook.post(context)
                    end
                end
            end
        ''')
        lua.execute((scripts / 'main.lua').read_text(encoding='utf-8'),
                    name='@' + str(scripts / 'main.lua'))
        lua.execute('''
            local_action_changed(2);h_performer_playing(performer);ticks(3)
            assert(#adjust.EventDressSelecterChange:GetBindings()==2)
            saved_restore_count=room_restore_calls
            -- The original backend path strips the unowned item. The actual
            -- performer still wears it and exposes its adjusted part state.
            experiment_state_rows={{ID=111,Type=2,Stat=1},{ID=222,Type=3,Stat=2}}
            pending_capture={roles={{name=test_name,sequence='1',
                original={parts={{good=111,type=2}},colors={},flags={}},
                current={parts={{good=111,type=2,stat=1}},colors={},flags={}}}}}
            state_event(adjust.EventDressSelecterChange)
            assert(room_restore_calls==saved_restore_count)
        ''')
        data = json.loads(save.read_text(encoding='utf-8'))['roles'][f'role-id:{role_id}']
        assert data['current']['parts'] == [
            {'good': 111, 'type': 2, 'stat': 1}, {'good': 222, 'type': 3, 'stat': 2}]
        assert data['original'] == original and data['slots']['0'] == slot
        assert data['current']['colors'] == current['colors']
        assert data['current']['flags'] == current['flags']
        lua.execute('ticks(3);assert(room_restore_calls==saved_restore_count)')
        assert json.loads(save.read_text())['roles'][f'role-id:{role_id}'] == data
        before = save.read_bytes()
        lua.execute('''
            native_ready=false;experiment_state_rows[1].Stat=0
            state_event(adjust.EventDressSelecterChange);native_ready=true
            performer.IsMyHPerformer=false
            state_event(adjust.EventDressSelecterChange);performer.IsMyHPerformer=true
        ''')
        assert save.read_bytes() == before
        lua.execute('''
            pending_capture=nil
            experiment_state_rows={{ID=111,Type=2,Stat=0},{ID=222,Type=3,Stat=0}}
            state_event(adjust.EventResetClothState)
            assert(room_restore_calls==saved_restore_count)
        ''')
        reset = json.loads(save.read_text())['roles'][f'role-id:{role_id}']
        assert reset['current'] == current and reset['slots']['0'] == slot
        lua.execute('''
            local_action_changed(0);custom.InHMode=false;custom.HPerformer=nil
            experiment_state_rows={{ID=111,Type=2,Stat=2},{ID=222,Type=3,Stat=1}}
            state_event(adjust.EventDressSelecterChange)
            assert(room_restore_calls==saved_restore_count)
        ''')
        room_saved = json.loads(save.read_text())['roles'][f'role-id:{role_id}']
        assert room_saved['current']['parts'] == [
            {'good': 111, 'type': 2, 'stat': 2}, {'good': 222, 'type': 3, 'stat': 1}]
        assert room_saved['original'] == original and room_saved['slots']['0'] == slot
        assert room_saved['current']['colors'] == current['colors']
        before = save.read_bytes()
        lua.execute('''
            custom.PlayerAvatar=female -- a non-possessed target is not the room player
            experiment_state_rows[1].Stat=0
            state_event(adjust.EventDressSelecterChange)
            custom.PlayerAvatar=avatar
        ''')
        assert save.read_bytes() == before
        assert not any('experiment state save failed' in x for x in lua.globals().logs.values())
        print(f'{mode} {role_name}: experiment and room events save current part states; sparse role ID overrides default actor; colors/original/slots preserved; remote room pawn rejected')
print('Simulated reflection/delegates only; real Desktop/VR result pending.')
