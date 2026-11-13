"""Focused real-Lua checks for local automatic-mode UI, with simulated reflection."""
from pathlib import Path
from lupa import LuaRuntime

root=Path(__file__).resolve().parent
lua=LuaRuntime(unpack_returned_tuples=True)
lua.globals().directory=str(root/'fd_clothing_guard/Scripts')+'/'
lua.execute(r'''
local serial=0
function object(name)
 serial=serial+1
 return {address=serial,name=name,alive=true,
 IsValid=function(self) return self.alive end,GetAddress=function(self) return self.address end,
 GetFullName=function(self) return self.name end,GetFName=function(self) return self.name end}
end
world=object('World /Game/Room');other_world=object('World /Game/Other')
checkbox=object('checkboxMain');checkbox.enabled=false;checkbox.checked=false
checkbox.GetIsEnabled=function(self) return self.enabled end
checkbox.SetIsEnabled=function(self,on) self.enabled=on end
toggle=object('toggleMode');toggle.IsLock=true;toggle.checkboxMain=checkbox
ui=object('UI_MenuH_C /Game/Room.UI');ui.toggleMode=toggle;ui.visible=true
ui.GetWorld=function() return world end;ui.IsVisible=function(self) return self.visible end
performer=object('A_HPerformer /Game/Room.Local');performer.IsMyHPerformer=true
performer.GetWorld=function() return world end
controller=object('A_ClientHController /Game/Room.Local');controller.MyHPerformer=performer
controller.HWidgetNew=ui;controller.AutoMode=false;controller.GetWorld=function() return world end
lookups=0;ui_calls=0;lock_calls=0;signature_ok=true;ready=true;logs={}
function fn(name,param,callback)
 local f=object(name)
 f.ForEachProperty=function(_,visit)
  local p=object(signature_ok and param or 'UnexpectedParameter')
  p.GetClass=function() return object('BoolProperty') end
  visit(p)
 end
 return setmetatable(f,{__call=callback})
end
enable=fn('SetAutoModeButtonEnable','IsEnable',function(_,target,on)
 assert(target==ui and on==true);ui_calls=ui_calls+1
 checkbox.enabled=true;toggle.IsLock=false
end)
unlock=fn('SetUnlock','In_IsLock',function(_,target,lock)
 assert(target==toggle);lock_calls=lock_calls+1;toggle.IsLock=lock
end)
StaticFindObject=function(path)
 if path=='/Script/Angelscript.U_UI_MenuH:SetAutoModeButtonEnable' then return enable end
 if path=='/Script/Angelscript.U_UISimpleToggle:SetUnlock' then return unlock end
end
local controllers={controller}
FindAllOf=function(kind)
 lookups=lookups+1
 if kind=='A_ClientHController' then return controllers end
 if kind=='U_UI_MenuH' or kind=='U_VR_UI_MenuH' then return {ui} end
 return {}
end
GetRoleFavor=function() error('automatic-mode UI must not read or spoof favor') end
TouchRole=function() error('touch is outside this change') end
RegisterHook=function() error('no automatic-mode polling or global setter hooks') end
local function open()
 return dofile(directory..'auto_mode.lua').open(directory,function(s) logs[#logs+1]=s end,
  function() return ready end,dofile(directory..'object_cache.lua').open(false,false))
end
module=open();module.tick()
assert(ui_calls==1 and not toggle.IsLock and checkbox.enabled and not checkbox.checked and not controller.AutoMode)
local searches=lookups
for _=1,100 do module.tick() end
assert(ui_calls==1 and lookups==searches,'stable menu must use cached objects and avoid repeated setters')
-- Original character/experiment refresh may relock the same controls.
checkbox.enabled=false;toggle.IsLock=true;module.tick();assert(ui_calls==2 and checkbox.enabled and not toggle.IsLock)
-- The original user event remains the action that changes AutoMode.
local function original_user_toggle(on) checkbox.checked=on;controller.AutoMode=on end
original_user_toggle(true);module.tick();assert(controller.AutoMode and checkbox.checked and ui_calls==2)
ready=false;module.tick();assert(toggle.IsLock and not checkbox.enabled and controller.AutoMode and checkbox.checked)
-- Foreign or ambiguous controller ownership never opens controls.
ready=true;performer.IsMyHPerformer=false;module.tick();assert(ui_calls==2)
performer.IsMyHPerformer=true;performer.GetWorld=function() return other_world end
module.tick();assert(ui_calls==2)
performer.GetWorld=function() return world end
ui.visible=false;module.tick();assert(ui_calls==2)
ui.visible=true
local duplicate=object('A_ClientHController duplicate');duplicate.MyHPerformer=performer
duplicate.HWidgetNew=ui;duplicate.GetWorld=function() return world end
controllers={controller,duplicate};module.invalidate();module.tick();assert(ui_calls==2)
controllers={controller};module.invalidate();module.tick();assert(ui_calls==3)
ready=false;module.tick();ready=true
-- A changed reflection signature must fail closed, using a fresh controller cache.
signature_ok=false;module=open();module.tick();assert(ui_calls==3 and toggle.IsLock and not checkbox.enabled)
signature_ok=true;module.tick();assert(ui_calls==4 and checkbox.enabled and not toggle.IsLock)
''')
print('Passed local auto-mode UI checks: ownership, original switch, relock, stable cache, guard failure, signature; real game effect pending')
