-- Local manager catalogue and wardrobe copies only. Never touches a roles,
-- inventory, purchase or save-game object. Native upload guard is a caller gate.
local M={}
function M.open(log,arrays)
    local warned={}
    local function read(o,key)
        local okay,result=pcall(function() return o[key] end)
        if okay then return result end
    end
    local function array(o,key,callback)
        local value=read(o,key)
        arrays.each(value,callback)
    end
    local function valid(o) return o and o:IsValid() end
    local function belongs(o,ui)
        for _=1,24 do
            if not valid(o) then return false end
            if o:GetAddress()==ui:GetAddress() then return true end
            o=o:GetOuter()
        end
        return false
    end
    return {apply=function(manager,ui)
        local available,rows={},{}
        array(manager,'ClothingList',function(group)
            array(group,'Clothing',function(row)
                local present=false
                array(row,'Inclusion',function(part)
                    local id=read(part,'GoodID')
                    if type(id)=='number' and id>=1 and id==math.floor(id) then
                        available[id]=true;present=true
                    end
                end)
                if present then rows[#rows+1]=row end
            end)
        end)
        local manager_changes,ui_changes=0,0
        local function mark(row,local_catalog)
            if read(row,'IsOwned')~=false then return end
            local supported=false
            array(row,'Inclusion',function(part) if available[read(part,'GoodID')] then supported=true end end)
            if not supported then return end
            row.IsOwned=true
            assert(read(row,'IsOwned')==true,'local ownership flag write rejected')
            if local_catalog then manager_changes=manager_changes+1 else ui_changes=ui_changes+1 end
        end
        -- EquipClothing_Internal consults this catalogue's IsOwned, not the
        -- UI label. This is the missing layer in the previous UI-only Mod.
        for _,row in ipairs(rows) do mark(row,true) end
        if valid(ui) then
            array(ui,'CurrentItemDatas',function(row) mark(row,false) end)
            array(ui,'ShowItems',function(row) mark(read(row,'Data') or row,false) end)
            -- Recycled items have the global UI outer, so scope by the page's
            -- explicit pool rather than guessing object ancestry.
            array(ui,'ItemPool',function(widget)
                local data=read(widget,'Data');if data then mark(data,false) end
            end)
            for _,class in ipairs({'UICostumeItem_2_C','U_UICostumeItem_2'}) do
                local okay,items=pcall(FindAllOf,class)
                if okay and items then
                    for _,widget in pairs(items) do
                        if valid(widget) and belongs(widget,ui) then
                            local data=read(widget,'Data')
                            if data then mark(data,false) end
                        end
                    end
                end
            end
            if manager_changes+ui_changes>0 then
                local f=StaticFindObject('/Script/Angelscript.U_UICostume:OnShopRefresh')
                if f and f:IsValid() then f(ui)
                elseif not warned.refresh then warned.refresh=true;log('local ownership UI refresh function unavailable') end
            end
        end
        if manager_changes+ui_changes>0 then
            log('LOCAL OWNED catalogue='..manager_changes..' UI='..ui_changes..'; native account inventory untouched')
        end
        return next(available)~=nil
    end}
end
return M
