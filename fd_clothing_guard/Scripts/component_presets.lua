-- New preview layouts own wardrobe controls on CostumeCom. Observe the actual
-- buttons and use arguments captured from the blocked original preset writer.
local M={}
function M.open(d)
    local busy=false
    local consumed={}
    local discovery_report
    local context_reports={}
    local restored={}
    local ready_cycles={}
    local ready_pending={}
    local function read(o,k)
        local okay,value=pcall(function() return o[k] end)
        if okay then return value end
    end
    local function valid(o)
        local okay,value=pcall(function() return o and o:IsValid() end)
        return okay and value==true
    end
    local function integer(n,lo,hi)
        return type(n)=='number' and n%1==0 and n>=lo and n<=hi
    end
    local function component(manager)
        local com=read(manager,'CostumeCom')
        if valid(com) then return com end
    end
    local function ui_of(manager)
        local com=component(manager)
        local ui=com and read(com,'UICostume')
        if valid(ui) then return ui,com end
    end
    local function each(callback)
        local seen={}
        local found,linked,ready=0,0,0
        local function visit(manager,from_hall)
            if not valid(manager) or manager:GetFullName():find('Default__',1,true) then return end
            local address=manager:GetAddress()
            if seen[address] then return end
            seen[address]=true;found=found+1
            local ui,com=ui_of(manager)
            if not ui then return end
            local world=manager:GetWorld()
            -- The component's direct panel reference is the ownership link.
            -- GameInstance-owned widgets may outlive the world they cached.
            if not valid(world) then return end
            local owner=read(com,'GetOwner')
            if owner~=nil then
                local okay,value=pcall(function()return com:GetOwner()end)
                if okay and valid(value) and value:GetAddress()~=address then return end
            end
            if from_hall then linked=linked+1 end
            ready=ready+1;callback(manager,ui,com)
        end
        for _,class in ipairs({'A_PreviewCharacterManager','A_VR_PreviewCharacterManager'}) do
            for _,manager in pairs(d.objects.find(class) or {}) do
                visit(manager,false)
            end
        end
        -- This actor is already observed by the login/lobby lifecycle. Its
        -- direct reference resolves a preview created after a cached empty
        -- class query, without repeating a global actor search.
        for _,hall in pairs(d.objects.find('A_ChangeRoomManager') or {}) do
            if valid(hall) and not hall:GetFullName():find('Default__',1,true) then
                visit(read(hall,'previewCharacterManager'),true)
            end
        end
        local report='managers='..found..' panels='..ready..' via_lobby='..linked
        if report~=discovery_report then discovery_report=report;d.log('COMPONENT wardrobe discovery '..report) end
    end
    local function context(manager,ui,com,restoring)
        local open=read(manager,'CharacterUIIsOpened')==true
        if not open and not restoring then return nil,'wardrobe closed' end
        local vr=manager:GetFullName():find('A_VR_PreviewCharacterManager',1,true)~=nil
        if vr then
            if restoring then return nil,'VR uses operating-avatar lifecycle' end
            return d.vr_context(manager)
        end
        if not restoring and read(manager,'IsActived')==false then return nil,'preview inactive' end
        local actor=read(manager,'Character')
        if not valid(actor) then return nil,'preview character unavailable' end
        local role=read(ui,'CurrRole')
        local world=manager:GetWorld():GetAddress()
        local native_role=false
        for _,hall in pairs(d.objects.find('A_ChangeRoomManager') or {}) do
            if valid(hall) and not hall:GetFullName():find('Default__',1,true)
                and valid(hall:GetWorld()) and hall:GetWorld():GetAddress()==world then
                local id=read(read(hall,'DisplayedRole'),'ID')
                local preview=read(hall,'previewCharacterManager')
                if valid(preview) and preview:GetAddress()==manager:GetAddress() then
                    if restoring then role=id
                    elseif id~=role then return nil,'displayed role mismatch' end
                    native_role=true
                end
            end
        end
        if restoring and not open and not native_role then return nil,'closed preview role source unavailable' end
        if not integer(role,0,2147483647) then return nil,'wardrobe role unavailable' end
        local name=d.overlay.name(role)
        if type(name)~='string' or #name==0 then return nil,'role catalogue unavailable' end
        local slot=read(com,'CheckedSlotIndex')
        if not integer(slot,0,2) then return nil,'preset slot unavailable' end
        local key='role-id:'..role
        if not d.storage.get(key) and d.storage.get('role:'..name) then key='role:'..name end
        return {key=key,role_name=name,slot=slot,open=open,character=actor}
    end
    local function refresh(manager,ui,com)
        local value,reason=context(manager,ui,com)
        local address=manager:GetAddress()
        local report=value and ('ready role='..value.key..' slot='..value.slot) or tostring(reason)
        if report~=context_reports[address] then
            context_reports[address]=report;d.log('COMPONENT wardrobe context '..report)
        end
        if value then
            d.notifications.context(manager)
            -- The original cloud-success response cannot arrive for isolated
            -- presets. Release only the local UI cooldown flags it would reset.
            for _,field in ipairs({'IsSaveBtnCD','IsLoadBtnCD'}) do
                if read(ui,field)==true then ui[field]=false end
            end
            d.presets.apply(ui,value.slot,d.storage.get(value.key,value.slot)~=nil)
        end
        return value
    end
    local function apply(manager,value,profile)
        if value.vr_room then return d.vr_load(value,profile) end
        local path='/Script/Angelscript.A_PreviewCharacterManager:OnRolePresetEquipped'
        local operation=StaticFindObject(path)
        assert(valid(operation),'preview preset callback unavailable')
        local material_state=d.materials and d.materials.arm(manager,value,profile)
        d.overlay.override(value.key,profile)
        local okay,problem=pcall(function()
            d.publish()
            d.notifications.quiet(manager,operation,value.role_name)
            -- The new game callback can load assets asynchronously. Keep the
            -- selected profile published for its completion, without replaying it.
            assert(d.storage.put(value.key,profile),'cannot persist loaded preset')
        end)
        d.overlay.override(value.key,nil)
        d.publish()
        if d.materials then d.materials.applied(material_state,okay) end
        if not okay then error(problem) end
        return profile
    end
    local function token(value)
        return value.key..'|'..tostring(value.character:GetAddress())
    end
    local function restore_ready(manager)
        if busy or not d.suit_component then return false end
        if ready_pending[manager:GetAddress()] then return false end
        local ui,com=ui_of(manager)
        if not ui then return false end
        local value=context(manager,ui,com,true)
        if not value then return false end
        local address=manager:GetAddress()
        local identity=token(value)
        if restored[address]==identity then return true end
        local suit=d.suit_component(manager,value.character)
        if not valid(suit) or read(suit,'InitSuitCompleted')~=true then return false end
        local ready,status=d.guarded('operation')
        if not ready then return false end
        d.overlay.ingest(status)
        local profile=d.storage.get(value.key)
        if not profile then restored[address]=identity;return true end
        -- The completed character event is the application boundary. Mark it
        -- before calling the original callback to prevent nested event replay.
        restored[address]=identity;busy=true
        local okay,problem=pcall(apply,manager,value,profile)
        busy=false
        if okay then
            d.notifications.context(manager)
            d.log('COMPONENT AVATAR READY -> LOCAL RESTORE DISPATCHED role='..value.key)
        else
            restored[address]=nil
            d.log('COMPONENT AVATAR READY restore failed; local file kept: '..tostring(problem))
        end
        return okay
    end
    local function avatar_ready(manager)
        if busy or not valid(manager) then return false end
        local actor=read(manager,'Character')
        if not valid(actor) then return false end
        local address=manager:GetAddress()
        local cycle=(ready_cycles[address] or 0)+1
        ready_cycles[address]=cycle
        ready_pending[address]=cycle
        local actor_address=actor:GetAddress()
        local ui,com=ui_of(manager)
        local selected=ui and context(manager,ui,com,true)
        restored[address]=nil
        -- A pooled actor can complete another activation at the same address.
        -- Run once after the original completion broadcast has returned; a
        -- superseded activation must never apply to a newer displayed role.
        local function finish()
            if ready_cycles[address]~=cycle or not valid(manager) then return end
            ready_pending[address]=nil
            local current=read(manager,'Character')
            if not valid(current) or current:GetAddress()~=actor_address then return end
            local page,costume=ui_of(manager)
            local selection=page and context(manager,page,costume,true)
            if selected and (not selection or selected.key~=selection.key) then return end
            restore_ready(manager)
        end
        if d.defer then d.defer(finish) else finish() end
        return true
    end
    return {supports=function(manager) return component(manager)~=nil end,
        avatar_ready=avatar_ready,
        restore_ready=restore_ready,
        tick=function(events)
            local count=0
            each(function(manager,ui,com)
                events.bind_component(ui)
                if events.bind_preview then events.bind_preview(manager) end
                restore_ready(manager)
                if refresh(manager,ui,com) then count=count+1 end
            end)
            return count
        end,
        action=function(action,ui,button,status)
            local matched={}
            each(function(manager,page,com)
                if page:GetAddress()==ui:GetAddress() then matched[#matched+1]={manager,com} end
            end)
            if #matched==0 then return false end
            assert(#matched==1,'ambiguous wardrobe component owner')
            if busy then return true end
            local manager,com=matched[1][1],matched[1][2]
            local expected=read(ui,action=='load' and 'Btn_Reset' or 'Btn_Save')
            if not valid(expected) or expected:GetAddress()~=button:GetAddress() then return true end
            local value,reason=context(manager,ui,com)
            if not value then d.log('LOCAL COMPONENT PRESET waiting: '..tostring(reason));return true end
            local address=manager:GetAddress()
            ready_cycles[address]=(ready_cycles[address] or 0)+1
            ready_pending[address]=nil
            busy=true
            local okay,problem=pcall(function()
                if action=='auto' then
                    d.overlay.ingest(status)
                    if not value.vr_room then restored[manager:GetAddress()]=token(value) end
                elseif action=='save' then
                    local profile,sequence=d.overlay.preset_capture(status,value.role_name,value.slot)
                    assert(profile and sequence~=(consumed[value.role_name] or 0),
                        'no fresh preset arguments from original save handler; existing slots kept')
                    d.overlay.ingest(status)
                    assert(d.storage.put(value.key,profile,value.slot),'cannot commit local preset')
                    consumed[value.role_name]=sequence
                    if not value.vr_room then restored[manager:GetAddress()]=token(value) end
                    d.log('COMPONENT UI -> LOCAL PRESET SAVED role='..value.key..' slot='..value.slot)
                    d.notifications.context(manager)
                    d.notifications.preset_saved(value.key..'|'..value.slot)
                elseif action=='load' then
                    d.overlay.ingest(status)
                    local profile=assert(d.storage.get(value.key,value.slot),'no local preset in selected slot')
                    local result=apply(manager,value,profile)
                    if not value.vr_room then restored[manager:GetAddress()]=token(value) end
                    if value.vr_room then assert(d.storage.put(value.key,result),'cannot persist VR preset') end
                    d.log('COMPONENT UI -> LOCAL PRESET LOADED role='..value.key..' slot='..value.slot)
                    d.notifications.context(manager)
                    d.notifications.preset_loaded(value.key..'|'..value.slot)
                end
            end)
            busy=false
            refresh(manager,ui,com)
            if not okay then d.log('LOCAL COMPONENT PRESET '..action..' FAILED; saved slots kept: '..tostring(problem)) end
            return true
        end}
end
return M
