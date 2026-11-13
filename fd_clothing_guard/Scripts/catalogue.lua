-- One catalogue per process, read from the game's loaded experiment definitions.
-- Construction signals invalidate discovery while waiting; successful results
-- are immutable and require no subsequent object or row scans.
local M={}
function M.open(discovery,log)
    local payload,count,last_reason
    local function report(reason)
        if reason~=last_reason then last_reason=reason;log('EXPERIMENT CATALOGUE '..reason) end
    end
    local function valid(value)
        local okay,result=pcall(function() return value and value:IsValid() end)
        return okay and result==true
    end
    local function integer(value)
        return type(value)=='number' and value%1==0 and value>0 and value<=2147483647
    end
    local function text(value)
        if type(value)=='string' then return value end
        return value and value:ToString()
    end
    local function read_table(data_table)
        local name=text(data_table:GetFName())
        if name~='DT_HAnimCard' and name~='HM_TableAnimCard' then return nil end
        local full=data_table:GetFullName()
        if not full:find('/Game/',1,true) then return nil end
        local structure=data_table:GetRowStruct()
        assert(valid(structure) and text(structure:GetFName())=='HM_DataAnimCard',
            'experiment definition structure unavailable')
        local ids,seen,rows,placeholders={},{},0,0
        data_table:ForEachRow(function(key,row)
            rows=rows+1;assert(rows<=100000,'experiment definition table oversized')
            local id,animation=row.ID,row.AnimID
            assert(integer(id) and tonumber(text(key))==id,'experiment definition ID mismatch')
            assert(type(animation)=='number' and animation%1==0 and animation>=0 and animation<=2147483647,
                'experiment animation reference invalid')
            assert(not seen[id],'duplicate experiment definition');seen[id]=true
            if animation>0 then ids[#ids+1]=id else placeholders=placeholders+1 end
        end)
        assert(#ids>0,'experiment definitions not loaded')
        table.sort(ids)
        local encoded={string.pack('<I4',#ids)}
        for _,id in ipairs(ids) do encoded[#encoded+1]=string.pack('<i4',id) end
        return table.concat(encoded),#ids,rows,placeholders
    end
    return {payload=function()
        if payload then return payload,count end
        local objects=discovery.find('DataTable')
        if not objects then report('waiting for data table discovery');return nil end
        local failure
        for _,table in pairs(objects) do
            if valid(table) then
                local okay,encoded,n,rows,placeholders=pcall(read_table,table)
                if okay and encoded then
                    payload,count=encoded,n
                    report(string.format('loaded %d experiments from %d definition rows; %d entries have no animation; cached for this process',n,rows,placeholders))
                    return payload,count
                elseif not okay then failure=encoded end
            end
        end
        report(failure and ('waiting: '..tostring(failure)) or 'waiting for loaded experiment definitions')
        return nil
    end}
end
return M
