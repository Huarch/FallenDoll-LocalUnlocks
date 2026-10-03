-- AS UFunctions with Func=nil cannot use RegisterHook. Bind original button
-- delegates to isolated native widgets whose zero-argument function IS hookable.
-- Bridges never enter a widget tree or access purchase/account records.
local M={}
function M.open(log,on_click,on_reload)
    local bridges,bound={},{}
    local ready=false
    local allocated=0
    local reported={}
    local path='/Script/UMG.Widget:ForceLayoutPrepass'
    local function report(key,why)
        if not reported[key] then reported[key]=true;log(key..': '..tostring(why)) end
    end
    local function callback(remote)
        local okay,problem=xpcall(function()
            local object=remote:get()
            if not object or not object:IsValid() then return end
            local binding=bridges[object:GetAddress()]
            if binding and binding.ui:IsValid() and binding.button:IsValid() then
                -- This is the exact original UI and button, never a counter
                -- correlated with whatever role happens to be displayed later.
                on_click(binding.action,binding.ui,binding.button)
            end
        end,debug.traceback)
        if not okay then log('button bridge error; native upload guards kept: '..tostring(problem)) end
    end
    local function initialize()
        if ready then return true end
        local f=StaticFindObject(path)
        if not f or not f:IsValid() then return false end
        if reported.native_hook_failed then return false end
        local okay,pre,post=pcall(RegisterHook,path,function() end,callback)
        if not okay or not pre or not post then report('native_hook_failed',pre);return false end
        ready=true;log('native button delegate bridge hook installed; AS Func=0 callbacks are not hooked')
        return true
    end
    local function bind(ui,field,action,delegate_name)
        local button=ui[field]
        if not button or not button:IsValid() then return false end
        -- The signed cache proves both preset delegates are zero-argument.
        -- Use these original UI delegates, independent of custom button skins.
        delegate_name=delegate_name or (action=='save' and 'SavePreset' or 'LoadPreset')
        local source=ui[delegate_name]
        assert(source,'original '..delegate_name..' delegate unavailable')
        local address=tostring(ui:GetAddress())..':'..delegate_name
        local old=bound[address]
        if old and old.ui:GetAddress()==ui:GetAddress() and old.bridge:IsValid() then
            old.ui=ui;old.button=button
            local bindings=source:GetBindings() or {}
            for _,entry in ipairs(bindings) do
                if entry.Object and entry.Object:IsValid() and entry.Object:GetAddress()==old.bridge:GetAddress()
                    and entry.FunctionName:ToString()=='ForceLayoutPrepass' then return true end
            end
            -- Widget setup may rebuild delegates; reattach only our own pair.
            source:Add(old.bridge,'ForceLayoutPrepass')
            return true
        end
        assert(allocated<128,'button bridge instance limit reached; no more observers created')
        local class=StaticFindObject('/Script/UMG.Button')
        -- StaticFindObject does not accept the transient package as a long
        -- object path in this game. The native class already has a stable package.
        local outer=class and class:IsValid() and class:GetOuter()
        assert(class and class:IsValid() and outer and outer:IsValid(),'native bridge class/outer unavailable')
        local root=(EInternalObjectFlags or {}).RootSet
        assert(type(root)=='number' and root>0,'engine RootSet flag unavailable')
        local bridge=StaticConstructObject(class,outer,0,0,root)
        allocated=allocated+1 -- Count failed preparation too: rooted objects persist.
        assert(bridge and bridge:IsValid() and bridge:HasAnyInternalFlags(root),'native bridge not rooted; no binding installed')
        -- Actual v0.6 crash: Add -> FWeakObjectPtr -> AllocateSerialNumber ->
        -- Conv_ObjectToSoftObjectReference -> FSoftObjectPath/FString null read.
        -- Prime the weak serial through the GAME's reflected pure timer query,
        -- which binds an engine delegate without scheduling or executing it.
        -- Exact executable: K2_TimerExists -> 0x3cf3100 -> weak assignment
        -- 0x15e9b30 -> atomic serial allocation 0x15cf7b0. No address writes.
        local library=StaticFindObject('/Script/Engine.Default__KismetSystemLibrary')
        local prime=StaticFindObject('/Script/Engine.KismetSystemLibrary:K2_TimerExists')
        assert(library and library:IsValid() and prime and prime:IsValid(),
            'engine weak-reference query unavailable; delegate Add skipped')
        local exists=prime(library,bridge,'ForceLayoutPrepass')
        assert(type(exists)=='boolean','engine weak-reference query did not complete; delegate Add skipped')
        log('engine weak reference prepared before '..delegate_name..' binding; no timer created')
        local entry={ui=ui,button=button,bridge=bridge,action=action}
        bridges[bridge:GetAddress()]=entry
        source:Add(bridge,'ForceLayoutPrepass')
        local found=false
        for _,binding in ipairs(source:GetBindings() or {}) do
            if binding.Object and binding.Object:IsValid() and binding.Object:GetAddress()==bridge:GetAddress()
                and binding.FunctionName:ToString()=='ForceLayoutPrepass' then found=true end
        end
        assert(found,'original button delegate did not retain native bridge')
        bound[address]=entry
        log('original UI '..delegate_name..' delegate connected to isolated local '..action)
        return true
    end
    local function lifecycle(name,register,callback)
        if type(register)~='function' then report(name,'API unavailable');return end
        local okay,why=pcall(register,callback)
        if okay then log(name..' local restore signal installed') else report(name,why) end
    end
    lifecycle('LoadMapPostHook',RegisterLoadMapPostHook,function() on_reload('map loaded') end)
    lifecycle('BeginPlayPostHook',RegisterBeginPlayPostHook,function(remote)
        local okay,object=pcall(function() return remote:get() end)
        if not okay or not object or not object:IsValid() then return end
        local worked,relevant=pcall(function()
            local class=object:GetClass()
            for _=1,32 do
                if not class or not class:IsValid() then return false end
                local name=class:GetFullName()
                if name:find('PreviewCharacterManager',1,true) or name:find('CustomManager',1,true)
                    or name:find('ChangeRoomManager',1,true) or name:find('BaseAnimCharacter',1,true) then return true end
                class=class:GetSuperStruct()
            end
            return false
        end)
        if worked and relevant then on_reload('character/manager BeginPlay') end
    end)
    return {bind=function(ui)
        if not initialize() then return false end
        local okay,result=pcall(function()
            local save=bind(ui,'Btn_Save','save')
            local load=bind(ui,'Btn_Reset','load')
            -- ProcessEvent forwards the delegate's parameter buffer; this
            -- native zero-argument observer reads none of it. The original
            -- typed handler runs first and updates the manager. Capture that
            -- exact resulting role before a following role-switch event.
            for _,name in ipairs({'Equip','Unequip','preview'}) do
                if ui[name] then bind(ui,'Btn_Save','auto',name) end
            end
            return save and load
        end)
        if not okay then report('original button delegates unavailable',result);return false end
        return result
    end}
end
return M
