"""Private process checks only. Never attaches to or controls the game."""
from pathlib import Path
import ctypes as c,struct,re,json,shutil
ROOT=Path(__file__).resolve().parent
folder=ROOT/'_build/appearance-fixture/Scripts';folder.mkdir(parents=True,exist_ok=True)
shutil.copy2(ROOT/'_build/fd_appearance_local-fixture.dll',folder/'test.dll')
d=c.CDLL(str(folder/'test.dll'));crt=c.CDLL('ucrtbase');crt.realloc.argtypes=[c.c_void_p,c.c_size_t];crt.realloc.restype=c.c_void_p;crt.free.argtypes=[c.c_void_p]
k=c.WinDLL('kernel32',use_last_error=True);k.VirtualAlloc.argtypes=[c.c_void_p,c.c_size_t,c.c_uint32,c.c_uint32];k.VirtualAlloc.restype=c.c_void_p;k.VirtualFree.argtypes=[c.c_void_p,c.c_size_t,c.c_uint32]
checks=[];specs=[]
for name,rva,b in re.findall(r'{"([^\"]+)",0x([0-9a-f]+),{([^}]+)}}',(ROOT/'native/appearance-targets.generated.h').read_text()):specs.append((name,int(rva,16),bytes(int(x,16) for x in b.split(','))))
assert len(specs)==4
base=k.VirtualAlloc(None,0x6400000,0x3000,0x40);assert base
d.fd_app_test_install.argtypes=[c.c_size_t,c.c_int]
try:
 for _,rva,b in specs:c.memmove(base+rva,b,32)
 for failed in (0,1):
  assert d.fd_app_test_install(base,failed)==0
  assert all(c.string_at(base+rva,32)==b for _,rva,b in specs)
 checks.append('both partial-install failures restore all original target bytes')
 c.memset(base+specs[2][1],0,1);assert d.fd_app_test_install(base,-1)==0
 assert all(c.string_at(base+rva,32)==b for _,rva,b in specs[:2])
 c.memmove(base+specs[2][1],specs[2][2],32)
 assert d.fd_app_test_install(base,-1)==1
 assert all(c.string_at(base+rva,32)!=b for _,rva,b in specs[:2])
 assert d.fd_app_test_shutdown()==0
 assert all(c.string_at(base+rva,32)==b for _,rva,b in specs)
 checks.append('exact prologues relocate and restore; allocator mismatch changes no target')
finally:k.VirtualFree(base,0,0x8000)
class Array(c.Structure):_fields_=[('data',c.c_void_p),('num',c.c_int32),('max',c.c_int32)]
class Appearance(c.Structure):_fields_=[('parts',Array*4)]
assert c.sizeof(Appearance)==64
Get=c.CFUNCTYPE(None,c.c_void_p,c.POINTER(Array),c.POINTER(Appearance))
Resize=c.CFUNCTYPE(None,c.POINTER(c.c_void_p),c.c_int32,c.c_int32,c.c_uint64,c.c_uint32)
allocations=set();errors=[];calls=[];sizes=(8,2,20,8)
@Resize
def resize(ptr,prev,n,size,alignment):
 try:
  old=ptr[0]
  if old:allocations.remove(old)
  new=crt.realloc(old,n*size)
  if n:assert new
  if new:allocations.add(new)
  ptr[0]=new
 except BaseException as e:errors.append(repr(e))
def fill(value,rows):
 for a,data,size in zip(value.parts,rows,sizes):
  assert len(data)%size==0
  n=len(data)//size
  resize(c.cast(c.pointer(a),c.POINTER(c.c_void_p)),a.max,n,size,1 if size==2 else 4);a.num=a.max=n
  if data:c.memmove(a.data,data,len(data))
def release(value):
 for a in value.parts:
  if a.data:allocations.remove(a.data);crt.free(a.data)
  a.data=None;a.num=a.max=0
def read(value):return [c.string_at(a.data,a.num*size) if a.num else b'' for a,size in zip(value.parts,sizes)]
real=[struct.pack('<B3xf',0,0.5),bytes((2,0)),struct.pack('<B3x4f',3,0.2,0.3,0.4,1),struct.pack('<if',23,0.25)]
local=[struct.pack('<B3xfB3xf',0,0.8,18,9.0),bytes((2,1)),struct.pack('<B3x4f',3,0.8,0.7,0.6,1),struct.pack('<if',23,0.85)]
@Get
def original(proxy,name,out):
 try:calls.append(c.wstring_at(name.contents.data));fill(out.contents,real)
 except BaseException as e:errors.append(repr(e))
