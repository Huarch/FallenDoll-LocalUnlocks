-- Object query results with optional lifecycle invalidation. Revalidate before use.
local M={}
function M.open(seconds,empty_seconds)
    local entries={}
    if empty_seconds==nil then empty_seconds=seconds==false and 1 or math.min(seconds,1) end
    return {
        find=function(class)
            local now=os.time()
            local entry=entries[class]
            -- Empty results recover sooner when a new screen/actor appears.
            local lifetime=seconds
            if entry and next(entry.objects)==nil then lifetime=empty_seconds end
            if entry and now>=entry.time and (lifetime==false or now-entry.time<lifetime) then
                local valid=true
                for _,object in pairs(entry.objects) do
                    local okay,alive=pcall(function() return object and object:IsValid() end)
                    if not okay or not alive then valid=false;break end
                end
                if valid then return entry.objects end
            end
            local okay,objects=pcall(FindAllOf,class)
            if not okay then entries[class]=nil;return nil end
            -- UE4SS returns nil for a successful query with no matching objects.
            -- Cache that result; real query errors must remain retryable.
            if objects==nil then objects={} end
            if type(objects)~='table' then entries[class]=nil;return nil end
            entries[class]={time=now,objects=objects}
            return objects
        end,
        invalidate=function() entries={} end,
    }
end
return M
