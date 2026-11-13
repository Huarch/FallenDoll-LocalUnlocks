-- Use the signed game's mapped TopTips Blueprint and native UMG operations.
-- Only the preset success widget on the invoked manager is silenced.
local M={}
function M.open(log)
    local context,world_address
    local startup_shown=false
    local tips={}
    local recent={}
    local retry_after=0
    local last_problem
    local function read(o,key)
        local okay,value=pcall(function() return o[key] end)
        if okay then return value end
    end
    local function valid(o)
        local okay,value=pcall(function() return o and o:IsValid() end)
        return okay and value==true
    end
    local function remove(tip)
        if not valid(tip) then return end
        pcall(function() tip:StopAllAnimations() end)
        -- Hide before removal, including if removal is unavailable during travel.
        pcall(function() tip:SetVisibility(1) end) -- ESlateVisibility::Collapsed
        pcall(function() tip:RemoveFromParent() end)
    end
    local function silence(manager)
        local tip=read(manager,'LoadSuccTip')
        if valid(tip) then
            remove(tip)
            -- Original delayed callback checks validity before using this field.
            local okay,problem=pcall(function() manager.LoadSuccTip=nil end)
            if not okay then log('preset tip field cleanup unavailable: '..tostring(problem)) end
        end
    end
    local function report(problem)
        problem=tostring(problem)
        if problem~=last_problem then last_problem=problem;log('notification waiting: '..problem) end
    end
    local function native_tip(message)
        -- New builds removed the old TopTips asset. Attach native UMG controls
        -- to this verified wardrobe's existing canvas; no guessed asset path.
        local host=read(context,'WidgetCharacter')
        if not valid(host) then host=read(context,'NewWidget') end
        local tree=valid(host) and read(host,'WidgetTree')
        local canvas=valid(tree) and read(tree,'RootWidget')
        local canvas_class=StaticFindObject('/Script/UMG.CanvasPanel')
        assert(valid(canvas) and valid(canvas_class) and canvas:IsA(canvas_class),
            'wardrobe notification canvas unavailable')
        local border_class=StaticFindObject('/Script/UMG.Border')
        local text_class=StaticFindObject('/Script/UMG.TextBlock')
        assert(valid(border_class) and valid(text_class),'native notification classes unavailable')
        local border=StaticConstructObject(border_class,tree)
        assert(valid(border),'native notification border unavailable')
        local okay,problem=pcall(function()
            local slot=canvas:AddChildToCanvas(border)
            assert(valid(slot),'native notification slot unavailable')
            local text=StaticConstructObject(text_class,tree)
            assert(valid(text),'native notification text unavailable')
            border:SetContent(text)
            text:SetText(FText(message))
            local font=text.Font;font.Size=20;text:SetFont(font)
            local color=text.ColorAndOpacity
            color.SpecifiedColor.R=1;color.SpecifiedColor.G=1;color.SpecifiedColor.B=1;color.SpecifiedColor.A=1
            text:SetColorAndOpacity(color)
            local brush=border.BrushColor;brush.R=0.025;brush.G=0.025;brush.B=0.025;brush.A=0.94
            border:SetBrushColor(brush)
            local padding=border.Padding
            padding.Left=20;padding.Right=20;padding.Top=10;padding.Bottom=10
            border:SetPadding(padding)
            local layout=slot.LayoutData
            layout.Anchors.Minimum.X=0.5;layout.Anchors.Minimum.Y=0
            layout.Anchors.Maximum.X=0.5;layout.Anchors.Maximum.Y=0
            slot:SetAnchors(layout.Anchors)
            layout.Alignment.X=0.5;layout.Alignment.Y=0;slot:SetAlignment(layout.Alignment)
            -- Reuse a reflected Vector2D rather than constructing a guessed
            -- script struct when passing a native UFunction parameter.
            local position=slot:GetPosition();position.X=0;position.Y=45;slot:SetPosition(position)
            slot:SetAutoSize(true);slot:SetZOrder(10000)
            border:SetVisibility(3) -- HitTestInvisible: never intercept input.
            for i=#tips,1,-1 do
                if tips[i].native then remove(tips[i].widget);table.remove(tips,i) end
            end
        end)
        if not okay then remove(border);error(problem) end
        return border
    end
    local function show(message,seconds)
        if not valid(context) then return false end
        local tip
        local okay,problem=pcall(function()
            local world=context:GetWorld()
            assert(valid(world) and world:GetAddress()==world_address,'UI world changed')
            local modern=valid(read(context,'CostumeCom'))
            local class=not modern and LoadAsset('/Game/Core/GUI/SelectMode/SelectMoodNew/UI_TopTips.UI_TopTips_C') or nil
            if not valid(class) then
                tip=native_tip(message)
                tips[#tips+1]={widget=tip,world=world_address,expires=os.time()+seconds,native=true}
                if type(ExecuteWithDelay)=='function' and type(ExecuteInGameThread)=='function' then
                    pcall(ExecuteWithDelay,seconds*1000,function()
                        pcall(ExecuteInGameThread,function() remove(tip) end)
                    end)
                end
                return
            end
            local library=StaticFindObject('/Script/UMG.Default__WidgetBlueprintLibrary')
            local create=StaticFindObject('/Script/UMG.WidgetBlueprintLibrary:Create')
            assert(valid(library) and valid(create),'native UMG widget factory unavailable')
            tip=create(library,context,class,nil)
            assert(valid(tip),'TopTips widget creation failed')
            local text=read(tip,'CommonRichTextBlock_Text')
            assert(valid(text),'TopTips text binding unavailable')
            text:SetText(FText(message))
            tip:SetRenderOpacity(1)
            tip:SetVisibility(4) -- SelfHitTestInvisible, same noninteractive toast.
            tip:AddToViewport(0)
            local intro=read(tip,'Intro')
            if valid(intro) then tip:PlayAnimation(intro,0,1,0,1,false) end
            tips[#tips+1]={widget=tip,world=world_address,expires=os.time()+seconds}
        end)
        if not okay then remove(tip);report(problem);return false end
        last_problem=nil
        log('local notification shown: '..message)
        return true
    end
    local function preset_notice(action,key,message)
        local now=os.time()
        local identity=action..'|'..key
        -- Save and load have separate duplicate windows for the same slot.
        if recent[identity] and now-recent[identity]<2 then return end
        if show(message,4) then recent[identity]=now end
        for k,t in pairs(recent) do if now-t>4 then recent[k]=nil end end
    end
    return {
        context=function(manager)
            if not valid(manager) then return end
            local okay,world=pcall(function() return manager:GetWorld() end)
            if not okay or not valid(world) then return end
            context=manager;world_address=world:GetAddress()
        end,
        quiet=function(manager,operation,...)
            silence(manager)
            local result=table.pack(pcall(operation,manager,...))
            -- Always clean up, even if the original restore raises an error.
            silence(manager)
            if not result[1] then error(result[2],0) end
            return table.unpack(result,2,result.n)
        end,
        preset_loaded=function(key)
            preset_notice('load',key,'服装预设已读取（本地）')
        end,
        preset_saved=function(key)
            preset_notice('save',key,'服装预设已保存（本地）')
        end,
        tick=function(ready)
            local now=os.time()
            for i=#tips,1,-1 do
                local item=tips[i]
                if now>=item.expires or not valid(item.widget) or item.world~=world_address then
                    remove(item.widget);table.remove(tips,i)
                end
            end
            if ready~=true or startup_shown or now<retry_after then return end
            retry_after=now+3
            if show('本地内容已解锁：服装、角色、姿势与人物设置',6) then
                startup_shown=true
                log('startup local unlock notification shown once for this game session')
            end
        end,
    }
end
return M
