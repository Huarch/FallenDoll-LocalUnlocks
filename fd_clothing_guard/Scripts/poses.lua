-- Native local result copies. No purchases, research, grants, or account writes.
local M={}
function M.open(directory,json,log)
    local identity,serial,last
    local function request(native)
        serial=(serial or 0)+1
        local nonce=tostring(os.time())..'-pose-'..serial..'-'..tostring({}):gsub('[^%w]','')
            ..'-'..math.random(0,2147483647)..'-'..math.random(0,2147483647)
        local file,error=io.open(directory..'pose-request.txt','wb')
        if not file then return nil,error end
        local wrote,write_error=file:write(nonce);file:close()
        if not wrote then return nil,write_error end
        local okay,problem=pcall(native)
        if not okay then return nil,problem end
        file=io.open(directory..'pose-response.json','rb')
        if not file then return nil,'pose native response missing' end
        local raw=file:read(16385);file:close()
        if #raw>16384 then return nil,'pose native response oversized' end
        local decoded,status=pcall(json.decode,raw)
        if not decoded or type(status)~='table' or status.schema~=1 or status.nonce~=nonce
            or type(status.ready)~='boolean' or status.version~='0.4.0-startup-recovery-candidate' or type(status.pid)~='number'
            or status.pid<1 or status.pid%1~=0
            or type(status.process_created)~='string' or not status.process_created:match('^%d+$') then return nil,'pose native response invalid or stale' end
        if status.retryable==true then
            if status.ready==true or status.exe_sha256~='290760a7b8c57d4a841fb3484f3159aec8f3164cb9a797e185c60f851b51f57d'
                or status.error~='pose_hook_batch_rolled_back_retry_pending'
                or type(status.install_attempts)~='number' or status.install_attempts<1 or status.install_attempts>=8 or status.install_attempts%1~=0 then
                return nil,'pose pending startup response invalid'
            end
        end
        if status.ready==true then
            if status.exe_sha256~='290760a7b8c57d4a841fb3484f3159aec8f3164cb9a797e185c60f851b51f57d'
                or status.catalogue_cards~=604 or status.role_catalogue_count~=10 then return nil,'pose build mismatch' end
            for _,key in ipairs({'owned_reads','client_reads','blocked_research','blocked_virtual_read','role_reads','role_unlock_checks','blocked_premium_rewards','blocked_role_requests','local_role_reads','local_role_notifications','role_set_entries','role_set_forwarded','role_set_unresolved'}) do
                local n=status[key]
                if type(n)~='number' or n<0 or n%1~=0 then return nil,'pose counter invalid' end
            end
            if type(status.local_control_role_id)~='number' or status.local_control_role_id%1~=0 then return nil,'local control role invalid' end
        end
        local current=tostring(status.pid)..':'..status.process_created
        if identity and current~=identity then return nil,'pose process identity changed' end
        identity=current
        return status
    end
    local function report(status,why)
        local message
        if status and status.retryable==true then message='POSE/ROLE WAITING: clean startup retry attempt='..status.install_attempts..' phase='..tostring(status.install_phase)..' index='..tostring(status.install_index)..' status='..tostring(status.install_status)
        elseif not status or status.ready~=true then message='POSE/ROLE DISABLED: '..tostring(why or (status and status.error))
        else message=string.format('POSE/ROLE candidate active: cards=604 roles=10; reads owned=%d client=%d roles=%d unlock_checks=%d; isolated research=%d read=%d premium_rewards=%d role_requests=%d; local_control_role=%d reads=%d notifications=%d; setter entries=%d forwarded=%d unresolved=%d',
            status.owned_reads,status.client_reads,status.role_reads,status.role_unlock_checks,status.blocked_research,status.blocked_virtual_read,status.blocked_premium_rewards,status.blocked_role_requests,status.local_control_role_id,status.local_role_reads,status.local_role_notifications,status.role_set_entries,status.role_set_forwarded,status.role_set_unresolved) end
        if message~=last then last=message;log(message) end
    end
    local initialize,why=package.loadlib(directory..'fd_pose_unlock_v04.dll','luaopen_fd_pose_unlock')
    if not initialize then report(nil,why);return {tick=function() end,ready=function() return false end} end
    local status,error=request(initialize);report(status,error)
    if not status or (status.ready~=true and status.retryable~=true) then return {tick=function() end,ready=function() return false end} end
    local probe,probe_error=package.loadlib(directory..'fd_pose_unlock_v04.dll','fd_pose_unlock_probe')
    if not probe then report(nil,probe_error);return {tick=function() end,ready=function() return false end} end
    local ready=status.ready==true
    return {ready=function() return ready end,tick=function() local current,problem=request(probe);ready=current~=nil and current.ready==true;report(current,problem) end}
end
return M
