-- UE4SS property arrays are TArray; UFunction return arrays are Lua tables
-- containing parameter wrappers. Consume each row inside its wrapper lifetime.
local M={}
local function read(value,key)
    local okay,result=pcall(function() return value[key] end)
    if okay then return result end
end
local function unwrap(value)
    local getter=read(value,'get')
    if type(getter)=='function' then return getter(value) end
    return value
end
function M.each(value,callback)
    if value==nil then return end
    local foreach=read(value,'ForEach')
    if type(foreach)=='function' then
        foreach(value,function(index,entry) callback(unwrap(entry),index) end)
    else
        assert(type(value)=='table','unsupported reflected array representation')
        for index,entry in ipairs(value) do callback(unwrap(entry),index) end
    end
end
return M
