-- Native guard plus automatic isolated wardrobe. One Lua state owns the handshake.
local tag='[FD-ClothingGuard] '
local function log(message) print(tag..tostring(message)..'\n') end
local source=debug.getinfo(1,'S').source:gsub('^@','')
local directory=assert(source:match('^(.*[/\\])'),'guard directory unavailable')
local json=dofile(directory..'json.lua')
-- NotifyOnNewObject must be registered on the startup Lua thread, before
-- start_local runs on the game thread. Empty UI results stay cached until an
-- actual settings-widget construction or existing map/character invalidation.
local settings_discovery
if type(NotifyOnNewObject)=='function' then
    local cache=dofile(directory..'object_cache.lua').open(false,false)
    local okay=pcall(NotifyOnNewObject,'/Script/Angelscript.U_UI_InGame_ColorSetting',function() cache.invalidate() end)
    if okay then settings_discovery=cache end
end
local dll=directory..'fd_clothing_guard_v05.dll'
local last_status, process_identity
local isolation_ready=false
local serial=0
local overlay_payload
local function read(path)
    local file=io.open(path,'rb'); if not file then return nil end
    local data=file:read('*a');file:close();return data
end
local function request(native)
    serial=serial+1
    local nonce=tostring(os.time())..'-'..tostring(serial)..'-'..tostring({}):gsub('[^%w]','')
        ..'-'..tostring(math.random(0,2147483647))..'-'..tostring(math.random(0,2147483647))
    -- The synchronous native call must produce this exact request nonce.
    -- Old status files from another process cannot satisfy this check.
    local file,error=io.open(directory..'guard-request.txt','wb')
    if not file then return nil,'challenge write failed: '..tostring(error) end
    local written=file:write(nonce); local closed=file:close()
    if not written or not closed then return nil,'challenge write incomplete' end
    if overlay_payload then
        local stream,problem=io.open(directory..'wardrobe-overlay.bin','wb')
        if not stream then return nil,'read overlay open failed: '..tostring(problem) end
        local bytes='FDOVL007'..string.pack('<I4',#nonce)..nonce..overlay_payload
        local wrote=stream:write(bytes);local flushed=stream:flush();local closed=stream:close()
        if not wrote or not flushed or not closed then return nil,'read overlay write failed' end
    end
    local okay,why=pcall(native)
    if not okay then return nil,'native call failed: '..tostring(why) end
    local data=read(directory..'guard-response.json')
    if not data then return nil,'native status missing' end
    local decoded,status=pcall(json.decode,data)
    if not decoded or type(status)~='table' or status.schema~=1 or status.nonce~=nonce then
        return nil,'native status invalid or stale'
    end
    if status.version~='0.5.0-startup-recovery-candidate' or status.mode~='block_all_clothing_calls'
        or type(status.pid)~='number' or status.pid<1 or status.pid~=math.floor(status.pid)
        or type(status.process_created)~='string' or not status.process_created:match('^%d+$') then
        return nil,'native status identity invalid'
    end
    if status.ready==true then
        if overlay_payload and status.overlay_nonce~=nonce then return nil,'native read overlay rejected this request' end
        if status.exe_sha256~='290760a7b8c57d4a841fb3484f3159aec8f3164cb9a797e185c60f851b51f57d' then
            return nil,'native status game version mismatch'
        end
        for _,method in ipairs({'ClothesEquip','ClothesModifyColor','ClothesSavePreset','ClothesEquipPreset'}) do
            local count=(status.blocked or {})[method]
            if type(count)~='number' or count<0 or count~=math.floor(count) then
                return nil,'native method status invalid'
            end
        end
    end
    local identity=tostring(status.pid)..':'..tostring(status.process_created)
    if process_identity and identity~=process_identity then return nil,'native process identity changed' end
    process_identity=identity
    return status
end
local function report(status,error)
    isolation_ready=status~=nil and status.ready==true
    local text
    if not status then text='DISABLED: '..tostring(error)
    elseif status.ready~=true then text='DISABLED: '..tostring(status.error)
    else
        local counts=status.blocked or {}
        text=string.format('four native guards active; blocked equip=%d color=%d save_preset=%d equip_preset=%d',
            counts.ClothesEquip or 0,counts.ClothesModifyColor or 0,counts.ClothesSavePreset or 0,counts.ClothesEquipPreset or 0)
        local reads=status.reads or {}
        text=text..string.format('; read overlays roles=%d worn=%d color=%d owned=%d',status.read_overlay_roles or 0,reads.worn or 0,reads.color or 0,reads.owned or 0)
    end
    if text~=last_status then last_status=text;log(text) end
end
if type(package)~='table' or type(package.loadlib)~='function' then
    log('DISABLED: native library loading unavailable');return
end
local initialize,error=package.loadlib(dll,'luaopen_fd_clothing_guard')
if not initialize then log('DISABLED: '..tostring(error));return end
local status,why=request(initialize);report(status,why)
if not status then return end
local probe,probe_error=package.loadlib(dll,'fd_clothing_guard_probe')
if not probe then log('status probe unavailable: '..tostring(probe_error));return end
local cached_status,poll_checks=status,0
local published_payload=overlay_payload
local function guarded(mode)
    if mode=='poll' then
        poll_checks=poll_checks+1
        if cached_status and cached_status.ready==true and overlay_payload==published_payload and poll_checks<4 then
            return true,cached_status
        end
    end
    local current,current_error=request(probe)
    report(current,current_error)
    cached_status=current;published_payload=overlay_payload;poll_checks=0
    return current and current.ready==true,current
end
local notifications=dofile(directory..'notifications.lua').open(log)
local wardrobe,attempted_local
local unlocks={tick=function() end}
local appearance={tick=function() end}
local function start_local()
    if attempted_local then return end
    attempted_local=true
    local okay,result=pcall(function()
        return dofile(directory..'wardrobe.lua').open(directory,json,guarded,log,function(payload) overlay_payload=payload end,notifications,
            function() if appearance.invalidate then appearance.invalidate() end end)
    end)
    if not okay then log('local wardrobe unavailable; native guard remains active: '..tostring(result));return end
    wardrobe=result
    local unlock_ok,unlock_controller=pcall(function() return dofile(directory..'poses.lua').open(directory,json,log) end)
    if unlock_ok then unlocks=unlock_controller else log('pose/role candidate unavailable: '..tostring(unlock_controller)) end
    local appearance_ok,appearance_controller=pcall(function() return dofile(directory..'appearance.lua').open(directory,json,log,settings_discovery) end)
    if appearance_ok then appearance=appearance_controller else log('appearance candidate unavailable: '..tostring(appearance_controller)) end
    log('v0.8.16 loaded; settings discovery='..(settings_discovery and 'construction signals' or 'viewport/poll fallback')..'; reflected UI state reads; runtime performance needs confirmation')
end
if status.ready~=true then
    log('POSE/ROLE not initialized for this process: waiting for verified clothing isolation; previous pose-response files are stale')
end
local pending=false
local function queue(callback)
    if pending then return end
    pending=true
    local queued,queue_error=pcall(ExecuteInGameThread,function()
        local worked,problem=xpcall(callback,debug.traceback)
        pending=false
        if not worked then log('local wardrobe error; disk save kept: '..tostring(problem)) end
    end)
    if not queued then pending=false;log('game thread queue failed: '..tostring(queue_error)) end
end
local polls=0
LoopAsync(500,function()
    queue(function()
        if not wardrobe then
            local ready=guarded()
            if ready then start_local() end
            return
        end
        polls=polls+1
        if polls%10==0 then unlocks.tick() end
        wardrobe.tick()
        appearance.tick()
        notifications.tick(isolation_ready and unlocks.ready~=nil and unlocks.ready()
            and appearance.ready~=nil and appearance.ready())
    end)
    return false
end)
log('startup observer armed; local mutations wait for verified guards; no shortcuts')
