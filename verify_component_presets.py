"""Focused native-capture + real local-storage/Lua adapter check. No game calls."""
from pathlib import Path
import ctypes as c
import json
import shutil
import struct
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / '_build/python-deps'))
from lupa import LuaRuntime

folder = ROOT / '_build/component-presets'
folder.mkdir(exist_ok=True)
shutil.copy2(ROOT / 'fd_clothing_guard/Scripts/arrays.lua', folder / 'arrays.lua')
shutil.copy2(ROOT / '_build/fd_clothing_guard-fixture.dll', folder / 'capture-fixture.dll')
dll = c.CDLL(str(folder / 'capture-fixture.dll'))

class Array(c.Structure):
    _fields_ = [('data', c.c_void_p), ('num', c.c_int32), ('max', c.c_int32)]

Worn = c.CFUNCTYPE(c.c_void_p, c.c_void_p, c.POINTER(Array), c.POINTER(Array))
Color = c.CFUNCTYPE(None, c.c_void_p, c.POINTER(Array), c.c_void_p)

@Worn
def original_worn(proxy, out, name):
    c.memset(out, 0, c.sizeof(Array))
    return c.addressof(out.contents)

@Color
def original_color(proxy, name, out):
    c.memset(out, 0, 24)

dll.fd_read_test_configure.argtypes = [c.c_void_p] * 6
dll.fd_read_test_configure(original_worn, original_color, None, None, None, None)
dll.fd_capture_test_save.argtypes = [c.c_void_p, c.POINTER(Array), c.c_int, c.POINTER(Array), c.c_void_p, c.c_void_p]
role = c.create_unicode_buffer('Alet')
name = Array(c.cast(role, c.c_void_p), 5, 5)
serial = 0

def native_save(slot, good, stat, expanded=False):
    global serial
    serial += 1
    nonce = f'component-preset-fixture-{serial}'
    (folder / 'guard-request.txt').write_text(nonce)
    (folder / 'wardrobe-overlay.bin').write_bytes(
        b'FDOVL007' + struct.pack('<I', len(nonce)) + nonce.encode() + struct.pack('<II', 1, 0))
    dll.fd_read_test_reload()
    payload = struct.pack('<iIi', good, 3, stat)
    count = int(good != 0)
    expected = [{'good': good, 'type': 3, **({'stat': stat} if stat else {})}] if good else []
    if expanded:
        payload = b''.join(struct.pack('<iIi', good if t == 3 else 601 if t == 17 else 602 if t == 18 else 0, t, stat if t == 3 else 2) for t in range(1, 19))
        count = 18
        expected += [{'good': 601, 'type': 17, 'stat': 2}, {'good': 602, 'type': 18, 'stat': 2}]
    raw = c.create_string_buffer(payload)
    parts = Array(c.cast(raw, c.c_void_p), count, count)
    colors = c.create_string_buffer(24)
    colors[16] = b'\x01'
    dll.fd_capture_test_save(None, c.byref(name), slot, c.byref(parts), None, colors)
    dll.fd_capture_test_flush()
    data = json.loads((folder / 'wardrobe-capture.json').read_text())
    entry = data['roles'][0]
    assert entry['preset_slot'] == slot and entry['preset_sequence'] == entry['sequence']
    assert entry['current']['parts'] == expected
    assert entry['current']['flags']['ApplyColorToAll'] is True
    assert raw.raw[:len(payload)] == payload
    return {k: data[k] for k in ('pid', 'process_created', 'nonce')}

lua = LuaRuntime(unpack_returned_tuples=True)
lua.globals().directory = str(ROOT / 'fd_clothing_guard/Scripts') + '/'
lua.globals().capture_directory = str(folder) + '/'
lua.globals().save_path = str(folder / 'outfits-fixture.json')
for p in folder.glob('outfits-fixture.json*'):
    p.unlink()
