"""Real Lua selector, simulated native delegates/UMG; never operates the game."""
from pathlib import Path
import json
from lupa import LuaRuntime

ROOT=Path(__file__).resolve().parent
lua=LuaRuntime(unpack_returned_tuples=True)
lua.globals().fd_module=str(ROOT/'fd_clothing_guard/Scripts/tattoos.lua')
lua.globals().fd_customization=str(ROOT/'fd_clothing_guard/Scripts/customization.lua')
lua.execute(r'''
logs={};changes={};native_calls={};hooks={};roots={};writes=0;allocations=0
ready=true;enum_reads=0;favor_reads=0;favor_writes=0;serial=100;visible=true
FText=function(value) return {ToString=function() return value end,value=value} end
FName=function(value) return {ToString=function() return value end,value=value} end
local name=function(value) return {ToString=function() return value end} end
function object(class,label)
 serial=serial+1
 local o={address=serial,alive=true,class=class,label=label}
 o.IsValid=function(self) return self.alive end
 o.GetAddress=function(self) return self.address end
 o.GetFullName=function(self) return self.class..' '..self.label end
 o.GetFName=function(self) return name(self.label:match('([^%.:/]+)$') or self.label) end
 o.GetSuperStruct=function() return nil end
 o.GetWorld=function() return world end
 o.IsVisible=function() return visible end
 o.GetClass=function(self) return object('Class','/Script/Angelscript.'..self.class) end
 return o
end
world=object('World','/Game/Test.Test')
translation_calls=0;translation_searches=0
translations={
 [0]={Alet='Alet',Erika='Erika',Anya='Anya',CELIA='Celia',Elizabeth='Elizabeth',Juzi='Juzi',Talon='Talon',Galatea='Galatea',YanShi='YanShi',ADA='ADA'},
 [1]={Alet='阿莱特',Erika='艾丽卡',Anya='安雅',CELIA='西莉亚',Elizabeth='伊丽莎白',Juzi='橘子',Talon='塔隆',Galatea='伽拉忒亚',YanShi='偃师',ADA='艾达'},
 [2]={Alet='アレット',Erika='エリカ',Anya='アーニャ',CELIA='セリア',Elizabeth='エリザベス',Juzi='ジュズ',Talon='タロン',Galatea='ガラテア',YanShi='ヤンシ',ADA='エイダ'}
}
function translation_system(label)
 local system=object('U_BP_TranslationSystem',label);system.Language=0
 system.GetOuter=function() return world end
 local fn=object('Function','/Script/Angelscript.U_BP_TranslationSystem:FindTheMatchSubStr')
 fn.ForEachProperty=function(_,callback)
  for _,spec in ipairs({{'Key','NameProperty'},{'MatchStr','StrProperty'},{'ReturnValue','BoolProperty'}}) do
   local prop=object(spec[2],spec[1]);prop.GetClass=function() return object('FieldClass',spec[2]) end;callback(prop)
  end
 end
 setmetatable(fn,{__call=function(_,self,key,out)
  assert(self==system and type(out)=='table');translation_calls=translation_calls+1
  out.MatchStr=FText((translations[self.Language] or {})[key:ToString()] or '')
  return false -- Valid text with false is the current signed script behavior.
 end})
 system.FindTheMatchSubStr=fn;return system
end
translator=translation_system('/Engine/Transient.Translation')
FindAllOf=function(class)
 if class=='U_BP_TranslationSystem' then translation_searches=translation_searches+1;return {translator} end
 return {}
end
function delegate()
 local entries={}
 local d={}
 d.GetBindings=function() return entries end
 d.Add=function(_,o,f)
  if o.class=='Button' then assert(o.primed,'weak serial must be primed before Add') end
  for _,e in ipairs(entries) do if e.Object==o and e.FunctionName:ToString()==f then return end end
  entries[#entries+1]={Object=o,FunctionName=name(f)};writes=writes+1
 end
 d.Remove=function(_,o,f)
  f=type(f)=='string' and f or f:ToString()
  for i=#entries,1,-1 do if entries[i].Object==o and entries[i].FunctionName:ToString()==f then table.remove(entries,i);writes=writes+1 end end
 end
 d.Clear=function() error('must not clear unrelated bindings') end
 d.Broadcast=function(_,...)
  local copy={table.unpack(entries)}
  for _,e in ipairs(copy) do
   local o,f=e.Object,e.FunctionName:ToString()
   if f=='ForceLayoutPrepass' then
    for _,hook in ipairs(hooks) do hook.pre({get=function() return o end});hook.post({get=function() return o end}) end
   else assert(o[f],f)(o,...) end
  end
 end
 return d
end
function button(label)
 local o=object('Button',label);o.enabled=false;o.OnClicked=delegate()
 o.GetIsEnabled=function(self) return self.enabled end
 o.SetIsEnabled=function(self,value) writes=writes+1;self.enabled=value end
 return o
end
function textblock(label)
 local o=object('TextBlock',label);o.value='LOCKED'
 o.GetText=function(self) return FText(self.value) end
 o.SetText=function(self,value) writes=writes+1;self.value=value:ToString() end
 return o
end
styles={'Alet','Erika','Anya','Celia','Elizabeth','Juzi','Talon','Galatea','YanShi','ADA'}
enum=object('Enum','/Script/Paralogue.E_EnumAvatarCharacter')
enum.GetNameByValue=function(_,id)
 enum_reads=enum_reads+1
 if broken_enum and id==9 then return name('None') end
 return name('E_EnumAvatarCharacter::'..styles[id+1])
end
class=object('Class','/Script/UMG.Button');class.GetOuter=function() return package_object end
package_object=object('Package','/Script/UMG')
class.IsValid=function() return true end
library=object('KismetSystemLibrary','/Script/Engine.Default__KismetSystemLibrary')
native_function=object('Function','/Script/UMG.Widget:ForceLayoutPrepass')
prime=setmetatable(object('Function','/Script/Engine.KismetSystemLibrary:K2_TimerExists'),{
 __call=function(_,lib,bridge,fn) assert(lib==library and fn=='ForceLayoutPrepass');bridge.primed=true;return false end})
StaticFindObject=function(path)
 if path=='/Script/Paralogue.E_EnumAvatarCharacter' then return missing_enum and nil or enum end
 if path=='/Script/UMG.Button' then return class end
 if path=='/Script/UMG.Widget:ForceLayoutPrepass' then return native_function end
 if path=='/Script/Engine.Default__KismetSystemLibrary' then return library end
 if path=='/Script/Engine.KismetSystemLibrary:K2_TimerExists' then return prime end
 error('unexpected reflection query '..path)
end
EInternalObjectFlags={RootSet=0x40000000}
StaticConstructObject=function(c,outer,n,flags,internal)
 assert(c==class and outer==package_object and n==0 and flags==0 and internal==EInternalObjectFlags.RootSet)
 local o=object('Button','/Engine/Transient.TattooBridge');allocations=allocations+1;roots[#roots+1]=o
 o.HasAnyInternalFlags=function(_,value) return value==internal end
 return o
end
RegisterHook=function(path,pre,post)
 assert(path=='/Script/UMG.Widget:ForceLayoutPrepass','internal AS hooks are forbidden')
 hooks[#hooks+1]={pre=pre,post=post};return #hooks*2-1,#hooks*2
end
function fixture(hall)
 local ui=object('U_UI_InGame_ColorSetting','/Engine/Transient.Settings')
 ui.InHall=hall;ui.CustomData={Name='Talon',TatooStyle=0};ui.FemaleData={Name='ADA',TatooStyle=0}
 ui.GetOuter=function() return world end
 ui.WG_Selecter_TattooVisible=object('U_WG_Slider_Costume','/Engine/Transient.TattooVisible')
 local s=object('U_WG_Slider_Costume','/Engine/Transient.TattooStyle')
 s.CurrentIndex=0;s.MaxIndex=0;s.IsNone=true;s.IsEnabledChange=false;s.IsLock=true
 s.TextBlock_Value=textblock('/Engine/Transient.Value')
 s.TextValueArray={Num=function() return 1 end}
 ui.WG_Selecter_TattooStyle=s
 for _,pair in ipairs({{'Button_Left','OnButtonLeftClicked'},{'Button_Right','OnButtonRightClicked'},
    {'VR_Button_Left','OnVRButtonLeftClicked'},{'VR_Button_Right','OnVRButtonRightClicked'}}) do
  s[pair[1]]=button('/Engine/Transient.'..pair[1])
  s[pair[2]]=function() native_calls[#native_calls+1]=pair[2] end
  s[pair[1]].OnClicked:Add(s,pair[2])
 end
 local manager=object(hall and 'A_PreviewCharacterManager' or 'A_CustomManager','/Engine/Transient.Manager')
 manager.CharacterUIIsOpened=true;manager.IsActived=true;manager.ColorSettingUI=ui;manager.UIColorSetting=ui
 manager.WidgetCharacter=object('U_MenuCharacter','/Engine/Transient.HallMenu');manager.WidgetCharacter.UI_InGame_ColorSetting=ui
 manager.NewWidget=object('U_UI_InGameCustom','/Engine/Transient.RoomMenu');manager.NewWidget.UI_InGame_ColorSetting=ui
 manager.Character=object('A_CharacterFemale','/Engine/Transient.Female')
 manager.Character.CachedSuitCom=object('U_AC_Suit','/Engine/Transient.Suit')
 manager.Character.CachedSuitCom.Data=ui.CustomData;manager.CurrentSelectFemaleData=ui.FemaleData
 local change=object('Function','/Script/Angelscript.'..manager.class..':OnCustomChange')
 change.ForEachProperty=function(_,callback)
  for _,spec in ipairs({{hall and 'In_Type' or 'Type','ByteProperty'},{hall and 'In_Value' or 'Value','DoubleProperty'}}) do
   local prop=object(spec[2],spec[1]);prop.GetClass=function() return object('FieldClass',spec[2]) end
   callback(prop)
  end
 end
 manager.OnCustomChange=setmetatable(change,{__call=function(_,_,kind,id)
  assert(kind==18 and id>=0 and id<=9 and id==math.floor(id))
  changes[#changes+1]={kind=kind,id=id,role=(hall and ui.CustomData or ui.FemaleData).Name}
  (hall and ui.CustomData or ui.FemaleData).TatooStyle=id
 end})
 ui.OnSliderChange=delegate();ui.OnSliderChange:Add(manager,'OnCustomChange')
 return ui,s,manager
end
function open()
 return dofile(fd_module).open(function(message) logs[#logs+1]=message end,function() return ready end)
end
ui,selector,manager=fixture(true);controller=open()
function apply() return controller.apply(ui,ui.InHall and ui.CustomData or ui.FemaleData,(ui.InHall and ui.CustomData or ui.FemaleData).Name) end
function click(field) selector[field].OnClicked:Broadcast() end
''')
checks=[]
# The final assertions below are filled against the production adapter contract.
lua.execute('assert(apply(),table.concat(logs," ; "));assert(selector.MaxIndex==9 and selector.CurrentIndex==0 and selector.TextBlock_Value.value=="Alet");assert(not selector.IsNone and selector.IsEnabledChange)')
checks.append('complete runtime enum supplies ten real style IDs; selector display matches index and enable state')
lua.execute('''
click('Button_Right');assert(changes[#changes].id==1 and selector.CurrentIndex==1)
click('Button_Left');assert(changes[#changes].id==0)
click('VR_Button_Left');assert(changes[#changes].id==9 and selector.CurrentIndex==9)
click('VR_Button_Right');assert(changes[#changes].id==0 and #native_calls==0)
assert(favor_reads==0 and favor_writes==0)
''')
checks.append('Desktop and VR buttons wrap full catalogue and broadcast original type18 with real ID; old filtered handlers never run')
lua.execute('''
local before=writes;local count=allocations;local reads=enum_reads
for i=1,100 do assert(apply()) end
assert(writes==before and allocations==count and enum_reads==reads)
''')
checks.append('unchanged UI makes no repeated native setters, bindings or enum reads')
lua.execute('''
ui.CustomData.TatooStyle=7;selector.CurrentIndex=0;selector.MaxIndex=0;selector.TextBlock_Value.value='Alet'
selector.Button_Right.OnClicked:Add(selector,'OnButtonRightClicked')
assert(apply());assert(selector.CurrentIndex==7 and selector.TextBlock_Value.value=='Galatea')
click('Button_Right');assert(changes[#changes].id==8 and #native_calls==0)
''')
checks.append('cloud/local restore and original selector rebuild map actual style ID and remove only restored own handlers')
lua.execute('''
local foreign=object('OtherWidget','/Engine/Transient.Other');foreign.Click=function() foreign.called=(foreign.called or 0)+1 end
selector.Button_Right.OnClicked:Add(foreign,'Click');assert(apply());click('Button_Right');assert(foreign.called==1)
local before=#changes;ready=false;click('Button_Left');assert(#changes==before)
controller.restore();assert(selector.MaxIndex==0 and selector.IsNone and not selector.IsEnabledChange)
selector.Button_Right.OnClicked:Broadcast();assert(foreign.called==2 and #native_calls==1)
ready=true
''')
checks.append('unrelated bindings survive; fresh isolation failure prevents apply; removed original handlers and selector state restore')
lua.execute('''
controller=open();ui,selector,manager=fixture(false);assert(apply());click('Button_Right');assert(changes[#changes].role=='ADA')
local before=#changes;visible=false;click('Button_Right');assert(#changes==before);visible=true
ui.FemaleData.Name='Talon';ui.FemaleData.TatooStyle=6;assert(apply());assert(selector.CurrentIndex==6)
click('Button_Right');assert(changes[#changes].role=='Talon' and changes[#changes].id==7)
''')
checks.append('room uses FemaleData; hidden controls do nothing; role changes read fresh identity and style')
lua.execute('''
controller.restore();broken_enum=true;controller=open();local before=writes
assert(not apply());assert(writes==before);broken_enum=false
ui.OnSliderChange=delegate();controller=open();assert(not apply())
''')
checks.append('incomplete enum or missing original subscriber leaves selectors and native handlers untouched')
lua.execute('''
controller=open();ui,selector,manager=fixture(true)
local other_world=object('World','/Game/Other.Other')
manager.GetWorld=function() return other_world end
local before=writes;assert(not apply());assert(writes==before)
manager.GetWorld=function() return world end
assert(apply());before=#changes
manager.GetWorld=function() return other_world end
click('Button_Right');assert(#changes==before)
assert(selector.MaxIndex==0 and selector.IsNone)
''')
checks.append('foreign-world managers are rejected before binding and before clicks; original controls restore without applying')
lua.execute('''
controller=open();ui,selector,manager=fixture(true);assert(apply())
local source=selector.Button_Left.OnClicked
local stuck=source:GetBindings()[1].Object
assert(source:GetBindings()[1].FunctionName:ToString()=='ForceLayoutPrepass')
local remove=source.Remove
source.Remove=function(self,o,f)
 if o==stuck then error('simulated bridge detach failure') end
 return remove(self,o,f)
end
controller.restore()
local before=#changes;source:Broadcast();assert(#changes==before)
local allocated=allocations
ui,selector,manager=fixture(true);assert(apply())
for _,field in ipairs({'Button_Left','Button_Right','VR_Button_Left','VR_Button_Right'}) do
 for _,binding in ipairs(selector[field].OnClicked:GetBindings()) do assert(binding.Object~=stuck) end
end
assert(allocations==allocated+1)
click('Button_Right');assert(changes[#changes].id==1)
before=#changes;source:Broadcast();assert(#changes==before)
''')
checks.append('failed bridge detachment leaves an inert rooted object that cannot be reused for a new UI')
lua.execute('''
local allocated=allocations
for i=1,40 do
 ui.alive=false;selector.alive=false
 for _,field in ipairs({'Button_Left','Button_Right','VR_Button_Left','VR_Button_Right'}) do selector[field].alive=false end
 ui,selector,manager=fixture(true);assert(apply())
end
assert(allocations==allocated)
click('Button_Right');assert(changes[#changes].id==1)
''')
checks.append('forty recreated menus reuse detached bridges without new allocations or exhausting the instance limit')
lua.execute('''
controller.restore();ui,selector,manager=fixture(true)
selector.GetVisibility=function() return 0 end
selector.GetRenderOpacity=function() return 1 end
selector.SetVisibility=function() end;selector.SetRenderOpacity=function() end
selector.UnlockLevel=5
local base_find=FindAllOf
FindAllOf=function(class) if class=='U_BP_TranslationSystem' then return base_find(class) end;return {ui} end
local raw=assert(io.tmpfile());assert(type(raw)=='userdata')
local methods=debug.getmetatable(raw).__index;local previous=methods.ToString
methods.ToString=function() error('runtime FString wrapper conversion unavailable') end
local underlying='YanShi';local comparisons=0
ui.CustomData.Name=raw;ui.CustomData.TatooStyle=8
local library=object('KismetStringLibrary','/Script/Engine.Default__KismetStringLibrary')
local compare=object('Function','/Script/Engine.KismetStringLibrary:EqualEqual_StriStri')
compare.ForEachProperty=function(_,callback)
 for _,spec in ipairs({{'A','StrProperty'},{'B','StrProperty'},{'ReturnValue','BoolProperty'}}) do
  local prop=object(spec[2],spec[1]);prop.GetClass=function() return object('FieldClass',spec[2]) end
  callback(prop)
 end
end
setmetatable(compare,{__call=function(_,lib,a,b)
 assert(lib==library and a==raw and type(b)=='string');comparisons=comparisons+1
 return underlying:lower()==b:lower()
end})
local find=StaticFindObject
StaticFindObject=function(path)
 if path=='/Script/Engine.Default__KismetStringLibrary' then return library end
 if path=='/Script/Engine.KismetStringLibrary:EqualEqual_StriStri' then return compare end
 return find(path)
end
local controls=dofile(fd_customization).open(function(s) logs[#logs+1]=s end,nil,function() return ready end)
controls.tick(true);assert(selector.MaxIndex==9 and selector.CurrentIndex==8 and not selector.IsLock)
click('Button_Right');assert(changes[#changes].id==9 and selector.TextBlock_Value.value=='ADA')
local count=comparisons
for i=1,100 do controls.tick(true) end
assert(comparisons-count<=500,'steady role checks must use one fresh comparison, not a full catalogue scan')
underlying='ADA';ui.CustomData.TatooStyle=9;controls.tick(true);click('Button_Right');assert(changes[#changes].id==0)
underlying='UnknownRole';local before=#changes;click('Button_Right');assert(#changes==before)
assert(favor_reads==0 and favor_writes==0)
controls.tick(false);methods.ToString=previous;raw:close();StaticFindObject=find
''')
checks.append('actual userdata with failing ToString resolves YanShi and ADA through verified pure native string comparison; full UI selection reaches ID9; unknown roles stop clicks')
lua.execute('''
ui,selector,manager=fixture(true);controller=open()
local find=StaticFindObject;local old_name=enum.GetFullName
enum.GetFullName=function() return 'Enum /Script/Angelscript.E_EnumAvatarCharacter' end
StaticFindObject=function(path)
 if path=='/Script/Paralogue.E_EnumAvatarCharacter' then return nil end
 if path=='/Script/Angelscript.E_EnumAvatarCharacter' then return enum end
 return find(path)
end
assert(apply());assert(selector.MaxIndex==9);controller.restore()
StaticFindObject=function(path)
 if path:find('E_EnumAvatarCharacter',1,true) then return nil end
 return find(path)
end
local all=FindAllOf
FindAllOf=function(class) if class=='Enum' then return {enum} end;return all(class) end
controller=open();assert(apply());assert(selector.MaxIndex==9);controller.restore()
StaticFindObject=find;FindAllOf=all;enum.GetFullName=old_name
''')
checks.append('AngelScript enum package and exact-name discovery both supply the validated full catalogue when the native package path is absent')
lua.execute('''
ui,selector,manager=fixture(true);controller=open();translator.Language=1
for id=0,9 do
 ui.CustomData.TatooStyle=id;assert(apply())
 local key=id==3 and 'CELIA' or styles[id+1]
 assert(selector.CurrentIndex==id and selector.TextBlock_Value.value==translations[1][key])
end
assert(selector.TextBlock_Value.value=='艾达')
local reads,searches,setters=translation_calls,translation_searches,writes
for i=1,100 do assert(apply()) end
assert(translation_calls==reads and translation_searches==searches and writes==setters)
translator.Language=2;assert(apply());assert(selector.CurrentIndex==9 and selector.TextBlock_Value.value=='エイダ')
click('Button_Right');assert(changes[#changes].id==0 and selector.TextBlock_Value.value=='アレット')
translator.Language=0;assert(apply());assert(selector.CurrentIndex==0 and selector.TextBlock_Value.value=='Alet')
''')
checks.append('all ten labels use original translations including CELIA; valid false-return output is accepted; language changes refresh labels without changing style IDs; stable UI makes no lookup/search/setter calls')
lua.execute('''
local previous=translator;previous.alive=false
translator=translation_system('/Engine/Transient.NewTranslation');translator.Language=1
assert(apply());assert(selector.TextBlock_Value.value=='阿莱特')
local before=#changes;ui.CustomData.TatooStyle=9;translator.Language=7
assert(apply());assert(selector.MaxIndex==9 and selector.CurrentIndex==9 and #changes==before)
assert(selector.TextBlock_Value.value=='阿莱特') -- no forced English fallback
translator.Language=1;assert(apply());assert(selector.TextBlock_Value.value=='艾达')
controller.restore();translator.Language=0
''')
checks.append('rebuilt translation subsystem invalidates cached labels; unavailable translation retains the original label and full selector, then recovers without an English override')
result={'passed':True,'checks':checks,'actual_lua':True,'umg_and_delegates_simulated':True,'game_controlled':False,'real_game_tattoo_verified':False}
(ROOT/'tattoo-verification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result,indent=2))
