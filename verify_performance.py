"""Count actual Lua work with isolated mock objects; never operates the game."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import re
import shutil
from lupa import LuaRuntime

ROOT = Path(__file__).resolve().parent
PREVIOUS = ROOT / 'regression/v087'
setup = r'''
mock_time=1790921000;os.time=function() return math.floor(mock_time) end
counts={find=0,roles=0,guard=0,appearance=0,pose=0,visibility=0,opacity=0,overlay_writes=0}
LoopAsync=function(_,callback) poll=function() mock_time=mock_time+0.5;return callback() end end
manager.IsActived=false;manager.CharacterUIIsOpened=false
local role_query=proxy.GetAllRoles
proxy.GetAllRoles=function(...) counts.roles=counts.roles+1;return role_query(...) end
local address=20000
function setting_widget(name)
 address=address+1
 return {name=name,address=address,visibility=3,opacity=0.35,
  IsValid=function(self) return self.alive~=false end,
  GetAddress=function(self) return self.address end,
  GetFullName=function(self) return self.name end,
  GetVisibility=function(self) return self.visibility end,
  GetRenderOpacity=function(self) return self.opacity end,
  SetVisibility=function(self,value) counts.visibility=counts.visibility+1;self.visibility=value end,
  SetRenderOpacity=function(self,value) counts.opacity=counts.opacity+1;self.opacity=value end,
  IsVisible=function(self) return self.visible~=false end}
end
settings=setting_widget('UI_InGame_ColorSetting_C /Engine/Transient.Settings')
settings.InHall=true;settings.CustomData={Name='Talon'}
settings.PubicHairVisible=false;settings.FingerNailCustom=false;settings.ToeNailCustom=false;settings.TattooVisible=false
for _,key in ipairs(widget_keys) do settings[key]=setting_widget(key) end
for _,key in ipairs({'WG_Slider_BreastSize','WG_Selecter_PubicHair','WG_Selecter_TattooStyle'}) do
 local child=settings[key];child.IsLock=true;child.UnlockLevel=4
 child.CanvasPanel_1=setting_widget('Content');child.Button_Tips=setting_widget('Tips')
end
local find=FindAllOf
FindAllOf=function(class)
 counts.find=counts.find+1
 if class=='UI_InGame_ColorSetting_C' or class=='U_UI_InGame_ColorSetting' then return {settings} end
 return find(class)
end
local actual_open=io.open
io.open=function(path,mode)
 if path:match('wardrobe%-overlay.bin$') and mode=='wb' then counts.overlay_writes=counts.overlay_writes+1 end
 return actual_open(path,mode)
end
local json=dofile(directory..'json.lua')
local loadlib=package.loadlib
helper_ready=true;helper_mode='valid'
package.loadlib=function(path,symbol)
 if symbol:find('clothing_guard',1,true) then
  local operation=loadlib(path,symbol)
  return function(...) counts.guard=counts.guard+1;return operation(...) end
 end
 local group=symbol:find('appearance',1,true) and 'appearance' or 'pose'
 return function()
  counts[group]=counts[group]+1
  local f=assert(io.open(directory..group..'-request.txt','rb'));local nonce=f:read('*a');f:close()
  local status={schema=1,pid=777,process_created='123456',nonce=nonce,ready=helper_ready,
    version=group=='appearance' and '0.2.0-startup-recovery-candidate' or '0.4.0-startup-recovery-candidate',
    exe_sha256='290760a7b8c57d4a841fb3484f3159aec8f3164cb9a797e185c60f851b51f57d',
    blocked_writes=0,local_reads=0,local_saves=0,capture_errors=0,catalogue_cards=604,role_catalogue_count=10,local_control_role_id=-1}
  for _,key in ipairs({'owned_reads','client_reads','blocked_research','blocked_virtual_read','role_reads','role_unlock_checks','blocked_premium_rewards','blocked_role_requests','local_role_reads','local_role_notifications','role_set_entries','role_set_forwarded','role_set_unresolved'}) do status[key]=0 end
  if helper_mode=='stale' then status.nonce='old' end
  local out=assert(io.open(directory..group..'-response.json','wb'));out:write(json.encode(status));out:close()
 end
end
function reset_counts() for key in pairs(counts) do counts[key]=0 end end
'''

keys = sorted(set(re.findall(r"'((?:Button_|WBP_|Overlay_|WG_)[A-Za-z0-9_]+)'", (ROOT / 'fd_clothing_guard/Scripts/customization.lua').read_text(encoding='utf-8'))))
samples = {}
checks = []
for source in (PREVIOUS, ROOT):
    version = 'v087' if source == PREVIOUS else 'v088'
    with TemporaryDirectory(prefix='fd-performance-') as folder:
        scripts = Path(folder) / 'Scripts'
        shutil.copytree(source / 'fd_clothing_guard/Scripts', scripts, ignore=shutil.ignore_patterns('*.dll'))
        lua = LuaRuntime(unpack_returned_tuples=True)
        lua.globals().directory = scripts.as_posix() + '/'
        lua.globals().widget_keys = lua.table_from(keys)
        # Identical fixture and clock for both versions.
        lua.execute((ROOT / 'lua-interface-fixture.lua').read_text(encoding='utf-8'))
        lua.execute(setup)
        lua.execute((scripts / 'main.lua').read_text(encoding='utf-8'), name='@' + str(scripts / 'main.lua'))
        lua.execute('ticks(20);assert(settings.Button_PubicHairVisible.visibility==0)')
        for label, visible in [('hidden_settings', False), ('visible_settings', True)]:
            lua.globals().settings.visible = visible
            lua.execute('ticks(20);reset_counts();ticks(100)')
            samples[version + '_' + label] = dict(lua.globals().counts.items())
        assert not any('local wardrobe error' in message for message in lua.globals().logs.values())
        if version == 'v088':
            lua.execute('''
              -- Changed game/widget state is corrected on the next lightweight tick.
              settings.Button_PubicHairVisible.visibility=3;settings.WG_Selecter_PubicHair.IsLock=true
              ticks(1);assert(settings.Button_PubicHairVisible.visibility==0 and not settings.WG_Selecter_PubicHair.IsLock)
              settings.PubicHairVisible=true;ticks(1);assert(settings.Button_PubicHairColor.visibility==0)
              helper_ready=false;ticks(4);assert(settings.Button_PubicHairVisible.visibility==3)
              helper_ready=true;ticks(1);assert(settings.Button_PubicHairVisible.visibility==0)
              helper_mode='stale';ticks(4);assert(settings.Button_PubicHairVisible.visibility==3)
              helper_mode='valid';ticks(1);assert(settings.Button_PubicHairVisible.visibility==0)
              -- Catalog and object caches are invalidated at a real lifecycle boundary.
              reset_counts();map_post();ticks(1);assert(counts.roles==1 and counts.guard>=1)
            ''')
            checks.append('changed UI values and toggle dependencies repaired next tick; failed/stale appearance probe restores originals within four ticks; recovery immediate')
            checks.append('map lifecycle immediately refreshes role/object caches and performs a fresh clothing guard handshake')
            lua.execute('''
              local cache=dofile(directory..'object_cache.lua').open(2)
              local original_find=FindAllOf;local searches=0;local entry=setting_widget('Cached')
              FindAllOf=function() searches=searches+1;return {entry} end
              cache.find('Example');cache.find('Example');assert(searches==1)
              entry.alive=false;entry=setting_widget('Replacement');cache.find('Example');assert(searches==2)
              cache.invalidate();cache.find('Example');assert(searches==3)
              mock_time=mock_time-5;cache.find('Example');assert(searches==4)
              cache.invalidate();FindAllOf=function() searches=searches+1;error('fixture') end
              assert(cache.find('Example')==nil and cache.find('Example')==nil and searches==6)
              cache.invalidate();FindAllOf=function() searches=searches+1;return {} end
              cache.find('Example');cache.find('Example');assert(searches==7)
              mock_time=mock_time+1;cache.find('Example');assert(searches==8)
              FindAllOf=original_find
            ''')
            checks.append('object queries cache live results, refresh invalid objects and clock rollback, retry errors without caching, and recover empty lists in one second')

for label in ('hidden_settings', 'visible_settings'):
    old, new = samples['v087_' + label], samples['v088_' + label]
    assert old['guard'] == 110 and new['guard'] == 25, (old, new)
    assert old['appearance'] == 100 and new['appearance'] == 25
    assert old['pose'] == new['pose'] == 10
    assert old['roles'] == 100 and new['roles'] == 10
    assert new['find'] < old['find'] / 2
    assert old['overlay_writes'] == 110 and new['overlay_writes'] == 25
assert samples['v088_visible_settings']['visibility'] == samples['v088_visible_settings']['opacity'] == 0
assert samples['v087_visible_settings']['visibility'] == 3700 and samples['v087_visible_settings']['opacity'] == 1600
checks.append('50 nominal seconds: steady probes 220 -> 60, role copies 100 -> 10, object queries more than halved, unchanged UI setters 5300 -> 0')

unchanged = ('controller.lua', 'storage.lua', 'owned.lua', 'events.lua', 'poses.lua', 'fd_clothing_guard_v05.dll', 'fd_pose_unlock_v04.dll', 'fd_appearance_local_v02.dll')
for filename in unchanged:
    assert (ROOT / 'fd_clothing_guard/Scripts' / filename).read_bytes() == (PREVIOUS / 'fd_clothing_guard/Scripts' / filename).read_bytes(), filename
checks.append('native DLLs, local file save mechanics, progression handlers and typed UI callbacks unchanged byte for byte; notification behavior checked separately')
result = {'passed': True, 'checks': checks, 'sample_ticks': 100, 'nominal_seconds': 50, 'samples': samples,
          'game_controlled': False, 'native_handshakes_simulated': True, 'fps_or_frame_time_measured': False,
          'baseline': 'v0.8.7', 'candidate': 'v'+json.loads((ROOT/'package-manifest.json').read_text(encoding='utf-8'))['version']}
(ROOT / 'performance-verification.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps(result, indent=2))
