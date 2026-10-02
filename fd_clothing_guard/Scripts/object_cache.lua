-- Short-lived object query results. Always revalidate objects before use.
local M={}
function M.open(seconds)
    local entries={}
    return {
        find=function(class)
            local now=os.time()
            local entry=entries[class]
            -- Empty results recover sooner when a new screen/actor appears.
            local lifetime=entry and next(entry.objects)==nil and math.min(seconds,1) or seconds
            if entry and now>=entry.time and now-entry.time<lifetime then
                local valid=true
                for _,object in pairs(entry.objects) do
                    local okay,alive=pcall(function() return object and object:IsValid() end)
                    if not okay or not alive then valid=false;break end
                end
                if valid then return entry.objects end
            end
            local okay,objects=pcall(FindAllOf,class)
            if not okay or type(objects)~='table' then entries[class]=nil;return nil end
            entries[class]={time=now,objects=objects}
            return objects
        end,
        invalidate=function() entries={} end,
    }
end
return M
