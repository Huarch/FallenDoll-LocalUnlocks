"""Actual Lua workload regression; private fixtures only, no game access."""
from pathlib import Path
from tempfile import TemporaryDirectory
import ast,json,re,shutil
from lupa import LuaRuntime
ROOT=Path(__file__).resolve().parent
tree=ast.parse((ROOT/'verify_performance.py').read_text(encoding='utf-8'))
setup=next(ast.literal_eval(node.value) for node in tree.body if isinstance(node,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='setup' for t in node.targets))
keys=sorted(set(re.findall(r"'((?:Button_|WBP_|Overlay_|WG_)[A-Za-z0-9_]+)'",(ROOT/'fd_clothing_guard/Scripts/customization.lua').read_text(encoding='utf-8'))))
extra=r'''
construction_callbacks={}
NotifyOnNewObject=function(path,callback)
 assert(path=='/Script/Angelscript.U_UI_InGame_ColorSetting')
 construction_callbacks[path]=callback
end
native_getter_calls=0;settings_present=true
local original_widget=setting_widget
function setting_widget(name)
 local w=original_widget(name)
 for _,key in ipairs({'GetVisibility','GetRenderOpacity','IsVisible'}) do
   local getter=w[key]
   w[key]=function(...) native_getter_calls=native_getter_calls+1;return getter(...) end
 end
 setmetatable(w,{__index=function(self,key)
   if key=='Visibility' then
     if self==settings then return self.visible==false and 2 or 0 end
     return self.visibility
   elseif key=='RenderOpacity' then return self.opacity end
 end})
 return w
end
local previous=settings
settings=setting_widget(previous.name)
for key,value in pairs(previous) do
 if type(value)~='function' and not key:match('^Button_') and not key:match('^WBP_') and not key:match('^Overlay_') and not key:match('^WG_') then settings[key]=value end
end
for _,key in ipairs(widget_keys) do settings[key]=setting_widget(key) end
for _,key in ipairs({'WG_Slider_BreastSize','WG_Selecter_PubicHair','WG_Selecter_TattooStyle'}) do
 local child=settings[key];child.IsLock=true;child.UnlockLevel=4
 child.CanvasPanel_1=setting_widget('Content');child.Button_Tips=setting_widget('Tips')
end
local original_find=FindAllOf
FindAllOf=function(class)
 if class=='U_UI_InGame_ColorSetting' and not settings_present then
   counts.find=counts.find+1;query_counts[class]=(query_counts[class] or 0)+1
   return nil
 end
 return original_find(class)
end
'''
samples={};checks=[]
for label,source in (('baseline',ROOT/'regression/v0815'),('candidate',ROOT)):
    for state in ('absent','hidden','visible'):
        with TemporaryDirectory(prefix='fd-scan-workload-') as folder:
            scripts=Path(folder)/'Scripts'
            shutil.copytree(source/'fd_clothing_guard/Scripts',scripts,ignore=shutil.ignore_patterns('*.dll'))
            lua=LuaRuntime(unpack_returned_tuples=True);g=lua.globals()
            g.directory=scripts.as_posix()+'/';g.widget_keys=lua.table_from(keys)
            lua.execute((ROOT/'lua-interface-fixture.lua').read_text(encoding='utf-8'))
            lua.execute(setup);lua.execute(extra)
            g.settings_present=state!='absent';g.settings.visible=state=='visible'
            lua.execute((scripts/'main.lua').read_text(encoding='utf-8'),name='@'+str(scripts/'main.lua'))
            lua.execute('ticks(20);reset_counts();native_getter_calls=0;ticks(100)')
            result=dict(g.counts.items())
            result.update(settings_global_queries=g.query_counts['U_UI_InGame_ColorSetting'] or 0,native_ui_getters=g.native_getter_calls)
            samples[label+'_'+state]=result
            assert not any('local wardrobe error' in message for message in g.logs.values())
            if label=='candidate':
                assert result['settings_global_queries']==result['native_ui_getters']==0,(state,result,list(g.logs.values())[-3:])
                if state=='absent':
                    g.settings_present=True
                    g.construction_callbacks['/Script/Angelscript.U_UI_InGame_ColorSetting']()
                    g.settings.visible=True
                    lua.execute('ticks(1);assert(settings.Button_PubicHairVisible.visibility==0)')
                    assert g.query_counts['U_UI_InGame_ColorSetting']==1
                else:
                    g.settings.visible=True
                    lua.execute('settings.PubicHairVisible=true;ticks(1);assert(settings.Button_PubicHairColor.visibility==0)')
                    lua.execute('settings.Button_PubicHairVisible.visibility=3;ticks(1);assert(settings.Button_PubicHairVisible.visibility==0)')
                lua.execute('helper_mode="stale";ticks(4);assert(settings.Button_PubicHairVisible.visibility==3)')
                lua.execute('helper_mode="valid";ticks(1);assert(settings.Button_PubicHairVisible.visibility==0)')
                # Discovery refresh must fail over if the cached menu dies.
                if state!='absent':
                    old=g.settings;old.alive=False
                    lua.execute("settings=setting_widget('Rebuilt');settings.InHall=true;settings.CustomData={Name='ADA'};for _,key in ipairs(widget_keys) do settings[key]=setting_widget(key) end;ticks(1)")
                    assert g.query_counts['U_UI_InGame_ColorSetting']==1
checks.append('Missing settings cache has zero stable global scans; construction notification discovers a late menu on the next tick')
checks.append('Native Widget Visibility/RenderOpacity properties remove repeated UI getters; toggles and game resets are still corrected next tick')
checks.append('Stale appearance handshake restores original UI within four ticks; verified recovery reopens controls; dead menu refreshes discovery')
assert samples['baseline_absent']['settings_global_queries']==50
assert samples['baseline_visible']['native_ui_getters']>1000
for state in ('absent','hidden','visible'):
    old,new=samples['baseline_'+state],samples['candidate_'+state]
    assert old['guard']==new['guard'] and old['appearance']==new['appearance'] and old['pose']==new['pose']
checks.append('Guard/appearance/pose handshake cadence preserved; local files, progression and native guard binaries are unchanged by this workload test')
report={'passed':True,'game_controlled':False,'fps_measured':False,'nominal_seconds':50,'samples':samples,'checks':checks}
(ROOT/'scan-workload-verification.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
print(json.dumps(report,indent=2))