d.fd_app_test_configure.argtypes=[c.c_void_p,c.c_void_p,c.c_wchar_p]
d.fd_app_test_set.argtypes=d.fd_app_test_get.argtypes=[c.c_void_p,c.POINTER(Array),c.POINTER(Appearance)]
d.fd_app_test_count.argtypes=[c.c_uint32];d.fd_app_test_count.restype=c.c_uint64
for p in folder.parent.glob('appearance-local.bin*'):p.unlink()
d.fd_app_test_configure(original,resize,str(folder))
namebuf=c.create_unicode_buffer('Talon');name=Array(c.addressof(namebuf),6,6);otherbuf=c.create_unicode_buffer('ADA');other=Array(c.addressof(otherbuf),4,4)
proxybuf=c.create_string_buffer(0x240);proxy=c.addressof(proxybuf);c.c_void_p.from_address(proxy+0x1e8).value=0x1234
source=Appearance();out=Appearance();fill(source,local);saved_source=read(source)
d.fd_app_test_get(proxy,c.byref(name),c.byref(out));assert read(out)==real
checks.append('original appearance is returned until a local selection exists')
d.fd_app_test_set(proxy,c.byref(name),c.byref(source));assert read(source)==saved_source
assert d.fd_app_test_count(0)==1 and d.fd_app_test_count(2)==1
d.fd_app_test_get(proxy,c.byref(name),c.byref(out));assert read(out)==local
checks.append('appearance writes are captured locally; read copies restore full tattoo style ID9/type18, pubic visibility, color and remaining fields')
assert all(out.parts[i].data!=source.parts[i].data for i in range(4))
d.fd_app_test_get(proxy,c.byref(other),c.byref(out));assert read(out)==real
checks.append('other roles and caller source buffers remain unchanged; engine allocator owns output copies')
assert d.fd_app_test_load()==1
d.fd_app_test_get(proxy,c.byref(name),c.byref(out));assert read(out)==local
checks.append('file reload retains appearance independently of the game session')
# The value schema is stable across game updates. Accept the old fixed-size
# FDAPP001 file while writing schema-tagged FDAPP002 without a game digest.
save=folder.parent/'appearance-local.bin'
new_save=save.read_bytes();assert new_save[:8]==b'FDAPP002'
assert new_save[8:73].rstrip(b'\0')==b'fd-local-appearance-v2'
legacy=bytearray(new_save);legacy[:8]=b'FDAPP001';legacy[8:73]=b'previous-build'.ljust(65,b'\0')
save.write_bytes(legacy);assert d.fd_app_test_load()==1
d.fd_app_test_get(proxy,c.byref(name),c.byref(out));assert read(out)==local
d.fd_app_test_set(proxy,c.byref(name),c.byref(source));assert save.read_bytes()[:8]==b'FDAPP002'
checks.append('legacy appearance values survive a game update and migrate to the independent value schema')

c.c_void_p.from_address(proxy+0x1e8).value=None
d.fd_app_test_get(proxy,c.byref(name),c.byref(out));assert read(out)==real
c.c_void_p.from_address(proxy+0x1e8).value=0x1234
checks.append('cold player snapshot does not receive a synthetic appearance')
source.parts[0].num=65;before=d.fd_app_test_count(2);d.fd_app_test_set(proxy,c.byref(name),c.byref(source));source.parts[0].num=2
assert d.fd_app_test_count(2)==before
c.c_float.from_address(source.parts[0].data+4).value=float('nan');d.fd_app_test_set(proxy,c.byref(name),c.byref(source));assert d.fd_app_test_count(2)==before
c.c_float.from_address(source.parts[0].data+4).value=0.8
d.fd_app_test_ready(0);d.fd_app_test_set(proxy,c.byref(name),c.byref(source));assert d.fd_app_test_count(2)==before
d.fd_app_test_get(proxy,c.byref(name),c.byref(out));assert read(out)==real
d.fd_app_test_ready(1)
checks.append('oversized arrays, nonfinite values and readiness loss suppress writes without replacing local values')
d.fd_app_test_set(proxy,c.byref(name),c.byref(source));save=folder.parent/'appearance-local.bin';backup=folder.parent/'appearance-local.bin.bak';assert backup.exists();known_backup=backup.read_bytes()
save.write_bytes(b'corrupt');assert d.fd_app_test_load()==1
d.fd_app_test_get(proxy,c.byref(name),c.byref(out));assert read(out)==local
d.fd_app_test_set(proxy,c.byref(name),c.byref(source));assert backup.read_bytes()==known_backup
checks.append('corrupt primary file recovers the backup; subsequent save preserves that valid backup')
save.write_bytes(b'corrupt');backup.write_bytes(b'corrupt');assert d.fd_app_test_load()==0
d.fd_app_test_get(proxy,c.byref(name),c.byref(out));assert read(out)==real
checks.append('invalid primary and backup create no synthetic appearance')
release(source);release(out);assert not allocations and not errors,(allocations,errors)
checks.append('all output and source buffers released with the matching allocator')
(ROOT/'appearance-verification.json').write_text(json.dumps({'passed':True,'checks':checks,'runtime_verified':False,'scope':'private native handlers and two actual MinHook targets; no game code executed'},indent=2)+'\n')
print('Passed',len(checks),'native appearance checks')
