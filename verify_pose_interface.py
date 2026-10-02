"""Actual Lua/native rejection plus nonce and identity tests in private folders."""
from pathlib import Path
from contextlib import nullcontext
import uuid
import json,shutil
from lupa import LuaRuntime
ROOT=Path(__file__).resolve().parent
checks=[]
with nullcontext(ROOT/'_build'/('pose-interface-'+uuid.uuid4().hex)) as folder:
    folder.mkdir(parents=True)
    for name in ('poses.lua','json.lua','fd_pose_unlock_v04.dll'):shutil.copy2(ROOT/'fd_clothing_guard/Scripts'/name,folder/name)
    lua=LuaRuntime(unpack_returned_tuples=True);lua.globals().directory=str(folder)+'/'
    lua.execute("logs={};function log(s) logs[#logs+1]=s end;json=dofile(directory..'json.lua');module=dofile(directory..'poses.lua');controller=module.open(directory,json,log)")
    status=json.loads((folder/'pose-response.json').read_text(encoding='utf-8'))
    assert status['ready'] is False and status['error']=='wrong_executable_name' and status['role_catalogue_count']==10
    assert lua.globals().controller.ready() is False
    assert 'POSE/ROLE DISABLED' in lua.globals().logs[1]
    checks.append('real production DLL and Lua loader reject Python before hashing/hooking any game target')
    mode='good';pid=44
    def mock_native():
        if mode=='stale':return
        nonce=(folder/'pose-request.txt').read_text(encoding='utf-8')
        s={'schema':1,'version':'0.4.0-startup-recovery-candidate','nonce':nonce,'pid':pid,'process_created':'1234','ready':True,'exe_sha256':'290760a7b8c57d4a841fb3484f3159aec8f3164cb9a797e185c60f851b51f57d','catalogue_cards':604,'role_catalogue_count':10,'owned_reads':0,'client_reads':0,'blocked_research':0,'blocked_virtual_read':0,'role_reads':0,'role_unlock_checks':0,'blocked_premium_rewards':0,'blocked_role_requests':0,'local_role_reads':0,'local_role_notifications':0,'local_control_role_id':-1,'role_set_entries':0,'role_set_forwarded':0,'role_set_unresolved':0}
        if mode in ('pending','bad-pending'):
            s.update(ready=False,retryable=True,error='pose_hook_batch_rolled_back_retry_pending',install_attempts=2,install_phase='apply',install_index=-1,install_status=9)
            if mode=='bad-pending':s['exe_sha256']='wrong'
        if mode=='bad-build':s['exe_sha256']='wrong'
        if mode=='bad-counter':s['role_reads']=-1
        if mode=='bad-version':s['version']='old'
        (folder/'pose-response.json').write_text(json.dumps(s),encoding='utf-8')
    lua.globals().mock_native=mock_native
    lua.execute("package.loadlib=function(path,symbol) assert(path:find('fd_pose_unlock_v04.dll',1,true));assert(symbol=='luaopen_fd_pose_unlock' or symbol=='fd_pose_unlock_probe');return mock_native end;logs={};controller=module.open(directory,json,log)")
    assert lua.globals().controller.ready() is True
    assert 'candidate active' in lua.globals().logs[1]
    mode='stale';lua.execute('controller.tick()');assert 'stale' in lua.globals().logs[2] and lua.globals().controller.ready() is False
    checks.append('old responses cannot satisfy a new synchronous nonce; verified responses enable by default without UI calls')
    for mode in ('bad-build','bad-counter','bad-version'):
        lua.execute('logs={};controller=module.open(directory,json,log)')
        assert 'DISABLED' in lua.globals().logs[1] and lua.globals().controller.ready() is False
    checks.append('wrong executable, counter and version responses rejected')
    mode='good';lua.execute('logs={};controller=module.open(directory,json,log)');pid=45
    lua.execute('controller.tick()');assert 'identity changed' in lua.globals().logs[2] and lua.globals().controller.ready() is False
    checks.append('same-process identity pinned across later status probes')
    mode='pending';pid=44;lua.execute('logs={};controller=module.open(directory,json,log)')
    assert lua.globals().controller.ready() is False and 'WAITING' in lua.globals().logs[1]
    mode='good';lua.execute('controller.tick()');assert lua.globals().controller.ready() is True
    checks.append('actual Lua controller retains pending clean installation probe and recovers without reopening or hot reload')
    mode='bad-pending';lua.execute('logs={};controller=module.open(directory,json,log)')
    assert lua.globals().controller.ready() is False and 'DISABLED' in lua.globals().logs[1]
    mode='good';lua.execute('controller.tick()');assert lua.globals().controller.ready() is False
    checks.append('unverified pending build is permanently disabled rather than retried')

result={'passed':True,'checks':checks,'runtime_verified':False,'game_controlled':False}
(ROOT/'pose-interface-verification.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print('Passed',len(checks),'Lua/native isolation checks')
