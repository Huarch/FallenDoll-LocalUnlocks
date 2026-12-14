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
    if key=='UICostume' or key=='CheckedSlotIndex' then
        local okay,com=pcall(function() return o.CostumeCom end)
        if okay and com then
            local worked,value=pcall(function() if com:IsValid() then return com[key] end end)
            if worked and value~=nil then return value end
        end
    end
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
                if integer(good,1,2147483647) and integer(kind,0,18) then
                    available[good]=kind; types[kind]=true
                    -- Preview overlays genuine equipped data for the same part.
                    if read(part,'IsPreviewing')==true then selected[kind]={good=good,type=kind,preview=true,source=part}
                    elseif read(part,'IsEquipped')==true and not (selected[kind] and selected[kind].preview) then
                        selected[kind]={good=good,type=kind,source=part}
                    end
                end
            end)
        end)
    end)
    return available,selected,types
end
local function suit_component(manager,character)
    character=character or read(manager,'Character')
    local direct=read(character,'AC_Suit')
    if direct and direct:IsValid() then return direct end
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
local function snapshot(manager,observed,character)
    local available,selected
    if observed then available,selected=observed.available,observed.selected
    else available,selected=catalog(manager) end
    if next(available)==nil then return nil end
    local parts={}
    for kind=0,18 do
        local part=selected[kind]
        if part then
            local value={type=kind,good=part.good}
            local stat=read(part.source,'Stat')
            if integer(stat,1,2) then value.stat=stat end
            parts[#parts+1]=value
        end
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
    local com=suit_component(manager,character)
    if com then
        for _,field in ipairs({'ApplyColorToAll','ApplyGlossinessToAll','CustomClothColor'}) do
            local value=read(com,field)
            if type(value)=='boolean' then flags[field]=value end
        end
    end
    return {parts=parts,colors=colors,flags=flags}
end
local function validate(profile,available)
    if type(profile)~='table' or type(profile.parts)~='table' or #profile.parts>19
        or type(profile.colors)~='table' or #profile.colors>256 then return false end
    local seen={}
    for _,part in ipairs(profile.parts) do
        if type(part)~='table' or not integer(part.good,1,2147483647)
            or not integer(part.type,0,18) or (part.stat~=nil and not integer(part.stat,0,2))
            or available[part.good]~=part.type or seen[part.type] then return false end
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
    local actual=snapshot(manager,nil,value.character)
    assert(actual and equivalent(actual.parts,profile.parts),'local restore state does not match; automatic save paused')
    for name,expected in pairs(profile.flags) do
        -- The VR wardrobe can operate without exposing a preview Character or
        -- suit component. Clothing and dye arrays remain manager-owned; only
        -- component-local flags are unverifiable in that exact context.
        if value.component then
            assert(actual.flags[name]==expected,'restored color flag does not match: '..name)
        end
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
-- FindAllOf is exact for these live AngelScript classes in the current UE4SS
-- build; querying only the parent misses the VR manager instance entirely.
local managers={'A_PreviewCharacterManager','A_VR_PreviewCharacterManager'}
local function is_vr_preview_manager(manager)
    local okay,name=pcall(function() return manager:GetFullName() end)
    return okay and type(name)=='string' and name:find('A_VR_PreviewCharacterManager',1,true)~=nil
end
local function vr_selected_slot(manager,ui)
    local selected
    local plans=ui and read(ui,'Plans')
    if plans then
        array(ui,'Plans',function(plan)
            local index=read(plan,'ClientIndex')
            if read(plan,'IsChecked')==true and integer(index,0,2) then
                assert(selected==nil or selected==index,'multiple VR preset slots selected')
                selected=index
            end
        end)
    end
    if selected~=nil then return selected end
    local slot=read(manager,'CheckedSlotIndex')
    if integer(slot,0,2) then return slot end
    return 0
end
context=function(manager)
    local active=read(manager,'IsActived')
    -- Room_SingleVRMain keeps its inherited IsActived flag false even while
    -- the VR wardrobe is open. Its Character/UICostume/world/catalogue checks
    -- below remain the authoritative context gates.
    local vr=is_vr_preview_manager(manager)
    if active==false and not vr then return nil,'manager inactive' end
    local ui=read(manager,'UICostume')
    local character=read(manager,'Character')
    if not character or not character:IsValid() then
        character=nil
        if not vr then return nil,'Character absent' end
    end
    -- Clothing state and dye arrays belong to the manager. An unavailable
    -- optional AS component getter must not disable automatic capture.
    local open=read(manager,'CharacterUIIsOpened')==true
    local role
    local role_name
    local world=manager:GetWorld()
    if not world or not world:IsValid() then return nil,'manager world unavailable' end
    local world_address=world:GetAddress()
    local matched=0
    if vr then
        -- VR manager/UI role fields reset to zero after a successful role
        -- switch. The initialized PlayerAvatar is the authoritative operating
        -- character and the wardrobe applies clothing to that actor.
        local rooms=objects.find('A_VR_RoomManager')
        if rooms then
            for _,room in pairs(rooms) do
                if room and room:IsValid() and not room:GetFullName():find('Default__',1,true)
                    and room:GetWorld():GetAddress()==world_address then
                    local avatar=read(room,'PlayerAvatar')
                    local data=avatar and avatar:IsValid() and read(avatar,'AvatarData') or nil
                    local id=read(data,'RoleId')
                    if avatar and avatar:IsValid() and read(avatar,'bAvatarHasInitialized')==true
                        and integer(id,0,2147483647) then
                        character=avatar;role=id;matched=matched+1
                    end
                end
            end
        end
        if matched==0 then return nil,'VR operating PlayerAvatar unavailable' end
    else
        local rooms=objects.find('ChangeRoomManagerBase')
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
    end
    if matched>1 then return nil,'multiple displayed-role sources' end
    local component=suit_component(manager,character)
    -- This native displayed-role query also works after the wardrobe closes.
    -- If reflection cannot provide it, use the verified UI/actor association
    -- only while the wardrobe is open; never guess a closed-screen role.
    if matched==0 then
        if not open or not ui or not ui:IsValid() then return nil,'native role source absent while UI closed' end
        local actor=read(ui,'Character')
        if character and (not actor or not actor:IsValid() or actor:GetAddress()~=character:GetAddress()) then
            return nil,'UI Character does not match preview actor'
        end
        role=read(ui,'CurrRole')
    elseif open and not vr then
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
    local identity=character and character:GetAddress() or ui:GetAddress()
    return {key=key,role_name=role_name,open=open,slot=slot,character=character,component=component,catalog={available=available,selected=selected},token=key..'|'..identity
        ..'|'..tostring(component and component:GetAddress() or 0)..'|'..tostring(open)..'|'..table.concat(ids,',')}
end
-- VR exposes its wardrobe controls through the preview manager, while the
-- actual outfit belongs to the room CustomManager's initialized PlayerAvatar.
-- Resolve that direct relationship only when a manual preset action arrives.
local function vr_room_context(manager)
    if not is_vr_preview_manager(manager) or read(manager,'CharacterUIIsOpened')~=true then
        return nil,'VR wardrobe closed'
    end
    local ui=read(manager,'UICostume')
    if not ui or not ui:IsValid() then return nil,'VR wardrobe UI unavailable' end
    local world=manager:GetWorld()
    if not world or not world:IsValid() then return nil,'VR wardrobe world unavailable' end
    local world_address=world:GetAddress()
    local custom,avatar
    local matched=0
    for _,candidate in pairs(objects.find('A_CustomManager') or {}) do
        if candidate and candidate:IsValid() and not candidate:GetFullName():find('Default__',1,true)
            and candidate:GetWorld():GetAddress()==world_address then
            local owner=read(candidate,'PlayerAvatar')
            if owner and owner:IsValid() and read(owner,'bAvatarHasInitialized')==true then
                custom=candidate;avatar=owner;matched=matched+1
            end
        end
    end
    if matched~=1 then return nil,matched==0 and 'VR initialized CustomManager unavailable' or 'multiple VR CustomManagers' end
    local data=read(avatar,'AvatarData')
    local role=read(data,'RoleId')
    if not integer(role,0,2147483647) then return nil,'VR operating role ID unreadable' end
    local role_name=overlay.name(role)
    if type(role_name)~='string' or #role_name==0 then return nil,'VR operating role name unavailable' end
    local component=read(avatar,'AC_Suit')
    if not component or not component:IsValid() or read(component,'InitSuitCompleted')~=true then
        return nil,'VR operating suit is not initialized'
    end
    local slot=vr_selected_slot(manager,ui)
    local key='role-id:'..tostring(role)
    if not storage.get(key) and storage.get('role:'..role_name) then key='role:'..role_name end
    return {key=key,role_name=role_name,open=true,slot=slot,character=avatar,component=component,
        room_manager=custom,preview_manager=manager,ui=ui,vr_room=true,
        token=key..'|'..avatar:GetAddress()..'|'..component:GetAddress()}
end
controller=dofile(directory..'controller.lua').open(storage,load_local,log)
-- Canonical EClothesType -> E_EnumSuitPart from ClothingTypeToSuitType in
-- this exact signed cache (record 4879728); no filename or ordinal inference.
local color_part={[0]=9,[1]=9,[2]=10,[3]=0,[4]=2,[5]=1,[6]=3,[7]=4,[8]=5,[9]=6,
    [10]=7,[11]=8,[12]=11,[13]=12,[14]=13,[15]=9,[16]=9,[17]=14,[18]=15}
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
        local value={type=kind,good=id}
        local stat=read(row,'Stat')
        if integer(stat,1,2) then value.stat=stat end
        by_type[kind]=value
    end)
    for kind=0,18 do if by_type[kind] then profile.parts[#profile.parts+1]=by_type[kind] end end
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
local room_states={}
local perform_vr_preset
local vr_action_reason
local component_presets
local restore_avatar
local gameplay_library,player_pawn_reader
local function local_avatar(avatar)
    if not avatar or not avatar:IsValid() then return false end
    local world=avatar:GetWorld()
    if not world or not world:IsValid() then return nil end
    local okay,pawn=pcall(function()
        if not gameplay_library or not gameplay_library:IsValid() then
            gameplay_library=StaticFindObject('/Script/Engine.Default__GameplayStatics')
        end
        if not player_pawn_reader or not player_pawn_reader:IsValid() then
            player_pawn_reader=StaticFindObject('/Script/Engine.GameplayStatics:GetPlayerPawn')
        end
        if not gameplay_library or not gameplay_library:IsValid()
            or not player_pawn_reader or not player_pawn_reader:IsValid() then return end
        return player_pawn_reader(gameplay_library,avatar,0)
    end)
    if okay and pawn and pawn:IsValid() then
        if pawn:GetAddress()==avatar:GetAddress() then return true end
        -- The selected H actor is not possessed. Accept only the exact target
        -- of a CustomManager whose source pawn is the local player's pawn.
        for _,manager in pairs(objects.find('A_CustomManager') or {}) do
            if manager and manager:IsValid() then
                local owner,target=read(manager,'PlayerAvatar'),read(manager,'targetFemale')
                local manager_world=manager:GetWorld()
                if owner and owner:IsValid() and owner:GetAddress()==pawn:GetAddress()
                    and read(manager,'InHMode')==true and target and target:IsValid()
                    and target:GetAddress()==avatar:GetAddress()
                    and manager_world and manager_world:IsValid()
                    and manager_world:GetAddress()==world:GetAddress() then return true end
            end
        end
        return false
    end
    -- No pawn may exist during loading. A native possession check can prove
    -- local control, but an absent controller must remain undecided.
    local controlled,value=pcall(function() return avatar:IsLocallyControlled() end)
    if controlled and value==true then return true end
    local controller=read(avatar,'Controller')
    if controlled and value==false and controller and controller:IsValid() then return false end
    return nil
end
local function vr_room_value_for_avatar(avatar)
    if not avatar or not avatar:IsValid() or read(avatar,'bAvatarHasInitialized')~=true then
        return nil,'VR avatar is not initialized'
    end
    local world=avatar:GetWorld()
    if not world or not world:IsValid() then return nil,'VR avatar world unavailable' end
    local world_address=world:GetAddress()
    local custom,matched=nil,0
    local h_custom,h_avatar,h_role,h_name,h_matched=nil,nil,nil,nil,0
    for _,candidate in pairs(objects.find('A_CustomManager') or {}) do
        if candidate and candidate:IsValid() and not candidate:GetFullName():find('Default__',1,true) then
            local candidate_world=candidate:GetWorld()
            local owner=read(candidate,'PlayerAvatar')
            local same_world=candidate_world and candidate_world:IsValid()
                and candidate_world:GetAddress()==world_address
            if same_world
                and owner and owner:IsValid() and owner:GetAddress()==avatar:GetAddress() then
                custom=candidate;matched=matched+1
            end
            if same_world and read(candidate,'InHMode')==true then
                -- Experiment setup applies the selected female after the
                -- PlayerAvatar initialization callbacks. The visible actor and
                -- identity therefore come from CustomManager's completed
                -- selection, not from the original PlayerAvatar.
                local selected=read(candidate,'CurrentSelectFemaleData')
                local raw=read(selected,'Name')
                local name=type(raw)=='string' and raw or nil
                if not name and raw then
                    local okay,text=pcall(function() return raw:ToString() end)
                    if okay and type(text)=='string' then name=text end
                end
                local target=read(candidate,'targetFemale')
                local id=name and overlay.id(name)
                if type(name)=='string' and #name>0 and integer(id,0,2147483647)
                    and target and target:IsValid() then
                    h_custom,h_avatar,h_role,h_name=candidate,target,id,name
                    h_matched=h_matched+1
                end
            end
        end
    end
    local role,role_name
    if h_matched==1 then
        custom,avatar,role,role_name=h_custom,h_avatar,h_role,h_name
        matched=1
    else
        local data=read(avatar,'AvatarData')
        role=read(data,'RoleId')
        if not integer(role,0,2147483647) then return nil,'VR avatar role ID unreadable' end
        role_name=overlay.name(role)
    end
    if h_matched>1 then return nil,'multiple experiment selected females' end
    if matched~=1 then return nil,matched==0 and 'VR avatar CustomManager unavailable' or 'multiple VR avatar CustomManagers' end
    if type(role_name)~='string' or #role_name==0 then return nil,'VR avatar role name unavailable' end
    local component=suit_component(nil,avatar)
    if not component or not component:IsValid() or read(component,'InitSuitCompleted')~=true then
        return nil,'VR avatar suit is not initialized'
    end
    local key='role-id:'..tostring(role)
    if not storage.get(key) and storage.get('role:'..role_name) then key='role:'..role_name end
    return {key=key,role_name=role_name,character=avatar,component=component,
        room_manager=custom,vr_room=true,token=key..'|'..avatar:GetAddress()..'|'..component:GetAddress()}
end
local function room_token(value)
    -- A new initialized avatar is a new room/experiment lifecycle. Normal
    -- outfit changes on that avatar retain the same token and cannot replay
    -- the previous local outfit.
    return value.key..'|'..tostring(value.character and value.character:GetAddress() or 0)
end
local function vr_room_state_key(manager)
    local world=manager and manager:IsValid() and manager:GetWorld()
    if not world or not world:IsValid() then return nil end
    local world_address=world:GetAddress()
    for _,room in pairs(objects.find('A_VR_RoomManager') or {}) do
        if room and room:IsValid() and not room:GetFullName():find('Default__',1,true) then
            local room_world=room:GetWorld()
            if room_world and room_world:IsValid() and room_world:GetAddress()==world_address then
                -- The VR room manager survives ordinary outfit/avatar rebuilds.
                -- Its address is the stable restore lifecycle for this world.
                return 'vr-room:'..tostring(room:GetAddress())
            end
        end
    end
end
local function room_state_key(manager,addr)
    return vr_room_state_key(manager) or addr
end
local function load_room(value,profile)
    assert(guarded(),'native clothing guard not ready; no VR restore attempted')
    assert(value and value.vr_room and value.room_manager and value.room_manager:IsValid(),
        'VR room manager restore context unavailable')
    local operation=StaticFindObject('/Script/Angelscript.A_CustomManager:OnRolePresetEquipped')
    assert(operation and operation:IsValid(),'reflected VR room outfit callback unavailable')
    local state_key=room_state_key(value.room_manager,value.room_manager:GetAddress())
    local state={token=room_token(value),suit=read(value.component,'CurrentSuitID'),stable=3,restoring=true}
    room_states[state_key]=state
    overlay.override(value.key,profile)
    local okay,problem=pcall(function()
        publish_local();notifications.quiet(value.room_manager,operation,value.role_name)
    end)
    overlay.override(value.key,nil)
    if not okay then publish_local();state.restoring=false;state.failed=true;error(problem) end
    state.suit=read(value.component,'CurrentSuitID');state.restoring=false;state.applied=true
    return profile
end
local avatar_wait_reasons={}
restore_avatar=function(action,avatar)
    if action~='ready' and action~='female_changed' then return false end
    -- Check ownership before invalidating caches or reading the account role
    -- catalogue. Multiplayer replicas cannot start local wardrobe work.
    if local_avatar(avatar)~=true then return false end
    objects.invalidate();overlay.invalidate(true);overlay.refresh()
    local value,reason=vr_room_value_for_avatar(avatar)
    if not value then
        local address=avatar:GetAddress()
        if avatar_wait_reasons[address]~=reason then
            avatar_wait_reasons[address]=reason
            log('local avatar load waiting: '..tostring(reason))
        end
        -- The observer owns a bounded retry budget. Failure must not schedule
        -- new lifecycle wakes from inside retry_avatars.
        return false
    end
    avatar_wait_reasons[avatar:GetAddress()]=nil
    local state_key=room_state_key(value.room_manager,value.room_manager:GetAddress())
    local token=room_token(value)
    local state=room_states[state_key]
    if state and state.restoring then return end
    if state and state.token==token and state.applied
        and (action=='ready' or state.late) then return end
    -- A same-role avatar can be rebuilt while its wardrobe is visibly applying
    -- a user choice. Keep that new visible result and let the UI clothing event
    -- save it; do not replay the previous outfit over the user's selection.
    local editing=false
    each(managers,true,function(manager)
        if not is_vr_preview_manager(manager) then return end
        local world=manager:GetWorld()
        local ui=read(manager,'UICostume')
        if world and world:IsValid() and world:GetAddress()==avatar:GetWorld():GetAddress()
            and ui and ui:IsValid() then
            local okay,visible=pcall(function() return ui:IsVisible() end)
            if okay and visible then editing=true end
        end
    end)
    if action=='ready' and editing and state and state.token:sub(1,#value.key+1)==value.key..'|' then
        room_states[state_key]={token=token,suit=read(value.component,'CurrentSuitID'),stable=3,applied=true}
        log('VR avatar initialized during visible wardrobe edit; current selection kept')
        return
    end
    local profile=storage.get(value.key)
    if not profile then
        room_states[state_key]={token=token,suit=read(value.component,'CurrentSuitID'),stable=3,applied=true}
        return
    end
    local okay,problem=pcall(load_room,value,profile)
    if okay then
        if action=='female_changed' then
            if room_states[state_key] then room_states[state_key].late=true end
            log('EXPERIMENT FEMALE READY -> LOCAL RESTORED role='..value.key)
        else log('VR AVATAR READY -> LOCAL RESTORED role='..value.key) end
    else
        room_states[state_key]={token=token,suit=read(value.component,'CurrentSuitID'),stable=3,failed=true}
        log('VR AVATAR READY RESTORE FAILED; local file kept: '..tostring(problem))
    end
end
local function ui_action(action,ui,button)
    objects.invalidate()
    local ready,status=guarded('operation')
    if not ready then return end
    if component_presets and component_presets.action(action,ui,button,status) then return end
    each(managers,true,function(manager,_,addr)
        local page=read(manager,'UICostume')
        if not page or not page:IsValid() or page:GetAddress()~=ui:GetAddress() then return end
        local expected=read(ui,action=='load' and 'Btn_Reset' or 'Btn_Save')
        if not expected or not expected:IsValid() or expected:GetAddress()~=button:GetAddress() then return end
        local value,reason
        if is_vr_preview_manager(manager) then value,reason=vr_room_context(manager)
        else value,reason=context(manager) end
        if not value and is_vr_preview_manager(manager) and reason~=vr_action_reason then
            vr_action_reason=reason;log('VR preset button waiting: '..tostring(reason))
        end
        if not value or not value.open then return end
        if value.vr_room then perform_vr_preset(value,action,status);return end
        if action=='auto' then
            if not controller.can_save(addr,value.token) then return end
            local current=snapshot(manager,nil,value.character)
            if current and storage.put(value.key,current) then
                controller.capture(addr,value,current)
                log('LOCAL AUTO SAVED after clothing event role='..value.key)
            end
            return
        end
        if action=='save' then
            -- An explicit desktop Save click already has a verified open UI,
            -- displayed role, non-empty catalogue and active native guard.
            -- Do not make it wait for three background settling samples: with
            -- ten-second maintenance that incorrectly disabled slots 2/3 for
            -- tens of seconds after a normal outfit change or preset load.
            -- A verified restore failure remains blocked so an uncertain model
            -- cannot replace a valid local preset.
            if controller.save_blocked(addr,value.token) then
                log('preset save blocked after a verified restore failure; local presets kept');return
            end
            local current=snapshot(manager,nil,value.character)
            if current and storage.put(value.key,current,value.slot) then
                controller.capture(addr,value,current)
                log('ORIGINAL UI -> LOCAL PRESET SAVED role='..value.key..' slot='..value.slot)
                notifications.context(manager)
                notifications.preset_saved(value.key..'|'..value.slot)
                update_local_buttons(manager,value,addr,true)
            else
                log('preset save failed; current outfit unavailable or local storage is read-only')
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
            -- current outfit on the following explicit UI event.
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
local experiment_actor_token
local experiment_ready_token
local active_experiment_performer
local save_experiment_state
local experiment_restoring=false
local dance=dofile(directory..'dance.lua').open(log,guarded,arrays,suit_component,function(manager,role)
    if not storage.get('role-id:'..tostring(role)) then return nil,'no local current outfit role='..tostring(role) end
    local result,count=nil,0
    local observed={}
    each({'A_CustomManager'},true,function(custom)
        local avatar=read(custom,'PlayerAvatar')
        local world=custom:GetWorld()
        local data=avatar and avatar:IsValid() and read(avatar,'AvatarData')
        local source_role=read(data,'RoleId')
        local owned=avatar and avatar:IsValid() and local_avatar(avatar)
        observed[#observed+1]='role='..tostring(source_role)..' owned='..tostring(owned)
        if world and world:IsValid() and world:GetAddress()==manager:GetWorld():GetAddress()
            and avatar and avatar:IsValid() and owned==true
            and source_role==role then result=avatar;count=count+1 end
    end)
    if count==1 then return result end
    return nil,'operating avatar matches='..tostring(count)..'; '..table.concat(observed,'; ')
end)
local function request_reload(reason,token)
    if reason=='local dance joined' then dance.request(token)
    elseif reason=='local dance exited' or reason=='map loaded' then dance.reset() end
    if reason=='local H action exited' then
        experiment_ready_token=nil
        active_experiment_performer=nil
        return
    end
    objects.invalidate();overlay.invalidate(true);reload_reason=reason
    if reason=='local H action entered' then
        experiment_actor_token=(experiment_actor_token or 0)+1
        -- The local action changes before A_HPerformer creates the final visible
        -- actors. Do not apply to the source/preview actor during that window.
        experiment_ready_token=nil
        active_experiment_performer=nil
    elseif reason=='local H performer playing' then
        experiment_ready_token=(experiment_ready_token or 0)+1
        active_experiment_performer=token
    elseif reason=='map loaded' then
        experiment_actor_token=nil
        experiment_ready_token=nil
        active_experiment_performer=nil
    end
    if on_lifecycle then on_lifecycle(reason) end
end
local lobby_materials
local events=dofile(directory..'events.lua').open(log,ui_action,request_reload,restore_avatar,
    function(manager,ui) if save_experiment_state then save_experiment_state(manager,ui) end end,local_avatar,
    function(manager) if component_presets then component_presets.avatar_ready(manager) end end,
    function(manager,actor,effect) if lobby_materials then lobby_materials.complete(manager,actor,effect) end end)
local function defer_lobby(callback)
    if type(ExecuteWithDelay)=='function' then
        ExecuteWithDelay(1,function() ExecuteInGameThread(callback) end)
    else ExecuteInGameThread(callback) end
end
lobby_materials=dofile(directory..'lobby_materials.lua').open({storage=storage,equal=equivalent,
    suit_component=suit_component,log=log,defer=defer_lobby,
    bind=function(manager,actor,effect) return events.bind_lobby_materials(manager,actor,effect) end})
component_presets=dofile(directory..'component_presets.lua').open({objects=objects,storage=storage,
    overlay=overlay,guarded=guarded,publish=publish_local,notifications=notifications,presets=local_presets,
    log=log,vr_context=vr_room_context,vr_load=load_room,suit_component=suit_component,
    defer=defer_lobby,materials=lobby_materials})
local lobby_states={}
local function is_female_character(actor)
    local okay,result=pcall(function()
        local class=actor and actor:IsValid() and actor:GetClass()
        for _=1,32 do
            if not class or not class:IsValid() then return false end
            if class:GetFullName():find('A_CharacterFemale',1,true) then return true end
            class=class:GetSuperStruct()
        end
        return false
    end)
    return okay and result==true
end
local function performer_female(manager,performer)
    -- Keep the v0.8.49 participant selection for multi-female experiments.
    local females={}
    array(performer,'AnimInstanceList',function(actor)
        if actor and actor:IsValid() and is_female_character(actor) then females[#females+1]=actor end
    end)
    local index=read(manager,'FemaleSelectIndex')
    if not integer(index,0,#females-1) then index=0 end
    if females[index+1] then return females[index+1] end
    local direct=read(performer,'FemaleAnimInstance')
    if direct and direct:IsValid() and is_female_character(direct) then return direct end
end
local experiment_identities={}
local function actor_role_name(actor)
    -- Match CustomManager.GetCurrentRoleName: U_AC_Suit.character is the
    -- identity used by the original equipment synchronization. Derived actor
    -- classes can retain a default Character field while displaying another role.
    local component=suit_component(nil,actor)
    local value=component and component:IsValid() and read(component,'character') or nil
    if not integer(value,0,255) then value=read(read(actor,'AvatarData'),'Character') end
    if not integer(value,0,255) then value=read(actor,'Character') end
    if not integer(value,0,255) then return end
    -- CharacterToRoleID is an identity byte->int conversion in this build;
    -- CharacterToRoleName calls GetFemaleByID with that same value. These IDs
    -- are sparse (0,1,10,17,20,23,28,31,32,33), unlike avatar selector ordinals.
    -- Resolve only through the live account role catalogue; never assume 0..9.
    return overlay.name(value)
end
local state_pending={}
local worn_signature
save_experiment_state=function(manager,ui)
    if experiment_restoring or not ui:IsVisible() then return end
    local root=read(manager,'NewWidget')
    if not root or not root:IsValid() then return end
    local owned=false
    for _,field in ipairs({'UI_InGame_Costume','UI_InGame_Customize'}) do
        local child=read(root,field)
        if child and child:IsValid() and child:GetAddress()==ui:GetAddress() then owned=true end
    end
    if not owned then return end
    local performer=active_experiment_performer or read(manager,'HPerformer')
    local world=manager:GetWorld()
    if not world or not world:IsValid() then return end
    local in_h=active_experiment_performer~=nil or read(manager,'InHMode')==true
    local actor
    if in_h then
        if not performer or not performer:IsValid() or read(performer,'IsMyHPerformer')~=true
            or performer:GetWorld():GetAddress()~=world:GetAddress() then return end
        actor=performer_female(manager,performer)
    else
        -- Ordinary room dress adjustments have no HPerformer. The manager's
        -- actual local player pawn is the actor changed by OnChangeDressState.
        actor=read(manager,'PlayerAvatar')
        if local_avatar(actor)~=true then return end
    end
    if not actor or not actor:IsValid() then return end
    local name=actor_role_name(actor)
    local id=name and overlay.id(name)
    if not integer(id,0,2147483647) then return end
    local profile=overlay.profile(id)
    local component=suit_component(nil,actor)
    if not profile or not storage.writable() or not component or not component:IsValid()
        or read(component,'InitSuitCompleted')~=true then return end
    local address=actor:GetAddress()
    if state_pending[address] then return end
    state_pending[address]=true
    local function run()
        state_pending[address]=nil
        local okay,problem=pcall(function()
            if not actor:IsValid() or not component:IsValid() or not world:IsValid()
                or actor:GetWorld():GetAddress()~=world:GetAddress() then return end
            if in_h then
                if not performer:IsValid() or read(performer,'IsMyHPerformer')~=true
                    or performer:GetWorld():GetAddress()~=world:GetAddress() then return end
            elseif local_avatar(actor)~=true then return end
            local actual_component=suit_component(nil,actor)
            if not actual_component or not actual_component:IsValid()
                or actual_component:GetAddress()~=component:GetAddress() then return end
            profile=overlay.profile(id)
            if not profile then return end
            local ready,status=guarded('operation')
            if not ready then return end
            local fn=StaticFindObject('/Script/Angelscript.U_AC_Suit:GetWornClothes')
            assert(fn and fn:IsValid(),'experiment worn-clothing reader unavailable')
            if worn_signature~=fn:GetAddress() then
                local count,matched=0,false
                fn:ForEachProperty(function(p)
                    count=count+1
                    if p:GetFName():ToString()=='Out_WornClothes'
                        and p:GetClass():GetFName():ToString()=='ArrayProperty' then matched=true end
                end)
                assert(count==1 and matched,'experiment worn-clothing reader signature changed')
                worn_signature=fn:GetAddress()
            end
            -- UE4SS requires a Lua table for this function's OUT array.
            local rows={};fn(component,rows)
            local states={}
            arrays.each(rows,function(row)
                local good,kind,stat=read(row,'ID'),read(row,'Type'),read(row,'Stat')
                assert(integer(good,0,2147483647) and integer(kind,0,18)
                    and integer(stat,0,2) and not states[kind],'invalid experiment clothing state')
                states[kind]={good=good,stat=stat}
            end)
            local changed=false
            for _,part in ipairs(profile.parts) do
                local current=states[part.type]
                -- A state adjustment cannot remove an unpurchased item or
                -- change the saved outfit, colors, original or preset slots.
                if current and current.good==part.good and (part.stat or 0)~=current.stat then
                    part.stat=current.stat~=0 and current.stat or nil;changed=true
                end
            end
            if not changed then return end
            local key='role-id:'..id
            if not storage.get(key) and storage.get('role:'..name) then key='role:'..name end
            -- Consume the original handler's sanitized capture with this
            -- complete local profile so a later recovery cannot undo it.
            local committed=overlay.ingest(status,{[name]=profile}) or {}
            for role,current in pairs(committed) do controller.synchronize(role,current) end
            if not committed[key] then assert(storage.put(key,profile),'experiment local save failed') end
            controller.synchronize(key,profile)
            log((in_h and 'EXPERIMENT' or 'ROOM')..' CLOTHING STATE -> LOCAL CURRENT SAVED role='..key)
        end)
        if not okay then log('experiment state save failed; previous local profile kept: '..tostring(problem)) end
    end
    -- One completion per adjustment, after the original AS handler has run.
    -- Never wake wardrobe restoration from this save-only path.
    local okay,problem=pcall(function()
        if type(ExecuteWithDelay)=='function' then
            ExecuteWithDelay(1,function() ExecuteInGameThread(run) end)
        else ExecuteInGameThread(run) end
    end)
    if not okay then state_pending[address]=nil;log('experiment state save dispatch unavailable: '..tostring(problem)) end
end
local function restore_lobby()
    local seen={}
    for _,manager in pairs(objects.find('A_ChangeRoomManager') or {}) do
        if manager and manager:IsValid() then
            local full=manager:GetFullName()
            if not full:find('Default__',1,true) and full:find('/Game/Core/Map/Title.Title',1,true) then
                local address=manager:GetAddress();seen[address]=true
                events.bind_hall(manager)
                local displayed=read(manager,'DisplayedRole')
                local id=read(displayed,'ID')
                local raw=read(displayed,'Name')
                local name=type(raw)=='string' and raw or nil
                if not name and raw then
                    local okay,text=pcall(function() return raw:ToString() end)
                    if okay and type(text)=='string' then name=text end
                end
                local preview=read(manager,'previewCharacterManager')
                local modern=preview and preview:IsValid() and component_presets.supports(preview)
                -- StartChangeCharacter_Delayed reads the ACCOUNT current role
                -- and calls SetDisplayedRole before rebuilding. It cannot be
                -- used to restore a character selected only in the open UI.
                local closed=not modern and preview and preview:IsValid() and read(preview,'CharacterUIIsOpened')==false
                if closed and integer(id,0,2147483647) and type(name)=='string' and #name>0 then
                    local key='role-id:'..tostring(id)
                    local profile=storage.get(key) or storage.get('role:'..name)
                    local token=key..'|'..name
                    if profile and lobby_states[address]~=token then
                        lobby_states[address]=token
                        local operation=StaticFindObject('/Script/Angelscript.A_ChangeRoomManager:StartChangeCharacter_Delayed')
                        local okay,problem=pcall(function()
                            assert(operation and operation:IsValid(),'lobby rebuild callback unavailable')
                            publish_local()
                            operation(manager)
                        end)
                        if okay then log('LOBBY CHARACTER REBUILD REQUESTED role='..key)
                        else lobby_states[address]=nil;log('LOBBY CHARACTER REBUILD FAILED; local file kept: '..tostring(problem)) end
                    end
                end
            end
        end
    end
    for address in pairs(lobby_states) do if not seen[address] then lobby_states[address]=nil end end
end
update_local_buttons=function(manager,value,addr,force)
    if not value.open or not storage.writable() then return end
    -- An open, fully identified wardrobe is enough to expose local slots.
    -- Restore-failure protection remains in the explicit Save handler; making
    -- UI binding wait for background settling left Desktop buttons inert for
    -- several ten-second recovery cycles.
    if not force and not ui_ready[addr] then return end
    local ui=read(manager,'UICostume')
    local_presets.apply(ui,value.slot,storage.get(value.key,value.slot)~=nil)
end
-- Room actors are rebuilt from a different pipeline than wardrobe previews.
-- Scope to this local CustomManager's initialized avatar; never select other
-- room players by model or overwrite any game save/replicated character data.
local function restore_room()
    local seen={}
    each({'A_CustomManager'},true,function(manager,_,addr)
        events.bind_room(manager)
        local state_key=room_state_key(manager,addr)
        local vr=type(state_key)=='string'
        seen[state_key]=true
        local avatar=read(manager,'PlayerAvatar')
        local id,name
        local performer=active_experiment_performer
        local manager_world=manager:GetWorld()
        local performer_world=performer and performer:IsValid() and performer:GetWorld()
        local exact_experiment=manager_world and manager_world:IsValid()
            and performer_world and performer_world:IsValid()
            and manager_world:GetAddress()==performer_world:GetAddress()
        local experiment=exact_experiment or read(manager,'InHMode')==true
        if experiment then
            -- EventOnPlaying is broadcast at the end of HPerformer.OnRep_CardID,
            -- after GenerateCharacter/PlayAnim/ClientInit. Applying before this
            -- point is overwritten by the experiment's final actor generation.
            if experiment_actor_token and not experiment_ready_token then return end
            avatar=exact_experiment and performer_female(manager,performer) or read(manager,'targetFemale')
            -- In VR, CurrentSelectFemaleData is not populated like Desktop.
            -- The final generated actor carries the authoritative sparse role ID.
            if exact_experiment and avatar and avatar:IsValid() then
                name=actor_role_name(avatar)
                id=name and overlay.id(name)
                local identity=tostring(read(avatar,'Character'))..'|'..tostring(name)..'|'..tostring(id)
                if not experiment_identities[identity] then
                    experiment_identities[identity]=true
                    log('EXPERIMENT IDENTITY actor-character='..tostring(read(avatar,'Character'))
                        ..' name='..tostring(name)..' account-role-id='..tostring(id))
                end
            else
                local selected=read(manager,'CurrentSelectFemaleData')
                local raw=read(selected,'Name')
                name=type(raw)=='string' and raw or nil
                if not name and raw then
                    local okay,text=pcall(function() return raw:ToString() end)
                    if okay and type(text)=='string' then name=text end
                end
                id=name and overlay.id(name)
            end
            if not integer(id,0,2147483647) then name=nil end
        else
            local data=avatar and avatar:IsValid() and read(avatar,'AvatarData') or nil
            id=read(data,'RoleId') -- exact live F_AvatarData property, offset 0
            name=integer(id,0,2147483647) and overlay.name(id)
        end
        if not avatar or not avatar:IsValid()
            or (not experiment and read(avatar,'bAvatarHasInitialized')~=true) then
            -- VR can briefly rebuild CustomManager/avatar during a normal
            -- outfit operation. Keep the room-level applied marker until the
            -- stable VR room manager itself disappears.
            if not vr then room_states[state_key]=nil end
            return
        end
        events.bind_avatar(avatar)
        notifications.context(manager)
        local profile=name and overlay.profile(id)
        local com=suit_component(nil,avatar)
        if not profile or not com or not com:IsValid() or read(com,'InitSuitCompleted')~=true then
            if not vr then room_states[state_key]=nil end
            return
        end
        local final_experiment=exact_experiment and experiment_ready_token~=nil
        local panel=read(manager,'CustomWidget')
        if not final_experiment and panel and panel:IsValid() then
            local okay,visible=pcall(function() return panel:IsVisible() end)
            if okay and visible then return end
        end
        -- Desktop uses a separate preview actor. VR keeps its inherited open
        -- flag true for the manager lifetime, so use the actual UICostume
        -- visibility. Never discard the existing state while editing: closing
        -- the same-role wardrobe must not create a new restore lifecycle.
        local editing=false
        each(managers,true,function(preview)
            if read(preview,'CharacterUIIsOpened')==true then
                if not is_vr_preview_manager(preview) then editing=true
                else
                    local ui=read(preview,'UICostume')
                    if ui and ui:IsValid() then
                        local okay,visible=pcall(function() return ui:IsVisible() end)
                        if okay and visible then editing=true end
                    end
                end
            end
        end)
        -- VR keeps wardrobe widgets alive and can report them visible after
        -- deployment. Once EventOnPlaying identified the final HPerformer,
        -- that stale widget state must not suppress the experiment restore.
        if editing and not final_experiment then return end
        -- Restore once for a lifecycle/role/avatar identity. Local captures
        -- deliberately do not alter this token: a user's normal outfit change
        -- is already visible and must not be replayed through the preset path.
        -- The same source Avatar can survive the transition from the room into
        -- H mode. Include the exact local-action entry generation so a room
        -- restore or an earlier experiment cannot suppress this H lifecycle.
        local token='role-id:'..tostring(id)..'|'..tostring(avatar:GetAddress())
            ..(experiment and '|H:'..tostring(experiment_actor_token or 'fallback')
                ..'|ready:'..tostring(experiment_ready_token or 'startup') or '')
        local suit=read(com,'CurrentSuitID')
        local state=room_states[state_key]
        if not state or state.token~=token then state={token=token,suit=suit,stable=1};room_states[state_key]=state;return end
        if state.suit~=suit then
            state.suit=suit
            if not state.applied then state.stable=1 end
            return
        end
        state.stable=state.stable+1
        if state.stable<2 or state.applied or state.failed then return end
        local okay,problem=pcall(function()
            assert(guarded(),'room restore guard unavailable')
            local operation=StaticFindObject('/Script/Angelscript.A_CustomManager:OnRolePresetEquipped')
            assert(operation and operation:IsValid(),'reflected room outfit callback unavailable')
            -- Exact-cache callback reads worn items/colors, changes the actual
            -- avatar plus selected female. Its clothing writes go through the
            -- guarded APIs; RefreshAvatarData is empty in this signed build.
            local original_h=read(manager,'InHMode')
            local original_performer=read(manager,'HPerformer')
            local force_h=exact_experiment and original_h~=true
            local force_performer=exact_experiment and (not original_performer
                or not original_performer:IsValid()
                or original_performer:GetAddress()~=performer:GetAddress())
            local changed_h,changed_performer=false,false
            local configured,configure_problem=pcall(function()
                if force_performer then manager.HPerformer=performer;changed_performer=true end
                if force_h then manager.InHMode=true;changed_h=true end
            end)
            if not configured then
                if changed_h then pcall(function() manager.InHMode=original_h end) end
                if changed_performer then pcall(function() manager.HPerformer=original_performer end) end
                error(configure_problem)
            end
            local called,call_problem=pcall(function()
                experiment_restoring=true
                notifications.quiet(manager,operation,name)
            end)
            experiment_restoring=false
            local restored,restore_problem=pcall(function()
                if changed_h then manager.InHMode=original_h end
                if changed_performer then manager.HPerformer=original_performer end
            end)
            if not restored then error('experiment manager context restore failed: '..tostring(restore_problem)) end
            if not called then error(call_problem) end
        end)
        if okay then
            state.applied=true;state.late=experiment;state.suit=read(com,'CurrentSuitID')
            log((experiment and 'EXPERIMENT TARGET RESTORE REQUESTED' or 'ROOM RESTORE REQUESTED')
                ..' local role=role-id:'..id..'; visual result needs runtime confirmation')
        else state.failed=true;log('ROOM RESTORE FAILED; local file kept: '..tostring(problem)) end
    end)
    -- Preserve a VR marker through a transient CustomManager gap as long as
    -- its stable VR room manager still exists. This prevents a normal outfit
    -- rebuild from creating a second automatic restore.
    for _,room in pairs(objects.find('A_VR_RoomManager') or {}) do
        if room and room:IsValid() and not room:GetFullName():find('Default__',1,true) then
            seen['vr-room:'..tostring(room:GetAddress())]=true
        end
    end
    for key in pairs(room_states) do if not seen[key] then room_states[key]=nil end end
end
perform_vr_preset=function(value,action,status)
    if not value then return end
    vr_action_reason=nil
    local committed=overlay.ingest(status) or {}
    for key,current in pairs(committed) do controller.synchronize(key,current) end
    if action=='auto' then
        if committed[value.key] then
            log('VR LOCAL AUTO SAVED after clothing event role='..value.key)
        end
        return
    end
        if action=='save' then
            local current=committed[value.key] or storage.get(value.key)
            if not current then log('VR preset save has no local outfit role='..value.key);return end
            if storage.put(value.key,current,value.slot) then
                log('VR NATIVE UI -> LOCAL PRESET SAVED role='..value.key..' slot='..value.slot)
                notifications.context(value.room_manager)
                notifications.preset_saved(value.key..'|'..value.slot)
            end
            return
        end
        local saved=storage.get(value.key,value.slot)
        if not saved then log('VR LOCAL PRESET not available role='..value.key..' slot='..value.slot);return end
        local okay,result=pcall(load_room,value,saved)
        if not okay then log('VR NATIVE PRESET LOAD FAILED; local saves kept: '..tostring(result));return end
        if storage.put(value.key,result) then
            controller.reset()
            log('VR NATIVE UI -> LOCAL PRESET LOADED role='..value.key..' slot='..value.slot)
            notifications.context(value.room_manager)
            notifications.preset_loaded(value.key..'|'..value.slot)
        else log('VR native preset load not persisted; local saves kept') end
end
local waiting_reported=false
local reasons={}
local next_guard_check=0
local function tick(action)
    local now=os.time()
    overlay.refresh()
    local mode
    if reload_reason or now>=next_guard_check then
        mode='operation';next_guard_check=now+10
    else mode='cached' end
    local ready,status=guarded(mode)
    if not ready then return end
    if mode=='operation' then
        for key,current in pairs(overlay.ingest(status) or {}) do controller.synchronize(key,current) end
    end
    local observe_action=action
    if reload_reason then
        controller.reload()
        -- Stable manager/role keys identify the real restore lifecycle. A
        -- BeginPlay signal may also occur during an ordinary outfit rebuild,
        -- so it must not erase an already-applied VR room marker.
        log('local restore requested after '..reload_reason)
        reload_reason=nil
        observe_action='lifecycle'
    end
    events.retry_avatars()
    local modern_count=component_presets.tick(events)
    local seen,count={},modern_count
    each(managers,true,function(manager,_,addr)
        if component_presets.supports(manager) then return end
        seen[addr]=true
        if is_vr_preview_manager(manager) then
            local ui=read(manager,'UICostume')
            ui_ready[addr]=ui and ui:IsValid() and events.bind_vr(ui) or false
            if ui_ready[addr] then
                local value=vr_room_context(manager)
                if value then
                    notifications.context(value.room_manager)
                    events.bind_avatar(value.character)
                    local_presets.apply(ui,value.slot,storage.get(value.key,value.slot)~=nil)
                end
            end
            reasons[addr]=nil;return
        end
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
        controller.observe(addr,value,value and snapshot(manager,value.catalog,value.character),manager,observe_action)
        -- Bind original Desktop button/delegate events as soon as the open
        -- wardrobe has a verified actor, role and non-empty catalogue. Manual
        -- save performs its own direct safety check and must not wait for the
        -- ten-second background settling samples.
        ui_ready[addr]=value and value.open and ui and ui:IsValid() and events.bind(ui) or false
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
    restore_lobby()
    dance.tick()
    if count==0 and not waiting_reported then
        local found=0
        for _ in pairs(seen) do found=found+1 end
        log('waiting for preview context; manager instances='..found..'; individual reasons logged above')
    end
    waiting_reported=count==0
end
return {
    tick=function(action) tick(action) end,
    invalidate=request_reload,
    discover=function() objects.invalidate() end,
    bind_state_panels=function()
        each({'A_CustomManager'},true,function(manager) events.bind_room(manager) end)
    end,
}
end
return M
