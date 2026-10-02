"""Real MinHook retry/rollback on private executable pages; no game access."""
from pathlib import Path
import ctypes as c,json,re,shutil
ROOT=Path(__file__).resolve().parent
k=c.WinDLL('kernel32',use_last_error=True)
k.VirtualAlloc.argtypes=[c.c_void_p,c.c_size_t,c.c_uint32,c.c_uint32];k.VirtualAlloc.restype=c.c_void_p
k.VirtualFree.argtypes=[c.c_void_p,c.c_size_t,c.c_uint32]
checks=[]
for kind,prefix,hooks in (('pose','fd_pose',10),('appearance','fd_app',2)):
    folder=ROOT/'_build'/('startup-'+kind);folder.mkdir(exist_ok=True)
    source=ROOT/'_build'/('fd_pose_unlock-fixture.dll' if kind=='pose' else 'fd_appearance_local-fixture.dll')
    shutil.copy2(source,folder/'startup-test.dll');d=c.CDLL(str(folder/'startup-test.dll'))
    start=getattr(d,prefix+'_test_startup');start.argtypes=[c.c_size_t,c.c_int,c.c_int,c.c_int]
    retry=getattr(d,prefix+'_test_retry');retryable=getattr(d,prefix+'_test_retryable')
    attempts=getattr(d,prefix+'_test_attempts');phase=getattr(d,prefix+'_test_phase');shutdown=getattr(d,prefix+'_test_shutdown')
    specs=[]
    for name,rva,hexes in re.findall(r'{"([^"]+)",0x([0-9a-f]+),{([^}]+)}}',(ROOT/'native'/f'{kind}-targets.generated.h').read_text(encoding='utf-8')):
        specs.append((name,int(rva,16),bytes(int(x,16) for x in hexes.split(','))))
    assert len(specs)==(16 if kind=='pose' else 4)
    assert len({rva for _,rva,_ in specs})==len(specs)
    base=k.VirtualAlloc(None,0x6400000,0x3000,0x40);assert base
    for _,rva,bs in specs:c.memmove(base+rva,bs,32)
    def original():return all(c.string_at(base+rva,32)==bs for _,rva,bs in specs)
    def active():return all(c.string_at(base+rva,32)!=bs for _,rva,bs in specs[:hooks])
    try:
        for index in sorted({0,hooks//2,hooks-1}):
            assert start(base,index,1,0)==0 and original() and retryable()==1 and phase()==2
            assert retry()==1 and active() and attempts()==2 and retryable()==0
            assert shutdown()==0 and original()
            checks.append(kind+': transient create failure '+str(index)+' rolls back before successful retry')
        assert start(base,-2,1,0)==0 and original() and retryable()==1 and phase()==3
        assert retry()==1 and active() and attempts()==2
        assert shutdown()==0 and original()
        checks.append(kind+': activation failure after full installation removes every patch before retry')
        assert start(base,hooks-1,20,0)==0 and original()
        for _ in range(7):assert retry()==0 and original()
        assert attempts()==8 and retryable()==0
        for _ in range(3):assert retry()==0 and attempts()==8
        checks.append(kind+': persistent failure stops after eight clean attempts without readiness')
        assert start(base,0,1,1)==0 and retryable()==0
        assert all(c.string_at(base+rva,32)==bs for _,rva,bs in specs[:-1])
        assert c.string_at(base+specs[-1][1],32)!=specs[-1][2]
        assert retry()==0 and attempts()==1
        c.memmove(base+specs[-1][1],specs[-1][2],32)
        checks.append(kind+': changed helper bytes after rollback prevent all retry attempts')
        assert start(base,0,1,0)==0 and retryable()==1
        c.c_ubyte.from_address(base+specs[-1][1]+31).value^=1
        assert retry()==0 and retryable()==0 and attempts()==2 and phase()==1
        assert all(c.string_at(base+rva,32)==bs for _,rva,bs in specs[:hooks])
        c.memmove(base+specs[-1][1],specs[-1][2],32)
        checks.append(kind+': preflight repeated on retry; changed helper refuses installation')
        c.c_ubyte.from_address(base+specs[0][1]+31).value^=1
        assert start(base,-1,0,0)==0 and retryable()==0 and retry()==0 and attempts()==1
        c.memmove(base+specs[0][1],specs[0][2],32)
        assert original()
        checks.append(kind+': unsupported original target bytes never install or retry')
    finally:k.VirtualFree(base,0,0x8000)
result={'passed':True,'checks':checks,'game_accessed':False,'actual_game_startup_verified':False}
(ROOT/'unlock-startup-verification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print('Passed',len(checks),'real helper startup checks in private pages')
