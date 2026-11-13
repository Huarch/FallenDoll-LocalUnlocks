"""Focused dance-copy rollback and local-owner checks using the actual Lua module."""
from pathlib import Path
from lupa import LuaRuntime

root=Path(__file__).resolve().parent
lua=LuaRuntime(unpack_returned_tuples=True)
lua.globals().module_path=str(root/'fd_clothing_guard/Scripts/dance.lua')
lua.execute('''
function obj(address)
 return {IsValid=function() return true end,GetAddress=function() return address end,
 GetWorld=function() return world end}
end
world=obj(1);manager=obj(2);system=obj(3);actor=obj(4);source=obj(5);component=obj(6)
manager.MyDanceSystem=system;system.Character=actor;system.CurrentRole=10;system.PlayerId=77
local diy={'UpperID','LowerID','ShoeID','Misc1ID','Misc2ID','Misc3ID','Misc4ID','Socks',
 'UnderUpperID','UnderLowerID','Misc5ID','Misc6ID'}
local dress={'UpperState','LowerState','UnderUpperState','UnderLowerState','SocksState',
 'ShoeState','Misc1State','Misc2State','Misc3State','Misc4State','Misc5State','Misc6State'}
function setting(id)
 local row={SuitId=id,RoleId=10,DIYState={},SuitState={},Colors={},ApplyColorToAll=false,
 ApplyGlossinessToAll=false,CustomClothColor=false,CustomData={Name='Anya'},progress=123}
 for _,k in ipairs(diy) do row.DIYState[k]=0 end
 for _,k in ipairs(dress) do row.SuitState[k]=2 end
 return row
end
row=setting(100);remote=setting(200);game_state=obj(7)
game_state.RoomRolesList={{PlayerId=77,Female={row}},{PlayerId=88,Female={remote}}}
component.Character=10;component.InitSuitCompleted=true;component.CurrentSuitID=0
component.DIYState=setting(0).DIYState;component.DIYState.UpperID=1234
component.DataDressState=setting(0).SuitState;component.DataDressState.UpperState=1
component.CurrentSuitColorCustomData={};component.ApplyColorToAll=false
component.ApplyGlossinessToAll=false;component.CustomClothColor=false
calls=0;logs={};guard=true;own_source=true;fail=false
function StaticFindObject(path)
 if path:find('Default__GameplayStatics',1,true) then return obj(8) end
 if path:find(':GetGameState',1,true) then
  return setmetatable(obj(9),{__call=function() return game_state end})
 end
 if path:find(':OnPlayerRolesAdded',1,true) then
  return setmetatable(obj(10),{__call=function(_,target)
   assert(target==system and row.SuitId==0 and row.DIYState.UpperID==1234)
   assert(row.SuitState.UpperState==1 and remote.SuitId==200 and row.progress==123)
   calls=calls+1;if fail then error('initializer failed') end
   system.Character=obj(20+calls)
  end})
 end
end
module=dofile(module_path).open(function(s) logs[#logs+1]=s end,function() return guard end,
 {each=function(rows,fn) for _,r in ipairs(rows) do fn(r) end end},
 function(_,a) assert(a==source);return component end,
 function(m,role) assert(m==manager and role==10);if own_source then return source end end)
function rolled_back()
 assert(row.SuitId==100 and row.DIYState.UpperID==0 and row.SuitState.UpperState==2)
 assert(row.CustomData.Name=='Anya' and row.progress==123 and remote.SuitId==200)
end
module.request(manager);module.tick();rolled_back();assert(calls==1)
for i=1,20 do module.tick() end;assert(calls==1) -- no idle replay
fail=true;module.request(manager);module.tick();rolled_back();assert(calls==2)
module.tick();assert(calls==2) -- failed initializer is parked
fail=false;guard=false;module.request(manager)
for i=1,20 do module.tick() end;assert(calls==2);rolled_back()
guard=true;own_source=false;module.request(manager)
for i=1,20 do module.tick() end;assert(calls==2);rolled_back()
own_source=true;manager.MyDanceSystem=nil;module.request(manager);module.tick();assert(calls==2)
manager.MyDanceSystem=system;module.request(manager);module.reset();module.tick();assert(calls==2)
-- Dye arrays are value snapshots and rolled back after an initializer failure.
component.CurrentSuitColorCustomData={{ApparelPart=3,FullStateMaterialIndex=-1,HalfStateMaterialIndex=-1,
 CustomColorIndex={0},CustomColor={{R=.2,G=.3,B=.4,A=1}},CustomColorRoughness={.6}}}
fail=true;module.request(manager);module.tick();assert(calls==3 and #row.Colors==0);rolled_back()
-- Initialization can complete only on the fifth existing lifecycle wake.
fail=false;component.CurrentSuitColorCustomData={};component.InitSuitCompleted=false
module.request(manager)
for i=1,4 do module.tick() end;assert(calls==3)
component.InitSuitCompleted=true;module.tick();assert(calls==4);rolled_back()
''')
print('PASS: local dance application, rollback on failure, remote isolation, bounded retries, no idle replay, exit cancellation, dye rollback (simulated UE)')
