"""Actual Lua modules with private UI/status fixtures; no game interaction."""
from pathlib import Path
import json,shutil
from lupa import LuaRuntime
ROOT=Path(__file__).resolve().parent
scripts=ROOT/'_build/customization-fixture/Scripts';scripts.mkdir(parents=True,exist_ok=True)
for name in ('json.lua','customization.lua','appearance.lua','object_cache.lua','tattoos.lua'):shutil.copy2(ROOT/'fd_clothing_guard/Scripts'/name,scripts/name)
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
assert(ui.Button_PubicHairVisible.visibility==0 and ui.Button_PubicHairVisibleTips.visibility==3 and ui.Button_PubicHairColor.visibility==3)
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
