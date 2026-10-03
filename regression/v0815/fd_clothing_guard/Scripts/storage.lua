-- Data-only JSON storage. No saved file is executed as Lua.
local M={}
function M.open(path,json,log)
    local state={schema=1,roles={}}
    local writable=true
    local recovering=false
    local listener
    local function load(filename)
        local file=io.open(filename,'rb')
        if not file then return nil end
        local data=file:read(2*1024*1024+1); file:close()
        if #data>2*1024*1024 then return nil,'too large' end
        local ok,value=pcall(json.decode,data)
        if not ok or type(value)~='table' or value.schema~=1 or type(value.roles)~='table' then
            return nil,'invalid schema or JSON'
        end
        return value
    end
    local value,err=load(path)
    if value then state=value
    else
        local backup,backup_error=load(path..'.bak')
        if backup then state=backup;recovering=err~=nil;log('recovered local outfits from backup')
        elseif err or backup_error then
            writable=false;log('local save/backup invalid; kept untouched: '..tostring(err or backup_error))
        end
    end
    local function commit()
        if not writable then return false end
        local ok,data=pcall(json.encode,state)
        if not ok then log('JSON encode failed: '..tostring(data)); return false end
        if #data>2*1024*1024 then log('local save exceeds 2 MiB; prior save kept');return false end
        local file,why=io.open(path..'.tmp','wb')
        if not file then log('local save open failed: '..tostring(why)); return false end
        local wrote,reason=file:write(data); local flushed=file:flush(); local closed=file:close()
        if not wrote or not flushed or not closed then
            log('local save write/flush/close failed: '..tostring(reason)); return false
        end
        local old=io.open(path,'rb')
        local previous_path
        if old then
            old:close()
            previous_path=path..(recovering and '.invalid' or '.bak')
            if recovering then
                local collision=io.open(previous_path,'rb')
                if collision then collision:close();log('invalid-save archive exists; prior files kept');return false end
            else os.remove(previous_path) end
            local moved,problem=os.rename(path,previous_path)
            if not moved then log('local backup failed: '..tostring(problem)); return false end
        end
        local moved,problem=os.rename(path..'.tmp',path)
        if not moved then
            if previous_path then os.rename(previous_path,path) end
            log('local save replace failed: '..tostring(problem)); return false
        end
        recovering=false
        if listener then listener() end
        return true
    end
    local function role(key)
        if type(state.roles[key])~='table' then state.roles[key]={slots={}} end
        if type(state.roles[key].slots)~='table' then state.roles[key].slots={} end
        return state.roles[key]
    end
    return {
        all=function() return json.decode(json.encode(state.roles)) end,
        on_change=function(fn) listener=fn end,
        seed_original=function(key,snapshot)
            local entry=role(key)
            if entry.original~=nil then return true end
            local okay,copy=pcall(function() return json.decode(json.encode(snapshot)) end)
            if not okay then return false end
            entry.original=copy
            if commit() then return true end
            entry.original=nil;return false
        end,
        original=function(key)
            local entry=state.roles[key]
            return entry and entry.original and json.decode(json.encode(entry.original)) or nil
        end,
        seed_original_preset=function(key,slot,profile)
            local entry=role(key)
            if type(entry.original_slots)~='table' then entry.original_slots={} end
            local name=tostring(slot)
            if entry.original_slots[name]~=nil then return true end
            local okay,copy=pcall(function() return json.decode(json.encode(profile)) end)
            if not okay then return false end
            entry.original_slots[name]=copy
            if commit() then return true end
            entry.original_slots[name]=nil;return false
        end,
        get=function(key,slot)
            local entry=state.roles[key]
            if type(entry)~='table' then return nil end
            local value=slot~=nil and (type(entry.slots)=='table' and entry.slots[tostring(slot)]) or nil
            if slot==nil then value=entry.current end
            return value and json.decode(json.encode(value)) or nil
        end,
        put=function(key,snapshot,slot)
            local okay,copy=pcall(function() return json.decode(json.encode(snapshot)) end)
            if not okay then log('snapshot cannot be serialized; prior save kept');return false end
            local entry=role(key)
            local previous=entry.current
            local oldslot=slot~=nil and entry.slots[tostring(slot)] or nil
            entry.current=copy
            if slot~=nil then entry.slots[tostring(slot)]=copy end
            if commit() then return true end
            entry.current=previous
            if slot~=nil then entry.slots[tostring(slot)]=oldslot end
            return false
        end,
        writable=function() return writable end,
    }
end
return M
