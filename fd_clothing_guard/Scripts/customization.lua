-- Apply the original customization widget states locally. No favor queries or writes.
local M={}
function M.open(log,directory,verify)
    directory=directory or assert(debug.getinfo(1,'S').source:gsub('^@',''):match('^(.*[/\\])'))
    local objects=dofile(directory..'object_cache.lua').open(2)
    local tattoos=dofile(directory..'tattoos.lua').open(log,verify)
    local originals,reported,reasons={},{},{}
    local waiting_for_widget=false
    local names={alet=true,erika=true,anya=true,celia=true,elizabeth=true,juzi=true,talon=true,galatea=true,yanshi=true,ada=true}
    local function read(o,key) local ok,v=pcall(function() return o[key] end);if ok then return v end end
    local function valid(o) return o and o:IsValid() end
    local function role_name(value)
        if type(value)=='string' then return value end
        -- UE4SS StrProperty Get returns FString userdata, not a Lua string.
        -- Accept only the explicit conversion; never tostring an object address.
        if value~=nil then
            local okay,name=pcall(function() return value:ToString() end)
            if okay and type(name)=='string' then return name end
        end
    end
    local function waiting(ui,reason)
        local address=ui:GetAddress()
        if reasons[address]~=reason then
            reasons[address]=reason
            log('CUSTOMIZATION waiting '..ui:GetFullName()..': '..reason)
        end
    end
    local function remember(o)
        local address=o:GetAddress()
        if not originals[address] then originals[address]={object=o,visibility=o:GetVisibility(),opacity=o:GetRenderOpacity(),lock=read(o,'IsLock'),level=read(o,'UnlockLevel')} end
    end
    local function visible(ui,key,on)
        local o=read(ui,key);if not valid(o) then return end
        remember(o);local target=on and 0 or 3
        if o:GetVisibility()~=target then o:SetVisibility(target) end
    end
    local function opacity(ui,key,on)
        local o=read(ui,key);if not valid(o) then return end
        remember(o);local target=on and 1 or 0.35
        if math.abs(o:GetRenderOpacity()-target)>0.00001 then o:SetRenderOpacity(target) end
    end
    local function option(ui,key)
        local o=read(ui,key);if not valid(o) or type(read(o,'IsLock'))~='boolean' then return end
        remember(o);if o.IsLock~=false then o.IsLock=false end
        if type(read(o,'UnlockLevel'))=='number' and o.UnlockLevel~=0 then o.UnlockLevel=0 end
        local content=read(o,'CanvasPanel_1') or read(o,'Overlay_2')
        if valid(content) then remember(content);if content:GetVisibility()~=0 then content:SetVisibility(0) end end
        local tips=read(o,'Button_Tips');if valid(tips) then remember(tips);if tips:GetVisibility()~=3 then tips:SetVisibility(3) end end
        if math.abs(o:GetRenderOpacity()-1)>0.00001 then o:SetRenderOpacity(1) end
    end
    local function apply(ui)
        if not valid(ui) or ui:GetFullName():find('Default__',1,true) or not ui:IsVisible() then return end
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
    return {tick=function(ready)
        if not ready then restore();return end
        local seen={}
        for _,class in ipairs({'UI_InGame_ColorSetting_C','U_UI_InGame_ColorSetting'}) do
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
