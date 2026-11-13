"""Reproduce the FString early return with actual Lua userdata. No game control."""
from pathlib import Path
import json
from lupa import LuaRuntime
ROOT=Path(__file__).resolve().parent
lua=LuaRuntime(unpack_returned_tuples=True)
lua.globals().fd_current=str(ROOT/'fd_clothing_guard/Scripts/customization.lua')
lua.globals().fd_previous=str(ROOT/'regression/customization-v086.lua')
lua.execute(r'''
logs={};function log(message) logs[#logs+1]=message end
local serial=0
function widget(name)
 serial=serial+1
 return {address=serial,name=name,visibility=3,opacity=0.35,shown=true,
 IsValid=function() return true end,GetAddress=function(self) return self.address end,
 GetFullName=function(self) return self.name end,IsVisible=function(self) return self.shown end,
 GetVisibility=function(self) return self.visibility end,SetVisibility=function(self,v) self.visibility=v end,
 GetRenderOpacity=function(self) return self.opacity end,SetRenderOpacity=function(self,v) self.opacity=v end}
end
ui=widget('UI_InGame_ColorSetting_C /World.Settings');ui.InHall=true
for _,key in ipairs({'Button_PubicHairVisible','Button_PubicHairVisibleTips','Button_PubicHairColor','WBP_RefreshPubicHair','Button_HairColor','Button_HairColorTips','Overlay_PubicHairVisible','Overlay_PubicHair'}) do ui[key]=widget(key) end
ui.WG_Selecter_PubicHair=widget('selector');ui.WG_Selecter_PubicHair.IsLock=true;ui.WG_Selecter_PubicHair.UnlockLevel=4
ui.WG_Selecter_PubicHair.CanvasPanel_1=widget('canvas');ui.WG_Selecter_PubicHair.Button_Tips=widget('tips')
FindAllOf=function() return widget_missing and {} or {ui} end
favor_reads=0;favor_writes=0
GetRoleFavor=function() favor_reads=favor_reads+1;error('UI adapter must not query or replace real affinity') end
SetRoleFavor=function() favor_writes=favor_writes+1;error('real progression writes forbidden') end
-- Real userdata with the same explicit ToString interface as UE4SS FString.
name=assert(io.tmpfile());assert(type(name)=='userdata')
methods=debug.getmetatable(name).__index
original_to_string=methods.ToString
role='Talon';conversion_fails=false
methods.ToString=function(self) assert(self==name);if conversion_fails then error('unavailable name') end;return role end
ui.CustomData={Name=name};ui.FemaleData={Name=name};ui.PubicHairVisible=false
old=dofile(fd_previous).open(log);old.tick(true)
assert(ui.Button_PubicHairVisible.visibility==3 and ui.WG_Selecter_PubicHair.IsLock and #logs==0)
controller=dofile(fd_current).open(log)
controller.tick(false);assert(ui.Button_PubicHairVisible.visibility==3)
controller.tick(true)
assert(ui.Button_PubicHairVisible.visibility==0 and ui.Button_PubicHairVisibleTips.visibility==2)
assert(not ui.WG_Selecter_PubicHair.IsLock and ui.WG_Selecter_PubicHair.UnlockLevel==0)
local enabled_notice=false
for _,message in ipairs(logs) do
 if message:find('LOCAL customization controls enabled for Talon',1,true) then enabled_notice=true end
end
assert(ui.Button_PubicHairColor.visibility==3 and enabled_notice)
''')
checks=['actual userdata reproduces previous silent early return; patched script resolves FString and opens local controls only when ready']
lua.execute("ui.PubicHairVisible=true;controller.tick(true);assert(ui.Button_PubicHairColor.visibility==0 and ui.WBP_RefreshPubicHair.visibility==0);ui.PubicHairVisible=false;controller.tick(true);assert(ui.Button_PubicHairColor.visibility==3)")
checks.append('pubic visibility toggle retains original conditional color UI behavior')
lua.execute('''
controller.tick(false);assert(ui.Button_PubicHairVisible.visibility==3 and ui.WG_Selecter_PubicHair.IsLock and ui.WG_Selecter_PubicHair.UnlockLevel==4)
role='ADA';ui.InHall=false;controller.tick(true);assert(ui.Button_PubicHairVisible.visibility==0)
ui.Button_PubicHairVisible.visibility=3;ui.WG_Selecter_PubicHair.IsLock=true;controller.tick(true)
assert(ui.Button_PubicHairVisible.visibility==0 and not ui.WG_Selecter_PubicHair.IsLock)
''')
checks.append('room FemaleData also accepts FString; local UI reapplied after game refresh; isolation loss restores controls')
lua.execute('''
controller.tick(false);logs={};conversion_fails=true;controller.tick(true)
assert(ui.Button_PubicHairVisible.visibility==3 and ui.WG_Selecter_PubicHair.IsLock and #logs==2)
for i=1,20 do controller.tick(true) end;assert(#logs==2)
conversion_fails=false;role='UnknownRole';controller.tick(true);assert(ui.Button_PubicHairVisible.visibility==3 and #logs==3)
for i=1,20 do controller.tick(true) end;assert(#logs==3)
role='';controller.tick(true);assert(ui.Button_PubicHairVisible.visibility==3)
''')
checks.append('failed, empty or unknown name conversion never unlocks a guessed role; waiting messages deduplicated')
lua.execute('''
local original_find=StaticFindObject
local unsafe_native_lookups=0
StaticFindObject=function(path)
 if path:find('KismetStringLibrary',1,true) then
  unsafe_native_lookups=unsafe_native_lookups+1
  error('unconverted userdata must never reach a native string comparison')
 end
 if original_find then return original_find(path) end
end
conversion_fails=true;controller.tick(true)
conversion_fails=false;role='';controller.tick(true)
assert(unsafe_native_lookups==0,'unsafe native FString fallback was used')
assert(ui.Button_PubicHairVisible.visibility==3 and ui.WG_Selecter_PubicHair.IsLock)
StaticFindObject=original_find
''')
checks.append('invalid or empty userdata conversion never invokes native FString comparison after settings refresh')
lua.execute('''
role='Talon';ui.shown=false;controller.tick(true);assert(ui.Button_PubicHairVisible.visibility==3)
ui.shown=true;controller.tick(true);assert(ui.Button_PubicHairVisible.visibility==0)
controller.tick(false);ui.InHall=true;ui.CustomData.Name='Erika';controller.tick(true);assert(ui.Button_PubicHairVisible.visibility==0)
assert(favor_reads==0 and favor_writes==0)
''')
checks.append('hidden UI skipped; ordinary string names remain supported; adapter does not query/write real affinity')
lua.execute('''
logs={};widget_missing=true
local now=os.time();os.time=function() return now end;now=now+2
for i=1,20 do controller.tick(true) end;assert(#logs==1)
widget_missing=false;now=now+2;controller.tick(true);assert(ui.Button_PubicHairVisible.visibility==0)
methods.ToString=original_to_string;name:close()
''')
checks.append('missing widget reports once and recovers on appearance; no hotkeys or game automation')
result={'passed':True,'checks':checks,'actual_lua_userdata':True,'ue_widgets_simulated':True,'game_controlled':False,'actual_game_customization_verified':False}
(ROOT/'customization-name-verification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print('Passed',len(checks),'FString and local UI scope checks')
