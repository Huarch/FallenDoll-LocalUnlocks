-- Apply the original customization widget states locally. No favor queries or writes.
local M={}
function M.open(log,directory,verify,settings_discovery)
    directory=directory or assert(debug.getinfo(1,'S').source:gsub('^@',''):match('^(.*[/\\])'))
    local objects=settings_discovery or dofile(directory..'object_cache.lua').open(2)
    -- Menus are discovered after native viewport attachment, not periodically
    -- while an unchanged settings widget remains alive. Older runtimes retain
    -- the bounded two-second fallback if neither native signal is available.
    local viewport_signals=0
    if not settings_discovery and type(RegisterHook)=='function' then
        for _,path in ipairs({'/Script/UMG.UserWidget:AddToViewport','/Script/UMG.UserWidget:AddToPlayerScreen'}) do
            local okay,pre,post=pcall(RegisterHook,path,function() end,function() objects.invalidate() end)
            if okay and pre and post then viewport_signals=viewport_signals+1 end
        end
    end
    if viewport_signals>0 then objects=dofile(directory..'object_cache.lua').open(false,1) end
    local originals,reported,reasons={},{},{}
    local waiting_for_widget=false
    local names={alet=true,erika=true,anya=true,celia=true,elizabeth=true,juzi=true,talon=true,galatea=true,yanshi=true,ada=true}
    local known_roles={'Alet','Erika','Anya','Celia','Elizabeth','Juzi','Talon','Galatea','YanShi','ADA'}
    local string_library,string_compare,last_role,last_string_problem
    local function read(o,key) local ok,v=pcall(function() return o[key] end);if ok then return v end end
    local function valid(o) return o and o:IsValid() end
    local function visibility(o)
        local value=read(o,'Visibility')
        if type(value)=='number' and value==math.floor(value) and value>=0 and value<=4 then return value end
        return o:GetVisibility()
    end
    local function render_opacity(o)
        local value=read(o,'RenderOpacity')
        if type(value)=='number' and value==value and value>=0 and value<=1 then return value end
        return o:GetRenderOpacity()
    end
    local function is_visible(o)
        local value=read(o,'Visibility')
        if type(value)=='number' and value==math.floor(value) and value>=0 and value<=4 then
            return value==0 or value==3 or value==4
        end
        return o:IsVisible()
    end
    local function compare_role(value)
        if type(value)~='userdata' then return end
        if not valid(string_library) or not valid(string_compare) then
            local library=StaticFindObject('/Script/Engine.Default__KismetStringLibrary')
            local compare=StaticFindObject('/Script/Engine.KismetStringLibrary:EqualEqual_StriStri')
            if not valid(library) or not valid(compare) then return end
            local fields={};local count=0
            compare:ForEachProperty(function(p)
                fields[p:GetFName():ToString()]=p:GetClass():GetFName():ToString();count=count+1
            end)
            assert(count==3 and fields.A=='StrProperty' and fields.B=='StrProperty'
                and fields.ReturnValue=='BoolProperty','native role comparison signature differs')
            string_library,string_compare=library,compare
        end
        -- Compare the original FString through the engine without converting
        -- it to a Lua string. This handles broken ToString wrappers locally.
        -- The last role still requires a fresh equality check on every use.
        if last_role and string_compare(string_library,value,last_role)==true then return last_role end
        for _,candidate in ipairs(known_roles) do
            if candidate~=last_role and string_compare(string_library,value,candidate)==true then
                last_role=candidate;return candidate
            end
        end
    end
    local function role_name(value)
        if type(value)=='string' then return value end
        -- UE4SS StrProperty Get returns FString userdata, not a Lua string.
        -- Accept only the explicit conversion; never tostring an object address.
        if value~=nil then
            local okay,name=pcall(function() return value:ToString() end)
            if okay and type(name)=='string' and #name>0 then return name end
            local matched,result=pcall(compare_role,value)
            if matched and result then
                if not last_string_problem then log('LOCAL role name resolved by native FString comparison; account data unchanged') end
                last_string_problem='native comparison active'
                return result
            end
            local problem=not matched and tostring(result) or (not okay and tostring(name) or 'empty conversion or unmatched role')
            if last_string_problem~=problem then last_string_problem=problem;log('CUSTOMIZATION role conversion unavailable: '..problem) end
        end
    end
    local tattoos=dofile(directory..'tattoos.lua').open(log,verify,role_name,is_visible)
    local function waiting(ui,reason)
        local address=ui:GetAddress()
        if reasons[address]~=reason then
            reasons[address]=reason
            log('CUSTOMIZATION waiting '..ui:GetFullName()..': '..reason)
        end
    end
    local function remember(o)
        local address=o:GetAddress()
        if not originals[address] then originals[address]={object=o,visibility=visibility(o),opacity=render_opacity(o),lock=read(o,'IsLock'),level=read(o,'UnlockLevel')} end
    end
    local function visible(ui,key,on)
        local o=read(ui,key);if not valid(o) then return end
        remember(o);local target=on and 0 or 3
        if visibility(o)~=target then o:SetVisibility(target) end
    end
    local function opacity(ui,key,on)
        local o=read(ui,key);if not valid(o) then return end
        remember(o);local target=on and 1 or 0.35
        if math.abs(render_opacity(o)-target)>0.00001 then o:SetRenderOpacity(target) end
    end
    local function option(ui,key)
        local o=read(ui,key);if not valid(o) or type(read(o,'IsLock'))~='boolean' then return end
        remember(o);if o.IsLock~=false then o.IsLock=false end
        if type(read(o,'UnlockLevel'))=='number' and o.UnlockLevel~=0 then o.UnlockLevel=0 end
        local content=read(o,'CanvasPanel_1') or read(o,'Overlay_2')
        if valid(content) then remember(content);if visibility(content)~=0 then content:SetVisibility(0) end end
        local tips=read(o,'Button_Tips');if valid(tips) then remember(tips);if visibility(tips)~=3 then tips:SetVisibility(3) end end
        if math.abs(render_opacity(o)-1)>0.00001 then o:SetRenderOpacity(1) end
    end
    local function apply(ui)
        if not valid(ui) or ui:GetFullName():find('Default__',1,true) or not is_visible(ui) then return end
        local data=read(ui,read(ui,'InHall')==true and 'CustomData' or 'FemaleData')
        local raw=data and read(data,'Name')
        local name=role_name(raw)
        if not name or #name==0 then waiting(ui,'active role name unavailable; value type='..type(raw));return end
        if not names[name:lower()] then waiting(ui,'active role is not in the supported catalogue');return end
        reasons[ui:GetAddress()]=nil
        for _,key in ipairs({'Button_HairColor','WBP_RefreshHair','Button_HighlightColor','WBP_RefreshHighlightColor','Button_NailColorCustom','Button_ToeNailColorCustom','Button_PubicHairVisible'}) do visible(ui,key,true) end
        for _,key in ipairs({'Button_HairColorTips','Button_HighlightColorTips','Button_NailColorCustomTips','Button_ToeNailColorCustomTips','Button_NaileColorTips','Button_ToeNailColorTips','Button_PubicHairVisibleTips','Button_PubicHairColorTips'}) do visible(ui,key,false) end
        for _,key in ipairs({'Overlay_Hair','Overlay_Highlight','Overlay_NailColorCustom','Overlay_ToeNailColorCustom','Overlay_PubicHairVisible'}) do opacity(ui,key,true) end
        local pubic=read(ui,'PubicHairVisible')==true
        visible(ui,'Button_PubicHairColor',pubic);visible(ui,'WBP_RefreshPubicHair',pubic);opacity(ui,'Overlay_PubicHair',pubic)
        for _,spec in ipairs({{'FingerNailCustom','Button_NailColor','WBP_RefreshNail','WG_Slider_FingerNailMetalic','Overlay_Nail'},{'ToeNailCustom','Button_ToenailColor','WBP_RefreshToenail','WG_Slider_ToeNailMetalic','Overlay_Toenail'}}) do
            local on=read(ui,spec[1])==true
            for i=2,4 do visible(ui,spec[i],on) end
            opacity(ui,spec[5],on);opacity(ui,spec[4],on)
        end
        -- Respect role-specific slider visibility; tattoo IDs remain local.
        option(ui,'WG_Slider_BreastSize');option(ui,'WG_Selecter_PubicHair')
        local tattoo=read(ui,'TattooVisible')==true
        visible(ui,'Button_TattooVisible',true);opacity(ui,'Overlay_TattooVisible',true)
        for _,key in ipairs({'Button_TattooVisibleTips','Button_TattooColorTips','Button_TattooGlowingColorTips'}) do visible(ui,key,false) end
        for _,key in ipairs({'Button_TattooColor','Button_TattooGlowingColor','WBP_RefreshTattooColor','WBP_RefreshTattooGlowingColor'}) do visible(ui,key,tattoo) end
        opacity(ui,'Overlay_TattooColor',tattoo);opacity(ui,'Overlay_TattooGlowingColor',tattoo)
        option(ui,'WG_Selecter_TattooStyle')
        tattoos.apply(ui,data,name)
        local address=ui:GetAddress()
        if not reported[address] then reported[address]=true;log('LOCAL customization controls enabled for '..name..'; account affinity unchanged') end
    end
    local function restore()
        tattoos.restore()
        for _,v in pairs(originals) do
            if valid(v.object) then pcall(function()
                v.object:SetVisibility(v.visibility);v.object:SetRenderOpacity(v.opacity)
                if v.lock~=nil then v.object.IsLock=v.lock end
                if v.level~=nil then v.object.UnlockLevel=v.level end
            end) end
        end
        originals={};reported={};reasons={};waiting_for_widget=false
    end
    return {invalidate=function() objects.invalidate() end,tick=function(ready)
        if not ready then restore();return end
        local seen={}
        for _,class in ipairs({'U_UI_InGame_ColorSetting'}) do
            local found=objects.find(class)
            if found then for _,ui in pairs(found) do
                if valid(ui) and not seen[ui:GetAddress()] then
                    seen[ui:GetAddress()]=true
                    local worked,problem=pcall(apply,ui)
                    if not worked then log('local customization UI unavailable: '..tostring(problem)) end
                end
            end end
        end
        if next(seen)==nil and not waiting_for_widget then
            log('CUSTOMIZATION waiting for an instantiated character settings widget')
        end
        waiting_for_widget=next(seen)==nil
        for address in pairs(reasons) do if not seen[address] then reasons[address]=nil end end
    end}
end
return M
