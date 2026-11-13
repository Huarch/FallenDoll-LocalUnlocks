"""Exercise real detours in private Python/fixture processes, never the game."""
from pathlib import Path
import ctypes, hashlib, json, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor

ROOT = Path(__file__).resolve().parent
CASES = ('block_and_threads', 'batch_mismatch', 'duplicate_target', 'lua_load_and_tamper', 'lua_stale_status', 'production_wrong_host', 'production_wrong_hash')

def run_case(name):
    folder=ROOT/'_build'/name
    folder.mkdir(exist_ok=True)
    production=name.startswith('production_')
    source=ROOT/'fd_clothing_guard/Scripts/fd_clothing_guard_v05.dll' if production else ROOT/'_build/fd_clothing_guard-fixture.dll'
    target=folder/'fd_clothing_guard_v05.dll'
    shutil.copy2(source,target)
    for file in (ROOT/'fd_clothing_guard/Scripts').glob('*.lua'):
        shutil.copy2(file,folder/file.name)
    nonce='offline-fixture-'+name
    (folder/'guard-request.txt').write_text(nonce)
    if name=='production_wrong_hash':
        subprocess.run([str(ROOT/'_build/Paralogue-Win64-Shipping.exe'),str(target)],check=True)
        status=json.loads((folder/'guard-response.json').read_text())
        assert status['nonce']==nonce and status['ready'] is False
        assert status['error']=='unsupported_executable_sha256',status
        assert status['exe_sha256']==hashlib.sha256((ROOT/'_build/Paralogue-Win64-Shipping.exe').read_bytes()).hexdigest()
        return
    dll=ctypes.CDLL(str(target))
    initializer=dll.luaopen_fd_clothing_guard
    initializer.argtypes=[ctypes.c_void_p];initializer.restype=ctypes.c_int
    probe=dll.fd_clothing_guard_probe
    probe.argtypes=[ctypes.c_void_p];probe.restype=ctypes.c_int
    if production:
        assert not hasattr(dll,'fd_guard_test_initialize'), 'fixture API shipped in production DLL'
        initializer(None)
        status=json.loads((folder/'guard-response.json').read_text())
        assert status['nonce']==nonce and status['ready'] is False and status['error']=='wrong_executable_name'
        return
    # Five independent native stubs in this fixture process. Only four are hooked.
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    kernel.VirtualAlloc.argtypes=[ctypes.c_void_p,ctypes.c_size_t,ctypes.c_ulong,ctypes.c_ulong]
    kernel.VirtualAlloc.restype=ctypes.c_void_p
    page=kernel.VirtualAlloc(None,4096,0x3000,0x40)
    assert page
    counters=(ctypes.c_longlong*5)()
    addresses=[];functions=[];expected=bytearray()
    Call=ctypes.CFUNCTYPE(None,*([ctypes.c_ulonglong]*7))
    for index in range(5):
        address=page+index*256
        # mov rax, &counter; lock inc qword ptr [rax]; ret; padding
        code=b'\x48\xb8'+int(ctypes.addressof(counters)+index*8).to_bytes(8,'little')+b'\xf0\x48\xff\x00\xc3'+b'\x90'*49
        ctypes.memmove(address,code,len(code))
        addresses.append(address);functions.append(Call(address))
        if index<4:expected.extend(code[:32])
    arguments=(1,2,3,4,5,6,7)
    for function in functions:function(*arguments)
    assert list(counters)==[1]*5
    configure=dll.fd_guard_test_initialize
    configure.argtypes=[ctypes.POINTER(ctypes.c_void_p),ctypes.POINTER(ctypes.c_ubyte)]
    configure.restype=ctypes.c_int
    pointers=(ctypes.c_void_p*4)(*addresses[:4])
    if name=='batch_mismatch':expected[3*32+20]^=1
    if name=='duplicate_target':pointers[3]=addresses[0];expected[3*32:4*32]=expected[:32]
    ready=configure(pointers,(ctypes.c_ubyte*128).from_buffer_copy(expected))
    status=json.loads((folder/'guard-response.json').read_text())
    assert status['nonce']==nonce
    if name in ('batch_mismatch','duplicate_target'):
        assert ready==0 and status['ready'] is False
        assert status['error']==('target_bytes_mismatch_ClothesEquipPreset' if name=='batch_mismatch' else 'duplicate_target'),status
        for function in functions:function(*arguments)
        assert list(counters)==[2]*5, 'preflight failure left a partial hook'
        return
    assert ready==1 and status['ready'] is True
    assert status['allocator']=='virtualalloc2' and status['virtualalloc2_win32']==0,status
    for function in functions:function(*arguments)
    assert list(counters)==[1,1,1,1,2], 'targeted original code ran, or unrelated code was blocked'
    if name=='block_and_threads':
        def worker(_):
            for _ in range(1000):
                for function in functions[:4]:function(*arguments)
        with ThreadPoolExecutor(max_workers=6) as executor:list(executor.map(worker,range(6)))
        probe(None)
        status=json.loads((folder/'guard-response.json').read_text())
        assert status['ready'] is True and set(status['blocked'].values())=={6001},status
        assert list(counters)==[1,1,1,1,2]
        (folder/'guard-request.txt').write_text('new-offline-nonce-12345')
        probe(None)
        assert json.loads((folder/'guard-response.json').read_text())['nonce']=='new-offline-nonce-12345'
        return
    from lupa import LuaRuntime
    lua=LuaRuntime(unpack_returned_tuples=True)
    callbacks=[];messages=[]
    lua.execute('mock_time=1790920800;os.time=function() return math.floor(mock_time) end')
    def register_loop(delay,fn):
        def callback():
            lua.globals().mock_time += delay/1000
            return fn()
        callbacks.append(callback)
    lua.globals().LoopAsync=register_loop
    lua.globals().print=lambda text:messages.append(text)
    lua.execute('Key={F7=7,F8=8,F9=9,F11=11};RegisterKeyBind=function() end;ExecuteInGameThread=function(f) f() end')
    if name=='lua_stale_status':
        lua.execute("local original=package.loadlib;package.loadlib=function(path,symbol) if symbol=='fd_clothing_guard_probe' then return function() end end;return original(path,symbol) end")
    lua.execute((folder/'main.lua').read_text(),name='@'+str(folder/'main.lua'))
    assert any('four native guards active' in line for line in messages),messages
    assert len(callbacks)==1,messages
    if name=='lua_stale_status':
        for _ in range(10):callbacks[0]()
        assert any('native status invalid or stale' in line for line in messages),messages
    else:
        for _ in range(10):callbacks[0]()
        assert json.loads((folder/'guard-response.json').read_text())['ready'] is True
        # Own fixture memory only. Detect a changed target and stop reporting ready.
        ctypes.memmove(addresses[2]+20,b'\xcc',1)
        for _ in range(10):callbacks[0]()
        assert any('live_guard_bytes_changed' in line for line in messages),messages
        assert json.loads((folder/'guard-response.json').read_text())['ready'] is False
        for function in functions[:4]:function(*arguments)
        assert list(counters)==[1,1,1,1,2], 'probe failure released the existing upload guards'

if len(sys.argv)>1:
    run_case(sys.argv[1]);print('PASS',sys.argv[1])
else:
    for case in CASES:
        subprocess.run([sys.executable,str(Path(__file__).resolve()),case],check=True)
    result={'passed':list(CASES),'real_native_detours':True,'real_lua_loadlib':True,
            'game_process_used':False,'game_runtime_verified':False,
            'limitation':'Synthetic native stubs validate interception mechanics, not real clothing requests or full network coverage.'}
    (ROOT/'offline-verification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
    print('All private offline native/Lua fixtures passed; game runtime remains unverified.')
