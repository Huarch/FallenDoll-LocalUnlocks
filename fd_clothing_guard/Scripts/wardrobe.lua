-- Local-only appearance adapter. Loaded by the same Lua state as the native guard.
local M={}
function M.open(directory,json,guarded,log,publish,notifications,on_lifecycle)
notifications=notifications or dofile(directory..'notifications.lua').open(log)
local arrays=dofile(directory..'arrays.lua')
-- Actor creation and map signals invalidate this cache. Stable scenes need no
-- periodic global discovery, including classes with no live instances.
local objects=dofile(directory..'object_cache.lua').open(false,false)
local storage=dofile(directory..'storage.lua').open(directory..'../outfits.json',json,log)
local controller
local context
local overlay=dofile(directory..'overlay.lua').open(storage,json,publish,log,directory)
local function publish_local() overlay.invalidate();overlay.refresh();assert(guarded(),'read overlay/guard unavailable') end
storage.on_change(publish_local)
local local_owned=dofile(directory..'owned.lua').open(log,arrays)
local local_presets=dofile(directory..'presets.lua').open(log,arrays)
local reported_components={}
local function equivalent(a,b)
    if type(a)~=type(b) then return false end
    if type(a)=='number' then return math.abs(a-b)<0.0001 end
    if type(a)~='table' then return a==b end
    for k,v in pairs(a) do if not equivalent(v,b[k]) then return false end end
    for k in pairs(b) do if a[k]==nil then return false end end
    return true
end
local function read(o,key)
    local ok,value=pcall(function() return o[key] end)
    if ok then return value end
end
local function array(o,field,callback)
    local a=read(o,field)
    if a==nil then return end
    arrays.each(a,callback)
end
local function integer(n,lo,hi)
    return type(n)=='number' and n==math.floor(n) and n>=lo and n<=hi
end
local function finite(n)
    return type(n)=='number' and n==n and n>-1e10 and n<1e10
end
local function fn(name,manager,...)
    local f=StaticFindObject('/Script/Angelscript.A_PreviewCharacterManager:'..name)
    assert(f and f:IsValid(),'unavailable local operation '..name)
    return f(manager,...)
end
local function catalog(manager)
    local available,selected,types={}, {}, {}
    array(manager,'ClothingList',function(group)
        array(group,'Clothing',function(row)
            array(row,'Inclusion',function(part)
                local good,kind=read(part,'GoodID'),read(part,'Type')
                if integer(good,1,2147483647) and integer(kind,0,16) then
                    available[good]=kind; types[kind]=true
                    -- Preview overlays genuine equipped data for the same part.
                    if read(part,'IsPreviewing')==true then selected[kind]={good=good,type=kind,preview=true}
                    elseif read(part,'IsEquipped')==true and not (selected[kind] and selected[kind].preview) then
                        selected[kind]={good=good,type=kind}
                    end
                end
            end)
        end)
    end)
    return available,selected,types
