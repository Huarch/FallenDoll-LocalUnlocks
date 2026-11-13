"""Run real native detours in this Python process, never in the game."""
from pathlib import Path
import ctypes as c,json,struct,re,shutil
ROOT=Path(__file__).resolve().parent
folder=ROOT/'_build/pose-fixture';folder.mkdir(exist_ok=True)
shutil.copy2(ROOT/'_build/fd_pose_unlock-fixture.dll',folder/'pose-test.dll')
d=c.CDLL(str(folder/'pose-test.dll'));crt=c.CDLL('ucrtbase')
crt.realloc.argtypes=[c.c_void_p,c.c_size_t];crt.realloc.restype=c.c_void_p;crt.free.argtypes=[c.c_void_p]
k32=c.WinDLL('kernel32',use_last_error=True)
k32.VirtualAlloc.argtypes=[c.c_void_p,c.c_size_t,c.c_uint32,c.c_uint32];k32.VirtualAlloc.restype=c.c_void_p
k32.VirtualFree.argtypes=[c.c_void_p,c.c_size_t,c.c_uint32]
checks=[]
# Real MinHook batching against private executable pages. No original game
# function is executed here; the exact prologues exercise relocation/rollback.
specs=[]
for name,rva,hexes in re.findall(r'{"([^"]+)",0x([0-9a-f]+),{([^}]+)}}',(ROOT/'native/pose-targets.generated.h').read_text(encoding='utf-8')):
    specs.append((name,int(rva,16),bytes(int(x,16) for x in hexes.split(','))))
assert len(specs)==16
base=k32.VirtualAlloc(None,0x6400000,0x3000,0x40);assert base
d.fd_pose_test_install_base.argtypes=[c.c_size_t,c.c_int];d.fd_pose_test_install_base.restype=c.c_int
try:
    for _,rva,b in specs:c.memmove(base+rva,b,32)
    for failure in (0,3,6,9):
        assert d.fd_pose_test_install_base(base,failure)==0
        assert all(c.string_at(base+rva,32)==b for _,rva,b in specs)
        checks.append('atomic ten-hook installation rolls back create failure '+str(failure))
    c.memset(base+specs[-1][1],0,1)
    assert d.fd_pose_test_install_base(base,-1)==0
    assert all(c.string_at(base+rva,32)==b for _,rva,b in specs[:10])
    c.memmove(base+specs[-1][1],specs[-1][2],32)
    assert d.fd_pose_test_install_base(base,-1)==1
    assert all(c.string_at(base+rva,32)!=b for _,rva,b in specs[:10])
    assert d.fd_pose_test_shutdown()==0
    assert all(c.string_at(base+rva,32)==b for _,rva,b in specs)
    checks.append('all ten exact prologues relocate, activate and restore; helper mismatch changes no target')
finally:k32.VirtualFree(base,0,0x8000)

class Array(c.Structure):_fields_=[('data',c.c_void_p),('num',c.c_int32),('max',c.c_int32)]
class Info(c.Structure):_fields_=[('all',Array),('learn',c.c_ubyte*80),('owned',Array),('unread',Array)]
class Female(c.Structure):_fields_=[('index',c.c_ubyte),('pad',c.c_ubyte*7),('name',Array),('id',c.c_int32),('limit',c.c_int32),('show',c.c_ubyte),('pad2',c.c_ubyte*7)]
assert c.sizeof(Info)==128 and Info.owned.offset==0x60 and Info.unread.offset==0x70 and c.sizeof(Female)==40
Owned=c.CFUNCTYPE(c.c_void_p,c.c_void_p,c.c_void_p)
Client=c.CFUNCTYPE(None,c.c_void_p,c.c_void_p,c.c_void_p)
Learn=c.CFUNCTYPE(None,c.c_void_p,c.c_int32,c.c_int32)
Read=c.CFUNCTYPE(c.c_int32,c.c_void_p,c.c_int32)
Keys=c.CFUNCTYPE(None,c.c_void_p,c.POINTER(Array))
Resize=c.CFUNCTYPE(None,c.POINTER(c.c_void_p),c.c_int32,c.c_int32,c.c_uint64,c.c_uint32)
Free=c.CFUNCTYPE(None,c.c_void_p)
Females=c.CFUNCTYPE(c.c_void_p,c.c_void_p)
Destroy=c.CFUNCTYPE(None,c.c_void_p,c.c_int32)
Copy=c.CFUNCTYPE(None,c.c_void_p,c.c_void_p,c.c_int32)
Premium=c.CFUNCTYPE(c.c_uint8,c.c_void_p,c.c_int32)
Claim=c.CFUNCTYPE(None,c.c_void_p,c.c_int32,c.c_int32,c.c_uint8,c.c_uint8)
allocations=set();errors=[];calls=[]
@Resize
def resize(ptr,prev,n,size,alignment):
    try:
        old=ptr[0]
        if old:allocations.remove(old)
        p=crt.realloc(old,n*size)
        if n:assert p
        if p:allocations.add(p)
        ptr[0]=p
    except BaseException as e:errors.append(str(e))
