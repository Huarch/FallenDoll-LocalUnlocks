-- Per-manager transition controller. Never sample a new role into an old save.
local M={}
local function fingerprint(value)
    if type(value)~='table' then return type(value)..':'..tostring(value) end
    local keys={}
    for key in pairs(value) do keys[#keys+1]=key end
    table.sort(keys,function(a,b) return tostring(a)<tostring(b) end)
    local out={}
    for _,key in ipairs(keys) do out[#out+1]=tostring(key)..'='..fingerprint(value[key]) end
    return '{'..table.concat(out,';')..'}'
end
function M.open(storage,apply,log)
    local sessions={}
    local function flush(session,slot)
        if not session or session.phase~='active' or not session.last then return false end
        if storage.put(session.key,session.last,slot) then
            session.dirty=false
            log('LOCAL SAVED role='..session.key..(slot~=nil and ' slot='..slot or ''))
            return true
        end
        return false
    end
    return {
        can_save=function(id,token)
            local session=sessions[id]
            return session and session.token==token and session.phase=='active'
        end,
        save_blocked=function(id,token)
            local session=sessions[id]
            return session and session.token==token and session.phase=='blocked'
        end,
        capture=function(id,context,current)
            local session=sessions[id]
            if session and session.token==context.token and session.phase=='active' then
                session.last=current;session.signature=fingerprint(current);session.dirty=false
            end
        end,
        synchronize=function(key,current)
            for _,session in pairs(sessions) do
                if session.key==key then
                    session.last=current;session.signature=fingerprint(current);session.dirty=false
                end
            end
        end,
        block=function(id,context)
            sessions[id]={key=context.key,token=context.token,phase='blocked'}
        end,
        observe=function(id,context,current,manager,action)
            local session=sessions[id]
            if not context or not current then
                if session then if session.dirty then flush(session) end;sessions[id]=nil end
                return
            end
            if not session or session.token~=context.token then
                if session and session.dirty then flush(session) end
                session={key=context.key,token=context.token,phase='settling',samples=0}
                sessions[id]=session
                log('role transition; waiting for stable model/catalog role='..context.key)
            end
            local signature=fingerprint(current)
            -- A late cloud/model refresh can replace clothing on the SAME
            -- actor while the wardrobe is closed. Do not treat that baseline
            -- as a user's local edit or flush it over the isolated file.
            if session.phase=='active' and not context.open and signature~=session.signature
                and storage.get(context.key) then
                session.phase='settling';session.samples=0;session.sample=nil;session.dirty=false
                log('closed-screen clothing refresh; restoring local role='..context.key)
            end
            if session.phase=='settling' then
                if signature==session.sample then session.samples=session.samples+1
                else session.sample=signature;session.samples=1 end
                local saved=storage.get(context.key)
                -- Lobby preview managers may exist for only one useful pass.
                -- A role with both an immutable original archive and a current
                -- local profile is already verified, so restore it on the first
                -- valid model instead of waiting for three polling samples.
                local early=saved~=nil and storage.original(context.key)~=nil
                    and session.samples==1 and action=='lifecycle'
                if not early and session.samples<3 then
                    if action then log('local operation waiting for role/model to settle') end
                    return
                end
                if not storage.seed_original(context.key,current) then
                    session.phase='blocked'
                    log('original-outfit archive unavailable; automatic overwrite paused role='..context.key)
                    return
                end
                if saved then
                    local okay,actual=pcall(apply,manager,saved)
                    if not okay then
                        if early then
                            -- The manager/model can still be constructing. Keep
                            -- the session settling and retry at the normal third
                            -- stable sample before treating this as a hard error.
                            log('local restore waiting for ready model role='..context.key)
                            return
                        end
                        session.phase='blocked'
                        log('RESTORE FAILED role='..context.key..'; disk save preserved; autosave paused: '..tostring(actual))
                        return
                    end
                    current=actual;signature=fingerprint(current)
                    log('LOCAL RESTORED role='..context.key)
                end
                session.phase='active';session.last=current;session.signature=signature
                session.dirty=saved==nil
                -- Persist a first stable outfit without waiting for another switch.
                if session.dirty then flush(session) end
            end
            if session.phase=='blocked' then
                if action~='load' then return end
                -- Only explicit local load retries a failed restore for this model.
            end
            if action=='load' then
                local saved=storage.get(context.key,context.slot)
                if not saved then log('no local preset role='..context.key..' slot='..context.slot);return end
                local okay,actual=pcall(apply,manager,saved)
                if not okay then
                    session.phase='blocked'
                    log('RESTORE FAILED role='..context.key..'; disk save preserved: '..tostring(actual));return
                end
                current=actual;signature=fingerprint(current)
                session.phase='active'
                log('LOCAL PRESET LOADED role='..context.key..' slot='..context.slot)
            end
            if signature~=session.signature then
                session.last=current;session.signature=signature;session.dirty=true
            end
            -- Closed wardrobe reapplication cannot overwrite a local profile.
            if action=='save' and context.open then flush(session,context.slot)
            elseif session.dirty and context.open then flush(session) end
        end,
        forget_missing=function(seen)
            for id,session in pairs(sessions) do
                if not seen[id] then
                    if session.dirty then flush(session) end
                    sessions[id]=nil
                end
            end
        end,
        reload=function()
            for _,session in pairs(sessions) do
                if session.dirty then flush(session) end
                session.phase='settling';session.samples=0;session.sample=nil;session.dirty=false
            end
        end,
        reset=function() sessions={} end,
    }
end
return M