end
local function suit_component(manager)
    local character=read(manager,'Character')
    -- Exact signed-cache GetSuitCom (301328) returns CachedSuitCom, or the
    -- actor's U_AC_Suit component. Read the same cache first.
    local cached=read(character,'CachedSuitCom')
    if cached and cached:IsValid() then return cached end
    local ok,value=pcall(function() return character:GetSuitCom() end)
    if ok and value and value:IsValid() then return value end
    -- Some AS getters are not reflected as UFunctions. Use the engine's
    -- reflected component query and require one component owned by this actor.
    local okay,result=pcall(function()
        if not character or not character:IsValid() then return nil end
        local class=StaticFindObject('/Script/Angelscript.U_AC_Suit')
        if not class or not class:IsValid() then return nil end
        local direct=character:GetComponentByClass(class)
        if direct and direct:IsValid() then return direct end
        local matches={}
        arrays.each(character:GetComponentsByClass(class),function(component)
            if component and component:IsValid() then
                local owner=component:GetOwner()
                if owner and owner:IsValid() and owner:GetAddress()==character:GetAddress() then
                    matches[#matches+1]=component
                end
            end
        end)
        if #matches==1 then return matches[1] end
    end)
    if okay then return result end
    local address=character and character:IsValid() and character:GetAddress()
    if address and not reported_components[address] then
        reported_components[address]=true
        log('component reflection unavailable; preserving clothing/color capture: '..tostring(result))
    end
end
local function snapshot(manager,observed)
    local available,selected
    if observed then available,selected=observed.available,observed.selected
    else available,selected=catalog(manager) end
    if next(available)==nil then return nil end
    local parts={}
    for kind=0,16 do
        local part=selected[kind]
        if part then parts[#parts+1]={type=kind,good=part.good} end
    end
    local colors_by_type={}
    for _,field in ipairs({'EquippedClothesColors','PreviewClothesColors'}) do
        array(manager,field,function(row)
            local part=read(row,'ApparelPart')
            if not integer(part,0,255) then return end
            local indices,colors,roughness={}, {}, {}
            array(row,'CustomColorIndex',function(n) indices[#indices+1]=n end)
            array(row,'CustomColor',function(c)
                colors[#colors+1]={R=read(c,'R'),G=read(c,'G'),B=read(c,'B'),A=read(c,'A')}
            end)
            array(row,'CustomColorRoughness',function(n) roughness[#roughness+1]=n end)
            local values={}
            for i,index in ipairs(indices) do
                local color,gloss=colors[i],roughness[i]
                if integer(index,0,1024) and color and finite(color.R) and finite(color.G)
                    and finite(color.B) and finite(color.A) then
                    values[#values+1]={index=index,color=color,roughness=finite(gloss) and gloss or nil}
                end
            end
            colors_by_type[part]={part=part,values=values}
        end)
    end
    local colors={}
    for part=0,255 do if colors_by_type[part] then colors[#colors+1]=colors_by_type[part] end end
    local flags={}
    local com=suit_component(manager)
    if com then
        for _,field in ipairs({'ApplyColorToAll','ApplyGlossinessToAll','CustomClothColor'}) do
            local value=read(com,field)
            if type(value)=='boolean' then flags[field]=value end
        end
    end
    return {parts=parts,colors=colors,flags=flags}
end
local function validate(profile,available)
    if type(profile)~='table' or type(profile.parts)~='table' or #profile.parts>17
        or type(profile.colors)~='table' or #profile.colors>256 then return false end
    local seen={}
    for _,part in ipairs(profile.parts) do
        if type(part)~='table' or not integer(part.good,1,2147483647)
            or not integer(part.type,0,16) or available[part.good]~=part.type or seen[part.type] then return false end
        seen[part.type]=true
    end
    for _,group in ipairs(profile.colors) do
        if type(group)~='table' or not integer(group.part,0,255) or type(group.values)~='table'
            or #group.values>128 then return false end
        for _,value in ipairs(group.values) do
            if type(value)~='table' or not integer(value.index,0,1024) or type(value.color)~='table'
                or not finite(value.color.R) or not finite(value.color.G) or not finite(value.color.B)
                or not finite(value.color.A) or (value.roughness~=nil and not finite(value.roughness)) then return false end
        end
    end
    if type(profile.flags)~='table' then return false end
    for k,v in pairs(profile.flags) do
        if not ({ApplyColorToAll=true,ApplyGlossinessToAll=true,CustomClothColor=true})[k]
            or type(v)~='boolean' then return false end
    end
    return true
end
local function load_local(manager,profile)
    assert(guarded(),'native clothing guard not ready; no restore attempted')
    assert(local_owned.apply(manager,read(manager,'UICostume')),'local clothing catalogue unavailable')
    local available,_,types=catalog(manager)
    assert(validate(profile,available),'saved outfit is invalid or its clothing is unavailable; file kept')
    -- This public UFunction is present in the LIVE exact-build reflection.
    -- It reads the three native overlays and runs the signed game's complete
    -- suit/customization/color application path. No unreflected AS internals.
    local operation=StaticFindObject('/Script/Angelscript.A_PreviewCharacterManager:OnRolePresetEquipped')
    assert(operation and operation:IsValid(),'public restore callback unavailable')
    local value=assert(context(manager),'restore role not ready')
    assert(type(value.role_name)=='string' and #value.role_name>0,'restore role name unavailable')
    overlay.override(value.key,profile)
    local okay,problem=pcall(function() publish_local();notifications.quiet(manager,operation,value.role_name) end)
    overlay.override(value.key,nil)
    if not okay then publish_local();error(problem) end
    -- Verify runtime flags before permitting an automatic overwrite of a save.
    local actual=snapshot(manager)
    assert(actual and equivalent(actual.parts,profile.parts),'local restore state does not match; automatic save paused')
    for name,value in pairs(profile.flags) do
        assert(actual.flags[name]==value,'restored color flag does not match: '..name)
    end
    for _,group in ipairs(profile.colors) do
        local match
        for _,observed in ipairs(actual.colors) do if observed.part==group.part then match=observed end end
        for _,value in ipairs(group.values) do
            local found
            for _,observed in ipairs(match and match.values or {}) do
                if observed.index==value.index then found=observed end
            end
            assert(found and equivalent(found.color,value.color)
                and (value.roughness==nil or equivalent(found.roughness,value.roughness)),
                'restored color does not match; automatic save paused')
        end
    end
    return actual
end
local function each(classes,actors,callback)
    local seen={}
    for _,class in ipairs(classes) do
        local found=objects.find(class)
        if found then
            for _,o in pairs(found) do
                if o and o:IsValid() then
                    local name,addr=o:GetFullName(),o:GetAddress()
                    if not seen[addr] and not name:find('Default__',1,true)
                        and (name:find('/Engine/Transient',1,true)
                            or (actors and name:find(':PersistentLevel.',1,true))) then
                        seen[addr]=true; callback(o,name,addr)
                    end
                end
            end
        end
    end
end
local managers={'A_PreviewCharacterManager'}
context=function(manager)
    local active=read(manager,'IsActived')
    if active==false then return nil,'manager inactive' end
    local character,ui=read(manager,'Character'),read(manager,'UICostume')
    if not character or not character:IsValid() then return nil,'Character absent' end
    local component=suit_component(manager)
    -- Clothing state and dye arrays belong to the manager. An unavailable
    -- optional AS component getter must not disable automatic capture.
    local open=read(manager,'CharacterUIIsOpened')==true
    local role
    local role_name
    local world=manager:GetWorld()
    if not world or not world:IsValid() then return nil,'manager world unavailable' end
    local world_address=world:GetAddress()
    local rooms=objects.find('ChangeRoomManagerBase')
    local matched=0
    if rooms then
        for _,room in pairs(rooms) do
            if room and room:IsValid() and not room:GetFullName():find('Default__',1,true)
                and room:GetWorld():GetAddress()==world_address then
                local okay,displayed=pcall(function() return room.DisplayedRole end)
                local id=okay and displayed and read(displayed,'ID')
                if integer(id,0,2147483647) then
                    role=id;matched=matched+1
                    local raw=read(displayed,'Name')
                    if type(raw)=='string' then role_name=raw
                    elseif raw then
                        local okay,text=pcall(function() return raw:ToString() end)
                        if okay and type(text)=='string' then role_name=text end
                    end
                end
            end
        end
    end
    if matched>1 then return nil,'multiple displayed-role sources' end
    -- This native displayed-role query also works after the wardrobe closes.
    -- If reflection cannot provide it, use the verified UI/actor association
    -- only while the wardrobe is open; never guess a closed-screen role.
    if matched==0 then
        if not open or not ui or not ui:IsValid() then return nil,'native role source absent while UI closed' end
        local actor=read(ui,'Character')
        if not actor or not actor:IsValid() or actor:GetAddress()~=character:GetAddress() then return nil,'UI Character does not match preview actor' end
        role=read(ui,'CurrRole')
    elseif open then
        if not ui or not ui:IsValid() or read(ui,'CurrRole')~=role then return nil,'UI/native role mismatch' end
    end
    if not integer(role,0,2147483647) then return nil,'role ID unreadable' end
    role_name=role_name or overlay.name(role)
    local available,selected=catalog(manager)
    if not next(available) then return nil,'ClothingList empty or unreflected' end
    local ids={}
    for id,kind in pairs(available) do ids[#ids+1]=tostring(id)..':'..tostring(kind) end
    table.sort(ids)
    local slot=read(manager,'CheckedSlotIndex')
    if not integer(slot,0,100) then slot=0 end
    -- The native cloud clothing API itself identifies a role by Name. This
    -- remains stable when the model is recreated and does not need an AS enum.
    local key='role-id:'..tostring(role)
    if type(role_name)=='string' and not storage.get(key) and storage.get('role:'..role_name) then key='role:'..role_name end
    return {key=key,role_name=role_name,open=open,slot=slot,catalog={available=available,selected=selected},token=key..'|'..character:GetAddress()
        ..'|'..tostring(component and component:GetAddress() or 0)..'|'..tostring(open)..'|'..table.concat(ids,',')}
end
controller=dofile(directory..'controller.lua').open(storage,load_local,log)
-- Canonical EClothesType -> E_EnumSuitPart from ClothingTypeToSuitType in
-- this exact signed cache (record 4879728); no filename or ordinal inference.
local color_part={[0]=9,[1]=9,[2]=10,[3]=0,[4]=2,[5]=1,[6]=3,[7]=4,[8]=5,[9]=6,
    [10]=7,[11]=8,[12]=11,[13]=12,[14]=13,[15]=9,[16]=9}
local function original_preset(manager,value)
    assert(type(value.role_name)=='string' and #value.role_name>0,'original preset role identity unavailable')
    local available=catalog(manager)
    local proxies=FindAllOf('RolesSystemProxy') or {}
    local found,found_owner
    for _,proxy in pairs(proxies) do
        if proxy and proxy:IsValid() and not proxy:GetFullName():find('Default__',1,true) then
            local okay,rows=pcall(function() return proxy:GetClothesPresetPlans(value.role_name) end)
            if okay and rows then
                arrays.each(rows,function(plan)
                    if read(plan,'Index')==value.slot then
                        assert(not found,'ambiguous original preset source/slot')
                        found=plan;found_owner=rows
                    end
                end)
            end
        end
    end
    assert(found and found_owner,'no readable original or local preset in this slot')
    local profile={parts={},colors={},flags={}}
    local by_type={}
    array(found,'WornClothes',function(row)
        local id=read(row,'ID')
        assert(integer(id,1,2147483647) and available[id]~=nil,'original preset clothing unavailable')
        local kind=available[id]
        assert(not by_type[kind],'duplicate clothing part in original preset')
        by_type[kind]={type=kind,good=id}
    end)
    for kind=0,16 do if by_type[kind] then profile.parts[#profile.parts+1]=by_type[kind] end end
    -- Native reflected names are WornClothes/Appearance/ClothesColors. The
    -- cache conversion exposes Type/IndexArray/ColorArray/RoughnessArray.
    local native=read(found,'ClothesColors')
    assert(native,'original preset colors unavailable; refusing an incomplete restore')
    local wrapped=read(native,'Colors') or read(native,'ClothesColors')
    local rows=wrapped or native
    arrays.each(rows,function(row)
        local kind=read(row,'Type')
        local indices,colors,roughness={}, {}, {}
        array(row,'IndexArray',function(n) indices[#indices+1]=n end)
        array(row,'ColorArray',function(c)
            colors[#colors+1]={R=read(c,'R'),G=read(c,'G'),B=read(c,'B'),A=read(c,'A')}
        end)
        array(row,'RoughnessArray',function(n) roughness[#roughness+1]=n end)
        if #indices>0 then
            assert(color_part[kind]~=nil,'unsupported original color part')
            local group={part=color_part[kind],values={}}
            for i,index in ipairs(indices) do
                group.values[#group.values+1]={index=index,color=colors[i],roughness=roughness[i]}
            end
            profile.colors[#profile.colors+1]=group
        end
    end)
    for native_name,field in pairs({bApplyToAll='ApplyColorToAll',
            bApplyGlossinessToAll='ApplyGlossinessToAll',bCustomClothColor='CustomClothColor'}) do
        local flag=read(native,native_name)
        if flag==nil then flag=read(found,native_name) end
        if flag~=nil then assert(type(flag)=='boolean','original preset color flag invalid');profile.flags[field]=flag end
    end
    assert(validate(profile,available),'original preset has invalid reflected data; save kept')
    assert(storage.seed_original_preset(value.key,value.slot,profile),'cannot archive original preset')
    return profile
end
local ui_ready={}
local update_local_buttons
local function ui_action(action,ui,button)
    objects.invalidate()
    if not guarded() then return end
    each(managers,true,function(manager,_,addr)
        local page=read(manager,'UICostume')
        if not page or not page:IsValid() or page:GetAddress()~=ui:GetAddress() then return end
        local expected=read(ui,action=='load' and 'Btn_Reset' or 'Btn_Save')
        if not expected or not expected:IsValid() or expected:GetAddress()~=button:GetAddress() then return end
        local value=context(manager)
        if not value or not value.open then return end
        if action=='auto' then
            if not controller.can_save(addr,value.token) then return end
            local current=snapshot(manager)
            if current and storage.put(value.key,current) then
                controller.capture(addr,value,current)
                log('LOCAL AUTO SAVED after clothing event role='..value.key)
            end
            return
        end
        if action=='save' then
            if not controller.can_save(addr,value.token) then
                log('preset save paused while role/model is loading or restore is blocked');return
            end
            local current=snapshot(manager)
            if current and storage.put(value.key,current,value.slot) then
                controller.capture(addr,value,current)
                log('ORIGINAL UI -> LOCAL PRESET SAVED role='..value.key..' slot='..value.slot)
                notifications.context(manager)
                notifications.preset_saved(value.key..'|'..value.slot)
                update_local_buttons(manager,value,addr)
            end
        else
            local saved=storage.get(value.key,value.slot)
            if not saved then
                local okay,result=pcall(original_preset,manager,value)
                if not okay then
                    -- An empty slot is not a failed model restore. Keep the
                    -- current outfit and active controller so Save still works.
                    log('LOCAL PRESET not available role='..value.key..' slot='..value.slot..'; current outfit kept: '..tostring(result))
                    update_local_buttons(manager,value,addr)
                    return
                end
                saved=result
            end
            local okay,result=pcall(function()
                return load_local(manager,saved)
            end)
            if not okay then
                controller.block(addr,value)
                log('UI PRESET LOAD FAILED; original/local saves kept: '..tostring(result));return
            end
            -- Establish the resulting state without replaying the previous
            -- current outfit on the following polling tick.
            if storage.put(value.key,result) then
                controller.reset()
                log('ORIGINAL UI -> LOCAL PRESET LOADED role='..value.key..' slot='..value.slot)
                notifications.context(manager)
                notifications.preset_loaded(value.key..'|'..value.slot)
            else
                controller.block(addr,value)
                log('UI preset load not persisted; automatic overwrite paused')
            end
        end
    end)
end
local reload_reason
local events=dofile(directory..'events.lua').open(log,ui_action,function(reason)
    objects.invalidate();overlay.invalidate(true);reload_reason=reason
    if on_lifecycle then on_lifecycle() end
end)
update_local_buttons=function(manager,value,addr)
    if not ui_ready[addr] or not value.open or not controller.can_save(addr,value.token) or not storage.writable() then return end
    local ui=read(manager,'UICostume')
    local_presets.apply(ui,value.slot,storage.get(value.key,value.slot)~=nil)
end
-- Room actors are rebuilt from a different pipeline than wardrobe previews.
-- Scope to this local CustomManager's initialized avatar; never select other
-- room players by model or overwrite any game save/replicated character data.
local room_states={}
local function restore_room()
    local seen={}
    each({'A_CustomManager'},true,function(manager,_,addr)
        seen[addr]=true
        local avatar=read(manager,'PlayerAvatar')
        if not avatar or not avatar:IsValid() or read(avatar,'bAvatarHasInitialized')~=true
            or read(manager,'InHMode')==true then room_states[addr]=nil;return end
        notifications.context(manager)
        local data=read(avatar,'AvatarData')
        local id=read(data,'RoleId') -- exact live F_AvatarData property, offset 0
        local name=integer(id,0,2147483647) and overlay.name(id)
        local profile=name and overlay.profile(id)
        local com=read(avatar,'AC_Suit')
        if not profile or not com or not com:IsValid() or read(com,'InitSuitCompleted')~=true then
            room_states[addr]=nil;return
        end
        local panel=read(manager,'CustomWidget')
        if panel and panel:IsValid() then
            local okay,visible=pcall(function() return panel:IsVisible() end)
            if okay and visible then room_states[addr]=nil;return end
        end
        -- Don't apply during an open wardrobe edit or to a preview model.
        local editing=false
        each(managers,true,function(preview)
            if read(preview,'CharacterUIIsOpened')==true then editing=true end
        end)
        if editing then room_states[addr]=nil;return end
        local token=name..'|'..avatar:GetAddress()..'|'..com:GetAddress()..'|'..json.encode(profile)
        local suit=read(com,'CurrentSuitID')
        local state=room_states[addr]
        if not state or state.token~=token then state={token=token,suit=suit,stable=1};room_states[addr]=state;return end
        if state.suit~=suit then state.suit=suit;state.stable=1;state.applied=false;return end
        state.stable=state.stable+1
        if state.stable<3 or state.applied or state.failed then return end
        local okay,problem=pcall(function()
            assert(guarded(),'room restore guard unavailable')
            local operation=StaticFindObject('/Script/Angelscript.A_CustomManager:OnRolePresetEquipped')
            assert(operation and operation:IsValid(),'reflected room outfit callback unavailable')
            -- Exact-cache callback reads worn items/colors, changes the actual
            -- avatar plus selected female. Its clothing writes go through the
            -- guarded APIs; RefreshAvatarData is empty in this signed build.
            notifications.quiet(manager,operation,name)
        end)
        if okay then
            state.applied=true;state.suit=read(com,'CurrentSuitID')
            log('ROOM RESTORE REQUESTED local role=role-id:'..id..'; avatar and selected room model; visual result needs runtime confirmation')
        else state.failed=true;log('ROOM RESTORE FAILED; local file kept: '..tostring(problem)) end
    end)
    for addr in pairs(room_states) do if not seen[addr] then room_states[addr]=nil end end
end
local waiting_reported=false
local reasons={}
local function tick(action)
    overlay.refresh()
    local ready,status=guarded(reload_reason and 'operation' or 'poll')
    if not ready then return end
    for key,current in pairs(overlay.ingest(status) or {}) do controller.synchronize(key,current) end
    if reload_reason then
        controller.reload()
        room_states={}
        log('local restore requested after '..reload_reason)
        reload_reason=nil
    end
    local seen,count={},0
    each(managers,true,function(manager,_,addr)
        seen[addr]=true
        local okay,value,reason=pcall(context,manager)
        if not okay then reason=tostring(value);value=nil end
        if not value and reasons[addr]~=reason then
            reasons[addr]=reason
            log('context waiting '..manager:GetFullName()..': '..tostring(reason)
                ..'; IsActived='..tostring(read(manager,'IsActived'))
                ..'; CharacterUIIsOpened='..tostring(read(manager,'CharacterUIIsOpened')))
        elseif value then reasons[addr]=nil end
        if value then count=count+1 end
        local ui=read(manager,'UICostume')
        if value then notifications.context(manager);local_owned.apply(manager,ui,value.catalog.available) end
        controller.observe(addr,value,value and snapshot(manager,value.catalog),manager,action)
        -- Do not construct/bind UI observers while player data or the wardrobe
        -- is loading. Context must be open and the controller fully settled.
        ui_ready[addr]=value and value.open and controller.can_save(addr,value.token)
            and ui and ui:IsValid() and events.bind(ui) or false
        if value then
            update_local_buttons(manager,value,addr)
            if value.open then
                if read(ui,'IsShowUnownedCloth')==false then
                    local f=StaticFindObject('/Script/Angelscript.U_UICostume:EventBind_Button_ShowCloth_OnClicked')
                    if f and f:IsValid() then f(ui) end
                end

            end
        end
    end)
    controller.forget_missing(seen)
    restore_room()
    if count==0 and not waiting_reported then
        local found=0
        for _ in pairs(seen) do found=found+1 end
        log('waiting for preview context; manager instances='..found..'; individual reasons logged above')
    end
    waiting_reported=count==0
end
return {
    tick=function() tick() end,
}
end
return M