@Free
def free(p):
    try:
        if p:allocations.remove(p);crt.free(p)
    except BaseException as e:errors.append(str(e))
def fill(a,ids):
    resize(c.cast(c.pointer(a),c.POINTER(c.c_void_p)),a.max,len(ids),4,4);a.num=a.max=len(ids)
    if ids:c.memmove(a.data,struct.pack('<'+'i'*len(ids),*ids),len(ids)*4)
def release(a):
    if a.data:free(a.data)
    a.data=None;a.num=a.max=0
def values(a):return list(struct.unpack('<'+'i'*a.num,c.string_at(a.data,a.num*4))) if a.num else []
account_all=[1,2,99999];account_owned=[1,99999];cold=False
@Owned
def original_owned(proxy,out):
    v=c.cast(out,c.POINTER(Info)).contents
    fill(v.all,[] if cold else account_all);fill(v.owned,[] if cold else account_owned);fill(v.unread,[1])
    for i in range(80):v.learn[i]=(i*3+7)%256
    return out
@Client
def original_client(proxy,frame,out):fill(c.cast(out,c.POINTER(Array)).contents,[])
@Learn
def original_learn(proxy,player_id,card_id):calls.append(('learn',player_id,card_id))
@Read
def original_read(proxy,id):calls.append(('read',id));return 17
@Keys
def original_keys(ptr,out):fill(out.contents,[] if cold else account_all)
roles=[0,1,10,17,20,23,28,31,32,33]
role_names=['Alet','Erika','Anya','Celia','Elizabeth','Juzi','Talon','Galatea','YanShi','ADA']
names=[c.create_unicode_buffer(name) for name in role_names]
catalogue=(Female*10)()
for i,id in enumerate(roles):
    catalogue[i].index=i;catalogue[i].id=id;catalogue[i].limit=20;catalogue[i].show=1
    catalogue[i].name=Array(c.addressof(names[i]),len(names[i]),len(names[i]))
all_roles=Array(c.addressof(catalogue),10,10)
@Females
def females(proxy):return c.addressof(all_roles)
@Destroy
def destroy(ptr,n):
    for i in range(n):release(c.cast(ptr,c.POINTER(Female))[i].name)
@Copy
def copy(dst,src,n):
    for i in range(n):
        srcrow=c.cast(src,c.POINTER(Female))[i];dest=c.cast(dst,c.POINTER(Female))[i]
        c.memmove(c.addressof(dest),c.addressof(srcrow),40)
        dest.name=Array();resize(c.cast(c.pointer(dest.name),c.POINTER(c.c_void_p)),0,srcrow.name.num,2,2)
        dest.name.num=dest.name.max=srcrow.name.num;c.memmove(dest.name.data,srcrow.name.data,srcrow.name.num*2)
@Owned
def original_roles(proxy,out):
    a=c.cast(out,c.POINTER(Array)).contents
    if cold: a.data=None;a.num=a.max=0;return out
    resize(c.cast(c.pointer(a),c.POINTER(c.c_void_p)),a.max,2,40,8);a.num=a.max=2
    copy(a.data,c.addressof(catalogue[6]),1);copy(a.data+40,c.addressof(catalogue[9]),1);return out
