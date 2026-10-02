"""Real seven-hook private installation and startup rollback/retry tests. No game access."""
from pathlib import Path
import ctypes as c,json,re,shutil
ROOT=Path(__file__).resolve().parent
folder=ROOT/'_build/startup-fixture';folder.mkdir(exist_ok=True)
shutil.copy2(ROOT/'_build/fd_clothing_guard-fixture.dll',folder/'guard-startup-test.dll')
d=c.CDLL(str(folder/'guard-startup-test.dll'));k=c.WinDLL('kernel32',use_last_error=True)
k.VirtualAlloc.argtypes=[c.c_void_p,c.c_size_t,c.c_uint32,c.c_uint32];k.VirtualAlloc.restype=c.c_void_p
k.VirtualFree.argtypes=[c.c_void_p,c.c_size_t,c.c_uint32]
specs=[]
for name in ('targets.generated.h','read-targets.generated.h'):
 for label,rva,bs in re.findall(r'{"([^"]+)",\s*0x([0-9a-f]+),\s*{([^}]+)}}',(ROOT/'native'/name).read_text(encoding='utf-8')):
  specs.append((label,int(rva,16),bytes(int(v,16) for v in bs.split(','))))
assert len(specs)==10
base=k.VirtualAlloc(None,0x6400000,0x3000,0x40);assert base
for _,rva,b in specs:c.memmove(base+rva,b,32)
d.fd_guard_test_install_base.argtypes=[c.c_size_t,c.c_int,c.c_int];d.fd_guard_test_install_base.restype=c.c_int
checks=[]
def original():return all(c.string_at(base+rva,32)==b for _,rva,b in specs)
try:
 for index in (0,3,6):
  assert d.fd_guard_test_install_base(base,index,1)==0
  assert original() and d.fd_guard_test_retryable()==1
  assert d.fd_guard_test_retry()==1 and d.fd_guard_test_attempts()==2
  assert all(c.string_at(base+rva,32)!=b for _,rva,b in specs[:7])
  assert d.fd_guard_test_shutdown()==0 and original()
  checks.append('transient create failure at '+str(index)+' restores all seven targets before successful retry')
 assert d.fd_guard_test_install_base(base,-2,1)==0 and original()
 assert d.fd_guard_test_retryable()==1 and d.fd_guard_test_retry()==1
 assert d.fd_guard_test_shutdown()==0 and original()
 checks.append('activation failure after all seven hooks were active rolls back every patch before retry')
 assert d.fd_guard_test_install_base(base,6,20)==0
 for _ in range(7):assert d.fd_guard_test_retry()==0 and original()
 assert d.fd_guard_test_attempts()==8 and d.fd_guard_test_retryable()==0
 for _ in range(3):assert d.fd_guard_test_retry()==0 and d.fd_guard_test_attempts()==8
 checks.append('persistent transient failure stops after eight fully rolled-back attempts; never reports ready')
 c.memset(base+specs[2][1]+20,0,1)
 assert d.fd_guard_test_install_base(base,-1,0)==0 and d.fd_guard_test_retryable()==0
 assert d.fd_guard_test_retry()==0 and d.fd_guard_test_attempts()==1
 c.memmove(base+specs[2][1],specs[2][2],32)
 checks.append('unsupported target bytes never install or schedule a retry')
finally:k.VirtualFree(base,0,0x8000)
result={'passed':True,'checks':checks,'game_accessed':False,'actual_game_startup_verified':False}
(ROOT/'startup-verification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print('Passed',len(checks),'real seven-hook startup checks in a private process')
