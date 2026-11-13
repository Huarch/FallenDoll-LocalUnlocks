"""Actual Lua modules with private UI/status fixtures; no game interaction."""
from pathlib import Path
import json,shutil
from lupa import LuaRuntime
ROOT=Path(__file__).resolve().parent
scripts=ROOT/'_build/customization-fixture/Scripts';scripts.mkdir(parents=True,exist_ok=True)
for name in ('json.lua','customization.lua','appearance.lua','object_cache.lua','tattoos.lua','events.lua'):shutil.copy2(ROOT/'fd_clothing_guard/Scripts'/name,scripts/name)
lua=LuaRuntime(unpack_returned_tuples=True);lua.globals().directory=str(scripts)+'/'
lua.execute(r'''
logs={};log=function(s) logs[#logs+1]=s end
local serial=10
function widget(name)
 serial=serial+1
 return {address=serial,name=name,visibility=3,opacity=0.35,IsValid=function() return true end,GetAddress=function(self) return self.address end,GetVisibility=function(self) return self.visibility end,SetVisibility=function(self,v) self.visibility=v end,GetRenderOpacity=function(self) return self.opacity end,SetRenderOpacity=function(self,v) self.opacity=v end,GetFullName=function(self) return self.name end,IsVisible=function() return true end}
end
ui=widget('UI_InGame_ColorSetting_C /World.UI');ui.InHall=true;ui.CustomData={Name='Talon'};ui.FemaleData={Name='ADA'};ui.PubicHairVisible=false;ui.FingerNailCustom=false;ui.ToeNailCustom=false;ui.TattooVisible=false
local keys={'Button_PubicHairVisible','Button_PubicHairVisibleTips','Button_PubicHairColor','Button_PubicHairColorTips','WBP_RefreshPubicHair','Overlay_PubicHairVisible','Overlay_PubicHair','Button_HairColor','Button_HairColorTips','Button_NailColorCustom','Button_NailColorCustomTips','Button_NailColor','Button_TattooVisible','Button_TattooColor'}
for _,key in ipairs(keys) do ui[key]=widget(key) end
ui.WG_Selecter_PubicHair=widget('selector');ui.WG_Selecter_PubicHair.IsLock=true;ui.WG_Selecter_PubicHair.UnlockLevel=4;ui.WG_Selecter_PubicHair.CanvasPanel_1=widget('canvas');ui.WG_Selecter_PubicHair.Button_Tips=widget('tips')
ui.WG_Slider_BreastSize=widget('slider');ui.WG_Slider_BreastSize.IsLock=true;ui.WG_Slider_BreastSize.Overlay_2=widget('overlay');ui.WG_Slider_BreastSize.visibility=1
ui.WG_Selecter_TattooStyle=widget('tattoo_selector');ui.WG_Selecter_TattooStyle.IsLock=true;ui.WG_Selecter_TattooStyle.MaxIndex=2
FindAllOf=function(class) return {ui} end
controller=dofile(directory..'customization.lua').open(log)
controller.tick(false);assert(ui.Button_PubicHairVisible.visibility==3 and ui.WG_Selecter_PubicHair.IsLock)
controller.tick(true)
assert(ui.Button_PubicHairVisible.visibility==0 and ui.Button_PubicHairVisibleTips.visibility==2 and ui.Button_PubicHairColor.visibility==3)
assert(ui.WG_Selecter_PubicHair.IsLock==false and ui.WG_Selecter_PubicHair.UnlockLevel==0 and ui.WG_Selecter_PubicHair.CanvasPanel_1.visibility==0)
assert(ui.WG_Slider_BreastSize.visibility==1 and not ui.WG_Slider_BreastSize.IsLock)
assert(ui.WG_Selecter_TattooStyle.MaxIndex==2)
ui.PubicHairVisible=true;ui.FingerNailCustom=true;controller.tick(true)
assert(ui.Button_PubicHairColor.visibility==0 and ui.WBP_RefreshPubicHair.visibility==0 and ui.Overlay_PubicHair.opacity==1 and ui.Button_NailColor.visibility==0)
ui.PubicHairVisible=false;controller.tick(true);assert(ui.Button_PubicHairColor.visibility==3 and ui.Overlay_PubicHair.opacity==0.35)
controller.tick(false);assert(ui.Button_PubicHairVisible.visibility==3 and ui.WG_Selecter_PubicHair.IsLock and ui.WG_Selecter_PubicHair.UnlockLevel==4)
ui.CustomData.Name='unknown';controller.tick(true);assert(ui.Button_PubicHairVisible.visibility==3)
ui.InHall=false;controller.tick(true);assert(ui.Button_PubicHairVisible.visibility==0)
controller.tick(false);ui.InHall=true;ui.CustomData.Name='Talon'
''')
checks=['no UI changes before verified isolation; local pubic and affinity controls open afterwards','pubic off/on retains normal color-widget behavior and nail custom-mode dependency','role-specific slider visibility and existing tattoo counts remain unchanged','loss of isolation restores local widget states; unknown roles do not open controls','lobby CustomData and room FemaleData are scoped to the selected role']
lua.execute(r'''
controller.tick(false)
ui.CustomData.Name='';ui.FemaleData.Name='';ui.PubicHairVisible=false
local world=widget('world');local other_world=widget('other world')
ui.GetWorld=function() return world end
local manager=widget('original settings manager')
local owner=widget('owner');owner.UI_InGame_ColorSetting=ui
manager.WidgetCharacter=owner;manager.NewWidget=owner
local kind='A_PreviewCharacterManager'
manager.GetClass=function() return {IsValid=function() return true end,GetFName=function() return kind end} end
manager.GetWorld=function() return world end
local bindings={{Object=manager,FunctionName='OnCustomChange'}}
ui.OnSliderChange={GetBindings=function() return bindings end}
ui.InHall=true;controller.tick(true)
assert(ui.Button_PubicHairVisible.visibility==0 and not ui.WG_Selecter_PubicHair.IsLock)
ui.PubicHairVisible=true;controller.tick(true);assert(ui.Button_PubicHairColor.visibility==0)
controller.tick(false);assert(ui.WG_Selecter_PubicHair.IsLock and ui.Button_PubicHairVisible.visibility==3)
owner.UI_InGame_ColorSetting=widget('wrong UI');controller.tick(true);assert(ui.WG_Selecter_PubicHair.IsLock)
owner.UI_InGame_ColorSetting=ui;manager.GetWorld=function() return other_world end
controller.tick(true);assert(ui.WG_Selecter_PubicHair.IsLock)
manager.GetWorld=function() return world end;kind='UnrelatedManager'
controller.tick(true);assert(ui.WG_Selecter_PubicHair.IsLock)
kind='A_CustomManager';ui.InHall=false;controller.tick(true)
assert(ui.Button_PubicHairVisible.visibility==0 and not ui.WG_Selecter_PubicHair.IsLock)
controller.tick(false);bindings[2]={Object=manager,FunctionName='UnrelatedCallback'}
controller.tick(true);assert(ui.WG_Selecter_PubicHair.IsLock)
bindings[2]=nil;ui.OnSliderChange=nil;ui.InHall=true;ui.CustomData.Name='Talon'
controller.tick(false)
''')
checks.append('unreadable role names recover only through the exact original lobby/room settings owner; foreign UI/world/class/subscriber is rejected; isolation loss restores locks')
lua.execute(r'''
local post;local tasks={};local hook_count=0;local event_ready=true;local constructed=0
RegisterHook=function(path,pre,callback)
 assert(path=='/Script/UMG.Widget:ForceLayoutPrepass');post=callback;hook_count=hook_count+1;return 11,12
end
ExecuteInGameThread=function(callback) tasks[#tasks+1]=callback end
ExecuteWithDelay=function(milliseconds,callback) assert(milliseconds==1);callback() end
local function fn_name(value) return {ToString=function() return value end} end
local function delegate()
 local bindings={}
 return {GetBindings=function() return bindings end,
 Add=function(_,object,name) bindings[#bindings+1]={Object=object,FunctionName=fn_name(name)} end,
 Broadcast=function()
  for _,entry in ipairs(bindings) do
   if entry.FunctionName:ToString()=='ForceLayoutPrepass' then post({get=function() return entry.Object end})
   else entry.Object[entry.FunctionName:ToString()]() end
  end
 end}
end
ui.EventChangeFemaleCharacter=delegate();ui.EventResetDefault=delegate();ui.EventChangeHiraColor=delegate()
ui.Button_TattooVisible.OnClicked=delegate();ui.Button_PubicHairVisible.OnClicked=delegate()
EInternalObjectFlags={RootSet=1}
StaticFindObject=function(path)
 if path=='/Script/UMG.Button' then local c=widget('native class');c.GetOuter=function() return widget('package') end;return c end
 if path=='/Script/Engine.KismetSystemLibrary:K2_TimerExists' then return setmetatable(widget('prime'),{__call=function() return false end}) end
 if path=='/Script/UMG.Widget:ForceLayoutPrepass' or path=='/Script/Engine.Default__KismetSystemLibrary' then return widget(path) end
end
StaticConstructObject=function() constructed=constructed+1;local o=widget('native receiver');o.HasAnyInternalFlags=function() return true end;return o end
dofile(directory..'events.lua').prepare(log)
ui.WG_Selecter_TattooStyle.CanvasPanel_1=widget('tattoo content')
local content=ui.WG_Selecter_TattooStyle.CanvasPanel_1
ui.OriginalClick=function()
 ui.EventChangeFemaleCharacter:Broadcast()
 ui.WG_Selecter_TattooStyle.IsLock=true
 ui.Button_TattooVisible.visibility=3;ui.Button_PubicHairVisible.visibility=3;content.visibility=3
end
ui.Button_TattooVisible.OnClicked:Add(ui,'OriginalClick')
ui.Button_PubicHairVisible.OnClicked:Add(ui,'OriginalClick')
local refresh=dofile(directory..'customization.lua').open(log,nil,function() return event_ready end)
refresh.tick(true);assert(hook_count==1 and constructed==1 and #tasks==0 and ui.OnSliderChange==nil)
-- Original AS setters change fields directly: no SetVisibility hook is fired.
ui.Button_TattooVisible.OnClicked:Broadcast()
assert(#tasks==1,'original button and character event must coalesce')
table.remove(tasks,1)()
assert(ui.Button_TattooVisible.visibility==0 and ui.Button_PubicHairVisible.visibility==0 and not ui.WG_Selecter_TattooStyle.IsLock and content.visibility==0 and #tasks==0)
post({get=function() return widget('unrelated widget') end});assert(#tasks==0)
for _=1,20 do refresh.tick(true) end;assert(hook_count==1 and constructed==1 and #tasks==0)
ui.CustomData.Name='ADA';ui.Button_PubicHairVisible.OnClicked:Broadcast();table.remove(tasks,1)()
assert(ui.Button_PubicHairVisible.visibility==0 and not ui.WG_Selecter_TattooStyle.IsLock)
ui.Button_TattooVisible.OnClicked:Broadcast();event_ready=false;table.remove(tasks,1)()
assert(ui.Button_TattooVisible.visibility==3 and #tasks==0)
ui.CustomData.Name='Talon';RegisterHook=nil;ExecuteInGameThread=nil;ExecuteWithDelay=nil;StaticFindObject=nil;StaticConstructObject=nil
''')
checks.append('original button/character events repair hair/tattoo after original relock without setter hooks; fresh ADA identity; one receiver; no idle work; isolation failure restores controls')
lua.execute(r'''
local json=dofile(directory..'json.lua')
mode='ready';fakepid=123;calls=0
package.loadlib=function(path,export)
 return function()
  local f=assert(io.open(directory..'appearance-request.txt','rb'));local nonce=f:read('*a');f:close();calls=calls+1
  local status={schema=1,version='0.2.0-startup-recovery-candidate',nonce=nonce,pid=fakepid,process_created='12345',ready=mode~='disabled',exe_sha256='290760a7b8c57d4a841fb3484f3159aec8f3164cb9a797e185c60f851b51f57d',error='fixture',blocked_writes=0,local_reads=0,local_saves=0,capture_errors=0}
  if mode=='pending' then status.ready=false;status.retryable=true;status.error='appearance_hook_batch_rolled_back_retry_pending';status.install_attempts=1;status.install_phase='create';status.install_index=1;status.install_status=9 end
  if mode=='stale' then status.nonce='stale' end
  if mode=='wrong_hash' then status.exe_sha256='bad' end
  local out=assert(io.open(directory..'appearance-response.json','wb'));out:write(json.encode(status));out:close()
 end
end
module=dofile(directory..'appearance.lua').open(directory,json,log);module.tick(true);assert(module.ready() and ui.Button_PubicHairVisible.visibility==0)
mode='stale';module.tick(true);assert(not module.ready() and ui.Button_PubicHairVisible.visibility==3)
mode='ready';module.tick(true);assert(module.ready() and ui.Button_PubicHairVisible.visibility==0)
fakepid=124;module.tick(true);assert(not module.ready() and ui.Button_PubicHairVisible.visibility==3)
fakepid=123;mode='wrong_hash';module.tick(true);assert(not module.ready() and ui.Button_PubicHairVisible.visibility==3)
mode='disabled';module.tick(true);assert(not module.ready() and ui.Button_PubicHairVisible.visibility==3)
mode='pending';module=dofile(directory..'appearance.lua').open(directory,json,log);module.tick(true)
assert(not module.ready() and ui.Button_PubicHairVisible.visibility==3)
mode='ready';module.tick(true);assert(module.ready() and ui.Button_PubicHairVisible.visibility==0)
mode='stale';module.tick(true);assert(not module.ready() and ui.Button_PubicHairVisible.visibility==3)

''')
checks.append('actual helper handshake rejects stale nonce, changed process, wrong executable and disabled guard before UI unlock')
checks.append('pending startup leaves real UI locked, then recovered verified probe opens it; later stale status restores controls')
for file in (ROOT/'fd_clothing_guard/Scripts').glob('*.lua'):lua.execute('assert(load(...))',file.read_text(encoding='utf-8'))
checks.append('all distribution Lua modules parse')
(ROOT/'customization-verification.json').write_text(json.dumps({'passed':True,'checks':checks,'runtime_verified':False,'scope':'actual Lua modules with private UI/native-response fixtures'},indent=2)+'\n')
print('Passed',len(checks),'Lua customization/interface checks')