real_passes={11001,11007}
@Premium
def premium(proxy,id):return id in real_passes
@Claim
def claim(proxy,id,level,prem,all):calls.append(('claim',id,level,prem,all))
d.fd_pose_test_configure.argtypes=[c.c_void_p]*7
d.fd_pose_test_configure_roles.argtypes=[c.c_void_p]*6
def configure():
    d.fd_pose_test_configure(*[c.cast(f,c.c_void_p) for f in (original_owned,original_client,original_learn,original_read,original_keys,resize,free)])
    d.fd_pose_test_configure_roles(*[c.cast(f,c.c_void_p) for f in (original_roles,premium,claim,females,destroy,copy)])
    # Synthetic IDs are fixture input; production now requires the live table.
    fixture_ids=json.loads((ROOT/'pose-catalogue.json').read_text(encoding='utf-8'))['local_card_ids']
    nonce=b'offline-pose-handler-catalogue'
    (folder/'pose-request.txt').write_bytes(nonce)
    (folder/'pose-catalogue.bin').write_bytes(b'FDPCAT01'+struct.pack('<I',len(nonce))+nonce+struct.pack('<I',len(fixture_ids))+struct.pack('<'+'i'*len(fixture_ids),*fixture_ids))
    d.fd_pose_test_catalogue_folder.argtypes=[c.c_wchar_p]
    assert d.fd_pose_test_catalogue_folder(str(folder))==1
configure()
for name in ('owned','roles'):
    f=getattr(d,'fd_pose_test_'+name);f.argtypes=[c.c_void_p,c.c_void_p];f.restype=c.c_void_p
d.fd_pose_test_client.argtypes=[c.c_void_p]*3
d.fd_pose_test_learn.argtypes=[c.c_void_p,c.c_int32,c.c_int32]
d.fd_pose_test_read.argtypes=[c.c_void_p,c.c_int32];d.fd_pose_test_read.restype=c.c_int32
d.fd_pose_test_premium.argtypes=[c.c_void_p,c.c_int32];d.fd_pose_test_premium.restype=c.c_uint8
d.fd_pose_test_claim.argtypes=[c.c_void_p,c.c_int32,c.c_int32,c.c_uint8,c.c_uint8]
d.fd_pose_test_count.argtypes=[c.c_uint];d.fd_pose_test_count.restype=c.c_uint64
proxy=c.create_string_buffer(0x300);c.memmove(c.addressof(proxy)+0x1a8,struct.pack('<i',55),4)
out=Info();client=Array();roleout=Array()
ids=json.loads((ROOT/'pose-catalogue.json').read_text(encoding='utf-8'))['local_card_ids']
assert 1 in ids and 2 in ids and 3 in ids and 99999 not in ids
cold=True
assert d.fd_pose_test_owned(proxy,c.byref(out))==c.addressof(out)
d.fd_pose_test_client(proxy,None,c.byref(client));assert out.all.num==client.num==0
checks.append('cold login and empty original card inventory create no synthetic results')
for a in (out.all,out.owned,out.unread):release(a)
cold=False
d.fd_pose_test_owned(proxy,c.byref(out));sentinel=bytes(out.learn)
assert set(values(out.all))==set(ids)|{99999} and set(values(out.owned))==set(ids)|{99999}
assert sentinel==bytes((i*3+7)%256 for i in range(80)) and values(out.unread)==[1]
assert account_all==[1,2,99999] and account_owned==[1,99999]
checks.append('604 valid card IDs supplement real result copies; unknown genuine IDs, learn map and unread list preserved')
for a in (out.all,out.owned,out.unread):release(a)
d.fd_pose_test_client(proxy,None,c.byref(client));assert values(client)==ids;release(client)
checks.append('empty local-client getter result fills only after a real inventory result; no cache writes')
d.fd_pose_test_learn(proxy,424242,3);assert not calls and d.fd_pose_test_count(2)==1
assert d.fd_pose_test_read(proxy,3)==55 and not calls and d.fd_pose_test_count(3)==1
checks.append('virtual research and mark-read calls blocked before any original request; native return value maintained')
d.fd_pose_test_learn(proxy,424242,1);d.fd_pose_test_learn(proxy,424242,2);d.fd_pose_test_learn(proxy,424242,99999)
assert d.fd_pose_test_read(proxy,1)==17 and len(calls)==4
checks.append('genuine owned/learned cards and unrelated IDs retain original calls and arguments')
d.fd_pose_test_ready(0);assert d.fd_pose_test_read(proxy,3)==55
checks.append('virtual-card requests stay blocked after previously serving results and subsequently disabling reads')
d.fd_pose_test_ready(1)
assert d.fd_pose_test_premium(proxy,11004)==0
snapshot=c.string_at(c.addressof(catalogue),400)
d.fd_pose_test_roles(proxy,c.byref(roleout));assert roleout.num==10
for i in range(10):
    row=c.cast(roleout.data,c.POINTER(Female))[i]
    assert row.id==roles[i] and row.name.data!=catalogue[i].name.data and c.wstring_at(row.name.data)==role_names[i]
