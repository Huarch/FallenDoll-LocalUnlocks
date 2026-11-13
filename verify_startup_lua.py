from pathlib import Path
import json,tempfile
from lupa import LuaRuntime
ROOT=Path(__file__).resolve().parent
checks=[]
for recover,pose_ready,appearance_ready in ((True,True,True),(True,False,True),(True,True,False),(False,True,True)):
 with tempfile.TemporaryDirectory(prefix='fd-startup-') as temporary:
  folder=Path(temporary);lua=LuaRuntime(unpack_returned_tuples=True)
  lua.globals().fd_folder=str(folder)+'/'
  lua.globals().fd_recover=recover
  lua.globals().fd_pose_ready=pose_ready
  lua.globals().fd_appearance_ready=appearance_ready
  messages=[];lua.globals().print=lambda message:messages.append(message)
  for name in ('json.lua','notifications.lua'):
   (folder/name).write_bytes((ROOT/'fd_clothing_guard/Scripts'/name).read_bytes())
  lua.execute(r'''
    notification_ready_ticks=0;notification_opened=0
    callbacks={};opened=0;pose_opened=0;appearance_opened=0;appearance_ticked=0;ticked=0;probed=0
    LoopAsync=function(delay,callback) callbacks[#callbacks+1]={delay=delay,callback=callback} end
    ExecuteInGameThread=function(callback) callback() end
    local actual_dofile=dofile
    dofile=function(path)
      if path:match('notifications.lua$') then return {open=function()
        notification_opened=notification_opened+1
        return {tick=function(ready) if ready then notification_ready_ticks=notification_ready_ticks+1 end end}
      end} end
      if path:match('wardrobe.lua$') then return {open=function()
        assert(probed>=3 and fd_recover);opened=opened+1
        return {tick=function() ticked=ticked+1 end}
      end} end
      if path:match('poses.lua$') then return {open=function()
        pose_opened=pose_opened+1;return {tick=function() end,ready=function() return fd_pose_ready end}
      end} end
      if path:match('appearance.lua$') then return {open=function()
        assert(probed>=3 and fd_recover);appearance_opened=appearance_opened+1;return {tick=function() appearance_ticked=appearance_ticked+1 end,ready=function() return fd_appearance_ready end}
      end} end
      return actual_dofile(path)
    end
    local json=actual_dofile(fd_folder..'json.lua')
    local function native(probe)
      if probe then probed=probed+1 end
      local f=assert(io.open(fd_folder..'guard-request.txt','rb'));local nonce=f:read('*a');f:close()
      local ready=fd_recover and probed>=3
      local retryable=not ready and probed<8
      local status={schema=1,version='0.5.1-near-memory-candidate',nonce=nonce,pid=9001,process_created='123456',ready=ready,
        retryable=retryable,mode='block_all_clothing_calls',error=ready and '' or (retryable and 'hook_batch_rolled_back_retry_pending' or 'hook_batch_rolled_back_terminal'),
        exe_sha256='290760a7b8c57d4a841fb3484f3159aec8f3164cb9a797e185c60f851b51f57d',
        blocked={ClothesEquip=0,ClothesModifyColor=0,ClothesSavePreset=0,ClothesEquipPreset=0}}
      f=assert(io.open(fd_folder..'guard-response.json','wb'));f:write(json.encode(status));f:close()
    end
    package.loadlib=function(path,symbol)
      if symbol=='luaopen_fd_clothing_guard' then return function() native(false) end end
      if symbol=='fd_clothing_guard_probe' then return function() native(true) end end
      error('unexpected native loading')
    end
  ''')
  lua.execute((ROOT/'fd_clothing_guard/Scripts/main.lua').read_text(encoding='utf-8'),name='@'+str(folder/'main.lua'))
  assert lua.globals().opened==lua.globals().pose_opened==lua.globals().appearance_opened==0
  assert len(lua.globals().callbacks)==2
  assert lua.globals().callbacks[1]['delay']==1000 and lua.globals().callbacks[2]['delay']==10000
  startup=lua.globals().callbacks[1]['callback']
  steady=lua.globals().callbacks[2]['callback']
  stopped=False
  for i in range(10):
   stopped=bool(startup())
   if stopped:break
  assert stopped and lua.globals().probed==(3 if recover else 8)
  for i in range(2):steady()
  if recover:
   assert lua.globals().opened==lua.globals().pose_opened==lua.globals().appearance_opened==1 and lua.globals().ticked>0 and lua.globals().appearance_ticked>0
   assert (lua.globals().notification_ready_ticks>0)==(pose_ready and appearance_ready)
   assert lua.globals().notification_opened==1
   checks.append(f'bounded startup recovery initializes local modules once and stops; startup notification gated by pose_ready={pose_ready}, appearance_ready={appearance_ready}')
  else:
   assert lua.globals().opened==lua.globals().pose_opened==lua.globals().appearance_opened==lua.globals().appearance_ticked==lua.globals().ticked==0
   assert lua.globals().notification_ready_ticks==0
   checks.append('terminal startup isolation failure stops the fast retry and keeps all local mutations disabled')
result={'passed':True,'checks':checks,'native_status_simulated':True,'game_used':False}
(ROOT/'startup-lua-verification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print('Passed',len(checks),'actual Lua startup flow checks')
