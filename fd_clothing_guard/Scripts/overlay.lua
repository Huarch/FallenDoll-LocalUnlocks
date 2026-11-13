-- Publish validated data to the SAME-process nonce probe, never execute saves.
local M={}
function M.open(storage,json,publish,log,directory)
    local arrays=dofile(directory..'arrays.lua')
    local overrides,names,consumed={}, {}, {}
    local dirty,catalog_time,payload=true,nil,nil
    local ingested_nonce
    local inverse={[0]=3,[1]=5,[2]=4,[3]=6,[4]=7,[5]=8,[6]=9,[7]=10,[8]=11,[9]=1,[10]=2,[11]=12,[12]=13,[13]=14,[14]=17,[15]=18}
    local function read(o,k) local ok,v=pcall(function() return o[k] end);if ok then return v end end
    local function text(v)
        if type(v)=='string' then return v end
        if v then local okay,result=pcall(function() return v:ToString() end);if okay then return result end end
    end
    local function encode(name,p)
        assert(type(name)=='string' and #name>0 and #name<=256 and not name:find('\0',1,true))
        assert(type(p.parts)=='table' and #p.parts<=19 and type(p.colors)=='table' and #p.colors<=256)
        local mask,bits=0,0
        for i,k in ipairs({'ApplyColorToAll','ApplyGlossinessToAll','CustomClothColor'}) do
            local v=(p.flags or {})[k]
            if v~=nil then assert(type(v)=='boolean');mask=mask+2^(i-1);if v then bits=bits+2^(i-1) end end
        end
        local out={string.pack('<I4',#name),name,string.pack('<I4I4I4',mask,bits,#p.parts)}
        local seen={}
        for _,part in ipairs(p.parts) do
            assert(type(part.good)=='number' and part.good>0 and part.good<=2147483647 and part.good%1==0)
            assert(type(part.type)=='number' and part.type>=0 and part.type<=18 and part.type%1==0 and not seen[part.type])
            local stat=part.stat or 0
            assert(type(stat)=='number' and stat>=0 and stat<=2 and stat%1==0)
            seen[part.type]=true;out[#out+1]=string.pack('<i4I4i4',part.good,part.type,stat)
        end
        out[#out+1]=string.pack('<I4',#p.colors)
        for _,group in ipairs(p.colors) do
            local kind=assert(inverse[group.part],'unsupported native dye part')
            assert(type(group.values)=='table' and #group.values<=128)
            out[#out+1]=string.pack('<I4I4',kind,#group.values)
            for _,v in ipairs(group.values) do
                assert(type(v.index)=='number' and v.index>=0 and v.index<=1024 and v.index%1==0)
                local c=assert(v.color);local floats={c.R,c.G,c.B,c.A,v.roughness or 0.3}
                for _,n in ipairs(floats) do assert(type(n)=='number' and n==n and math.abs(n)<1e10) end
                assert(#floats==5,'incomplete color')
                out[#out+1]=string.pack('<I4fffff',v.index,table.unpack(floats))
            end
        end
        return table.concat(out)
    end
    local function refresh()
        local now=os.time()
        if not catalog_time or now<catalog_time or now-catalog_time>=30 or not next(names) then
        catalog_time=now
        local okay,proxies=pcall(FindAllOf,'RolesSystemProxy')
        if okay and proxies then for _,proxy in pairs(proxies) do
            if proxy and proxy:IsValid() and not proxy:GetFullName():find('Default__',1,true) then
                local valid,rows=pcall(function() return proxy:GetAllRoles() end)
                if valid and rows then arrays.each(rows,function(row)
                    local id,name=read(row,'ID'),text(read(row,'Name'))
                    if type(id)=='number' and id%1==0 and id>=0 and type(name)=='string' and #name>0 and names[id]~=name then
                        names[id]=name;dirty=true
                    end
                end) end
            end
        end end
        end
        if not dirty then return false end
        local saved=storage.all();local records={};local sorted={}
        for id,name in pairs(names) do
            local key='role-id:'..id
            -- Preserve existing ID-based files; accept older named files too.
            local entry=saved[key] or saved['role:'..name]
            local profile=overrides[key] or overrides['role:'..name] or (entry and entry.current)
            if profile then
                local worked,record=pcall(encode,name,profile)
                if worked then sorted[#sorted+1]={name=name,data=record}
                else log('READ OVERLAY profile rejected; disk untouched: '..tostring(record)) end
            end
        end
        table.sort(sorted,function(a,b) return a.name<b.name end)
        assert(#sorted<=128,'too many local roles')
        for _,record in ipairs(sorted) do records[#records+1]=record.data end
        local current=string.pack('<I4I4',next(names) and 1 or 0,#records)..table.concat(records)
        dirty=false
        if current==payload then return false end
        payload=current;publish(current);return true
    end
    local function canonical(profile)
        local copy=json.decode(json.encode(profile))
        table.sort(copy.parts,function(a,b) return a.type<b.type end)
        local by_part={};for _,group in ipairs(copy.colors) do by_part[group.part]=group end
        copy.colors={};for _,group in pairs(by_part) do copy.colors[#copy.colors+1]=group end
        table.sort(copy.colors,function(a,b) return a.part<b.part end)
        return copy
    end
    local function read_captures(status)
        local file=io.open(directory..'wardrobe-capture.json','rb');if not file then return end
        local raw=file:read(2*1024*1024+1);file:close();if #raw>2*1024*1024 then return end
        local okay,data=pcall(json.decode,raw)
        if not okay or type(data)~='table' or data.schema~=1 or data.pid~=status.pid
            or data.process_created~=status.process_created or data.nonce~=status.nonce or type(data.roles)~='table' then return end
        return data.roles
    end
    local function ingest(status,replacements)
        if status.nonce==ingested_nonce then return end
        ingested_nonce=status.nonce
        local committed={}
        local captures=read_captures(status)
        if not captures then return end
        for _,entry in ipairs(captures) do
            if type(entry)=='table' and type(entry.name)=='string' and type(entry.sequence)=='string' then
                local seq=tonumber(entry.sequence)
                local id
                for role,name in pairs(names) do if name==entry.name then id=role;break end end
                if id and seq and seq>0 and seq<=9007199254740991 and seq>(consumed[entry.name] or 0) then
                    local worked,current,original=pcall(function()
                        local replacement=replacements and replacements[entry.name]
                        local c,o=canonical(replacement or entry.current),canonical(entry.original)
                        encode(entry.name,c);encode(entry.name,o);return c,o
                    end)
                    if worked then
                        local key='role-id:'..id
                        if not storage.get(key) and storage.get('role:'..entry.name) then key='role:'..entry.name end
                        consumed[entry.name]=seq
                        if storage.seed_original(key,original) and storage.put(key,current) then
                            committed[key]=current
                        else consumed[entry.name]=nil;log('manual native capture save failed; existing disk data kept') end
                    else log('manual native capture rejected; existing disk data kept: '..tostring(current)) end
                end
            end
        end
        return committed
    end
    return {refresh=refresh,ingest=ingest,preset_capture=function(status,name,slot)
            for _,entry in ipairs(read_captures(status) or {}) do
                local sequence=tonumber(entry.preset_sequence)
                if entry.name==name and entry.preset_slot==slot and sequence and sequence>0
                    and sequence<=9007199254740991 and sequence==tonumber(entry.sequence) then
                    local okay,profile=pcall(function()
                        local current=canonical(entry.current);encode(name,current);return current
                    end)
                    if okay then return profile,sequence end
                end
            end
        end,override=function(key,profile) overrides[key]=profile;dirty=true end,
        invalidate=function(catalog) dirty=true;if catalog then catalog_time=nil;names={} end end,
        name=function(id) return names[id] end,
        id=function(name)
            for id,value in pairs(names) do if value==name then return id end end
        end,
        profile=function(id) local name=names[id];return storage.get('role-id:'..id) or (name and storage.get('role:'..name)) end}
end
return M