assert c.string_at(c.addressof(catalogue),400)==snapshot
destroy(roleout.data,roleout.num);release(roleout)
checks.append('all 10 canonical roles returned through engine-style deep copies; source strings and records immutable')
assert d.fd_pose_test_premium(proxy,11004)==1 and d.fd_pose_test_premium(proxy,11001)==1 and d.fd_pose_test_premium(proxy,22000)==0
checks.append('role-pass availability changes only known role pass IDs after a loaded real role list')
before=len(calls)
d.fd_pose_test_claim(proxy,11004,1,1,0);d.fd_pose_test_claim(proxy,11004,1,0,1)
assert len(calls)==before and d.fd_pose_test_count(6)==2
d.fd_pose_test_claim(proxy,11004,1,0,0);d.fd_pose_test_claim(proxy,11001,1,1,0);d.fd_pose_test_claim(proxy,22000,1,1,0)
assert len(calls)==before+3
checks.append('virtual advanced/all reward requests blocked using real premium status; normal and legitimately purchased claims pass through')
d.fd_pose_test_ready(0);assert d.fd_pose_test_premium(proxy,11004)==0
d.fd_pose_test_claim(proxy,11004,1,1,0);assert len(calls)==before+3
checks.append('premium isolation survives a later read-hook failure; failed reads no longer show virtual premium')

# Execute the production local-role handlers with a copied account fixture and
# callbacks. No socket, HTTP transport, game RPC or game method is invoked.
SetRole=c.CFUNCTYPE(None,c.c_void_p,c.POINTER(Array))
Current=c.CFUNCTYPE(c.c_void_p,c.c_void_p)
Notify=c.CFUNCTYPE(None,c.c_void_p,c.POINTER(Array))
role_calls=[];notifications=[];expected_local_id=17
@SetRole
def original_set(proxy,name):role_calls.append(c.wstring_at(name.contents.data))
@Current
def original_current(proxy):return c.addressof(catalogue[6])
@Notify
def original_notify(delegate,name):
    notifications.append((delegate,c.wstring_at(name.contents.data)))
    if delegate==c.addressof(proxy)+0x50:
        ptr=d.fd_pose_test_current_role(proxy)
        if c.cast(ptr,c.POINTER(Female)).contents.id!=expected_local_id:errors.append('local getter not ready before notification')

