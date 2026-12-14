-- Loaded once after the pose guard. Native deployment events own all work;
-- no polling, actor discovery, keyboard shortcut, or hot reload is installed.
local M={}
function M.open(directory,log)
    local initialize,why=package.loadlib(directory..'fd_local_experiments_v01.dll','luaopen_fd_local_experiments')
    if not initialize then log('local experiment playback unavailable: '..tostring(why));return false end
    local path=directory..'local-experiments-status.txt'
    local prior=io.open(path,'rb')
    if prior then prior:close();local removed,problem=os.remove(path);if not removed then log('local experiment status could not be refreshed: '..tostring(problem));return false end end
    local okay,error=pcall(initialize)
    if not okay then log('local experiment playback initialization failed: '..tostring(error));return false end
    local file=io.open(path,'rb')
    local raw=file and file:read(2048) or '';if file then file:close() end
    local pid,ready,message=raw:match('^FD_LOCAL_EXP_1 (%d+) ([01]) ([^\r\n]+)')
    if not pid or ready~='1' then log('local experiment playback disabled: '..tostring(message or 'fresh native status unavailable'));return false end
    log('local experiment playback candidate initialized; temporary local stats; owned experiments retain their original network path')
    return true
end
return M