lua.execute('''
local next_address=100
function object(t)
    t=t or {};next_address=next_address+1;local address=next_address
    t.IsValid=function()return true end;t.GetAddress=function()return address end
    t.GetFullName=function()return 'Fixture /Engine/Transient.Test' end
    t.GetWorld=function()return world end
    return t
end
world=object();ui=object({CurrRole=0,Btn_Save=object(),Btn_Reset=object()})
costume=object({UICostume=ui,CheckedSlotIndex=0})
manager=object({CostumeCom=costume,Character=object(),IsActived=true,CharacterUIIsOpened=true})
hall=object({previewCharacterManager=manager,DisplayedRole={ID=0}})
ui.GetWorld=function()return object()end
proxy=object({GetAllRoles=function()return {{ID=0,Name='Alet'}}end})
FindAllOf=function(class)if class=='RolesSystemProxy'then return {proxy}end return {}end
logs={};notices={save=0,load=0};applies=0;binds=0
local function log(s)logs[#logs+1]=s end
json=dofile(directory..'json.lua')
storage=dofile(directory..'storage.lua').open(save_path,json,log)
overlay=dofile(directory..'overlay.lua').open(storage,json,function(p)published=p end,log,capture_directory)
local function publish()overlay.invalidate();overlay.refresh()end
storage.on_change(publish);publish()
local operation=setmetatable(object(),{__call=function(_,m,name)
    assert(m==manager and name=='Alet');applies=applies+1
end})
StaticFindObject=function(path)assert(path:find('OnRolePresetEquipped',1,true));return operation end
notifications={context=function()end,preset_saved=function()notices.save=notices.save+1 end,
    preset_loaded=function()notices.load=notices.load+1 end,quiet=function(m,f,name)return f(m,name)end}
adapter=dofile(directory..'component_presets.lua').open({
    objects={find=function(class)
        if class=='A_PreviewCharacterManager'and not discovery_empty then return {manager}end
        if class=='A_ChangeRoomManager'then return {hall}end
        return {}
    end},storage=storage,overlay=overlay,publish=publish,notifications=notifications,
    presets={apply=function()end},log=log,vr_context=function()error('desktop queried VR context')end})
events={bind_component=function(page)assert(page==ui);binds=binds+1 end}
''')

for slot, good, stat in [(0, 501, 2), (1, 0, 0), (2, 639, 1)]:
    status = native_save(slot, good, stat, expanded=slot == 2)
    lua.globals().status = lua.table_from(status)
    lua.globals().slot = slot
    lua.execute('costume.CheckedSlotIndex=slot;assert(adapter.action("save",ui,ui.Btn_Save,status))')

lua.execute('''
assert(notices.save==3)
assert(storage.get('role-id:0',0).parts[1].stat==2)
assert(#storage.get('role-id:0',1).parts==0)
assert(storage.get('role-id:0',2).parts[1].good==639)
assert(storage.get('role-id:0',2).parts[2].type==17 and storage.get('role-id:0',2).parts[3].type==18)
for slot=0,2 do
    costume.CheckedSlotIndex=slot;ui.IsSaveBtnCD=true;ui.IsLoadBtnCD=true
    assert(adapter.action('load',ui,ui.Btn_Reset,status))
    assert(not ui.IsSaveBtnCD and not ui.IsLoadBtnCD)
end
assert(notices.load==3 and applies==3)
assert(storage.get('role-id:0').parts[1].good==639)
discovery_empty=true
local previous_binds=binds
for _=1,5 do adapter.tick(events)end
assert(binds==previous_binds+5,'lobby direct reference did not recover cached empty preview query')
assert(applies==3,'maintenance replayed a loaded outfit')
local notice_count=notices.save
assert(adapter.action('save',ui,ui.Btn_Save,status))
assert(notices.save==notice_count,'stale capture reported save success')
assert(overlay.preset_capture({nonce='stale',pid=status.pid,process_created=status.process_created},'Alet',2)==nil)
assert(overlay.preset_capture(status,'Ada',2)==nil)
assert(overlay.preset_capture(status,'Alet',0)==nil)
assert(storage.get('role-id:0',0).parts[1].good==501)
manager.CharacterUIIsOpened=false
assert(adapter.action('save',ui,ui.Btn_Save,status))
assert(notices.save==notice_count,'closed wardrobe saved data')
-- Simulate a new adapter at login while the persistent wardrobe UI still has
-- a stale role and is closed. Restore from the native lobby identity only.
local suit=object({InitSuitCompleted=true})
local deps={objects={find=function(class)
    if class=='A_ChangeRoomManager'then return {hall}end
    return {}
end},storage=storage,overlay=overlay,publish=function()overlay.invalidate();overlay.refresh()end,
    notifications=notifications,presets={apply=function()end},log=function(s)logs[#logs+1]=s end,
    guarded=function()return true,status end,suit_component=function()return suit end}
local restarted=dofile(directory..'component_presets.lua').open(deps)
manager.IsActived=false;ui.CurrRole=999
local before=applies
assert(restarted.restore_ready(manager))
assert(applies==before+1 and storage.get('role-id:0').parts[1].good==639)
for _=1,5 do restarted.tick(events)end
assert(applies==before+1,'login restore repeated during idle maintenance')
manager.Character=object();suit.InitSuitCompleted=false
assert(not restarted.restore_ready(manager) and applies==before+1)
suit.InitSuitCompleted=true
assert(restarted.restore_ready(manager) and applies==before+2)
assert(restarted.restore_ready(manager) and applies==before+2)

''')
print('PASS: exact native preset arguments including 18-row input and new parts 17/18; all three local slots save/load; naked and dress states retained; notices follow commits; stale/wrong-role/wrong-slot rejected; cooldown released; no idle outfit replay')