d.fd_pose_test_configure_selection.argtypes=[c.c_void_p]*3
d.fd_pose_test_configure_selection(*[c.cast(f,c.c_void_p) for f in (original_set,original_current,original_notify)])
d.fd_pose_test_set_role.argtypes=[c.c_void_p,c.POINTER(Array)]
d.fd_pose_test_current_role.argtypes=[c.c_void_p];d.fd_pose_test_current_role.restype=c.c_void_p
d.fd_pose_test_notify_role.argtypes=[c.c_void_p,c.POINTER(Array)]
d.fd_pose_test_ready(1)
c.memmove(c.addressof(proxy)+0x1e8,struct.pack('<Q',0x1234),8)
account_snapshot=bytes(proxy);metadata_snapshot=c.string_at(c.addressof(catalogue),400)
d.fd_pose_test_set_role(proxy,c.byref(catalogue[3].name))
assert not role_calls and notifications==[(c.addressof(proxy)+0x50,'Celia')]
assert d.fd_pose_test_count(7)==1 and d.fd_pose_test_count(9)==1
assert c.cast(d.fd_pose_test_current_role(proxy),c.POINTER(Female)).contents.id==17
assert bytes(proxy)==account_snapshot and c.string_at(c.addressof(catalogue),400)==metadata_snapshot
checks.append('virtual Celia selection sends no original cloud request; getter is ready before local delegate, account and catalogue immutable')
foreign=c.create_string_buffer(0x300)
assert d.fd_pose_test_current_role(foreign)==c.addressof(catalogue[6])
d.fd_pose_test_notify_role(c.addressof(foreign)+0x50,c.byref(catalogue[6].name))
assert notifications[-1]==(c.addressof(foreign)+0x50,'Talon')
c.memmove(c.addressof(proxy)+0x1e8,struct.pack('<Q',0),8)
assert d.fd_pose_test_current_role(proxy)==c.addressof(catalogue[6])
c.memmove(c.addressof(proxy)+0x1e8,struct.pack('<Q',0x1234),8)
checks.append('absent player DTO during loading uses the original guarded getter')
checks.append('other proxy reads and unrelated name broadcasts remain untouched')
d.fd_pose_test_notify_role(c.addressof(proxy)+0x50,c.byref(catalogue[6].name))
assert notifications[-1][1]=='Celia'
checks.append('late real-cloud role notifications preserve the current local selection without editing the callback source')
c.memmove(c.addressof(proxy)+0x18,struct.pack('<Q',9),8)
assert d.fd_pose_test_current_role(proxy)==c.addressof(catalogue[6])
c.memmove(c.addressof(proxy)+0x18,struct.pack('<Q',0),8)
checks.append('reused object address with a different FName cannot inherit the previous local selection')
d.fd_pose_test_premium(proxy,11007)
d.fd_pose_test_set_role(proxy,c.byref(catalogue[6].name))
assert role_calls==['Talon'] and d.fd_pose_test_current_role(proxy)==c.addressof(catalogue[6])
checks.append('switching to a genuine owned role clears the local overlay and preserves the original cloud request')
for ready,is_cold in ((0,False),(1,True)):
 d.fd_pose_test_ready(ready);cold=is_cold
 d.fd_pose_test_set_role(proxy,c.byref(catalogue[3].name))
 assert role_calls==['Talon'] and d.fd_pose_test_current_role(proxy)==c.addressof(catalogue[6])
cold=False;d.fd_pose_test_ready(1)
checks.append('previously exposed virtual roles fail closed on readiness loss or an empty authoritative snapshot')
unknown_buffer=c.create_unicode_buffer('other-role');unknown=Array(c.addressof(unknown_buffer),len(unknown_buffer),len(unknown_buffer))
d.fd_pose_test_set_role(proxy,c.byref(unknown))
assert role_calls==['Talon','other-role']
checks.append('unrelated non-catalogue setter requests retain their original arguments')


# Talon has a genuine profile in the original DTO, but its real unlock query
# can still be false. Reproduce the previous passthrough bug with that profile.
expected_local_id=28;real_passes.discard(11007)
assert d.fd_pose_test_premium(proxy,11007)==1  # UI override; native original was 0.
before_calls=list(role_calls)
d.fd_pose_test_set_role(proxy,c.byref(catalogue[6].name))
assert role_calls==before_calls and c.cast(d.fd_pose_test_current_role(proxy),c.POINTER(Female)).contents.id==28
assert notifications[-1][1]=='Talon'
checks.append('a role profile present in the genuine DTO cannot authorize cloud selection when the original role-pass query is false')
# A purchase-state refresh uses the actual original query, not the UI override.
real_passes.add(11007);d.fd_pose_test_premium(proxy,11007)
d.fd_pose_test_set_role(proxy,c.byref(catalogue[6].name))
assert role_calls==before_calls+['Talon'] and d.fd_pose_test_current_role(proxy)==c.addressof(catalogue[6])
checks.append('a fresh affirmative original role-pass query restores the genuine-role flow and clears the virtual selection')
# Entitlements queried by a different PlayerClientInstance cannot authorize this one.
c.memmove(c.addressof(proxy)+0x20,struct.pack('<Q',0x5678),8)
d.fd_pose_test_set_role(proxy,c.byref(catalogue[6].name))
assert role_calls==before_calls+['Talon']
c.memmove(c.addressof(proxy)+0x20,struct.pack('<Q',0),8)
checks.append('pass observations from a different client parent do not authorize cloud role writes')
assert not allocations and not errors,(allocations,errors)
checks.append('all copied arrays, temporary key lists and copied role strings released with matching allocator')
result={'passed':True,'checks':checks,'runtime_verified':False,'scope':'private native handlers and ten real MinHook targets; no game code executed'}
(ROOT/'pose-verification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print('Passed',len(checks),'native local-unlock checks; actual game behavior remains unverified')
