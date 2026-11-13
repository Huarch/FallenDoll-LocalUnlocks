-- Validate the interfaces used by native helpers once at initialization.
-- No game version, ownership, cloud value, periodic scan or game call is used.
local M={}
local contracts={["clothing"]={{["path"]="/Script/Paralogue.EquippedClothes",["fields"]={["ID"]={0,"IntProperty"},["Type"]={4,"EnumProperty"},["Stat"]={8,"IntProperty"}}},{["path"]="/Script/Paralogue.ClothesColors",["fields"]={["Colors"]={0,"ArrayProperty"},["bApplyToAll"]={16,"BoolProperty"},["bApplyGlossinessToAll"]={17,"BoolProperty"},["bCustomClothColor"]={18,"BoolProperty"}}},{["path"]="/Script/Paralogue.ClothesColorCell",["fields"]={["Type"]={0,"EnumProperty"},["IndexArray"]={8,"ArrayProperty"},["ColorArray"]={24,"ArrayProperty"},["RoughnessArray"]={40,"ArrayProperty"}}},{["path"]="/Script/Paralogue.RolesSystemProxy:ClothesEquip",["fields"]={["RoleName"]={0,"StrProperty"},["WantToWear"]={16,"ArrayProperty"}}},{["path"]="/Script/Paralogue.RolesSystemProxy:ClothesEquipPreset",["fields"]={["RoleName"]={0,"StrProperty"},["SlotIndex"]={16,"IntProperty"}}},{["path"]="/Script/Paralogue.RolesSystemProxy:ClothesModifyColor",["fields"]={["RoleName"]={0,"StrProperty"},["ClothesColors"]={16,"StructProperty"}}},{["path"]="/Script/Paralogue.RolesSystemProxy:ClothesSavePreset",["fields"]={["RoleName"]={0,"StrProperty"},["SlotIndex"]={16,"IntProperty"},["WornClothes"]={24,"ArrayProperty"},["Appearance"]={40,"StructProperty"},["ClothesColors"]={104,"StructProperty"}}},{["path"]="/Script/Paralogue.RolesSystemProxy:GetRoleWornClothes",["fields"]={["RoleName"]={0,"StrProperty"},["ReturnValue"]={16,"ArrayProperty"}}},{["path"]="/Script/Paralogue.RolesSystemProxy:GetClothesColor",["fields"]={["RoleName"]={0,"StrProperty"},["ClothesColors"]={16,"StructProperty"}}},{["path"]="/Script/Paralogue.RolesSystemProxy:GetRoleOwnedAndNewClothes",["fields"]={["RoleName"]={0,"StrProperty"},["owned"]={16,"ArrayProperty"},["New"]={32,"ArrayProperty"}}},{["path"]="/Script/Paralogue.RolesSystemProxy:GetRoleAllClothes",["fields"]={["RoleName"]={0,"StrProperty"},["DefaultShow"]={16,"ArrayProperty"},["ShowIfOwn"]={32,"ArrayProperty"}}}},["appearance"]={{["path"]="/Script/Paralogue.FemaleAppearance",["fields"]={["FloatConfig"]={0,"ArrayProperty"},["BoolConfig"]={16,"ArrayProperty"},["ColorConfig"]={32,"ArrayProperty"},["SocksCustom"]={48,"ArrayProperty"}}},{["path"]="/Script/Paralogue.FemaleAppFloatEntry",["fields"]={["Key"]={0,"EnumProperty"},["Value"]={4,"FloatProperty"}}},{["path"]="/Script/Paralogue.FemaleAppBoolEntry",["fields"]={["Key"]={0,"EnumProperty"},["Value"]={1,"BoolProperty"}}},{["path"]="/Script/Paralogue.FemaleAppColorEntry",["fields"]={["Key"]={0,"EnumProperty"},["Value"]={4,"StructProperty"}}},{["path"]="/Script/Paralogue.FemaleAppSocksCustomEntry",["fields"]={["Key"]={0,"IntProperty"},["Value"]={4,"FloatProperty"}}},{["path"]="/Script/Paralogue.RolesSystemProxy:SetRoleAppearance",["fields"]={["RoleName"]={0,"StrProperty"},["Appearance"]={16,"StructProperty"}}},{["path"]="/Script/Paralogue.RolesSystemProxy:GetRoleAppearance",["fields"]={["RoleName"]={0,"StrProperty"},["Appearance"]={16,"StructProperty"}}}},["pose"]={{["path"]="/Script/Paralogue.PlayerOwnedCards",["fields"]={["AllCards"]={0,"ArrayProperty"},["LearnCards"]={16,"MapProperty"},["OwnerCards"]={96,"ArrayProperty"},["NoReadCards"]={112,"ArrayProperty"}}},{["path"]="/Script/Paralogue.FemaleRole",["fields"]={["Index"]={0,"ByteProperty"},["Name"]={8,"StrProperty"},["ID"]={24,"IntProperty"},["MaxStamina"]={28,"IntProperty"}}},{["path"]="/Script/Paralogue.CardPackSystemProxy:GetPlayerOwnedCards",["fields"]={["ReturnValue"]={0,"StructProperty"}}},{["path"]="/Script/Paralogue.CardPackSystemProxy:LearnOneCard",["fields"]={["PlayerId"]={0,"IntProperty"},["CardId"]={4,"IntProperty"}}},{["path"]="/Script/Paralogue.CardPackSystemProxy:ReadOneCard",["fields"]={["CardId"]={0,"IntProperty"},["ReturnValue"]={4,"IntProperty"}}},{["path"]="/Script/Paralogue.RolesSystemProxy:GetAllRoles",["fields"]={["ReturnValue"]={0,"ArrayProperty"}}},{["path"]="/Script/Paralogue.RolesSystemProxy:GetAllFemales",["fields"]={["ReturnValue"]={0,"ArrayProperty"}}},{["path"]="/Script/Paralogue.RolesSystemProxy:GetCurrentRole",["fields"]={["ReturnValue"]={0,"StructProperty"}}},{["path"]="/Script/Paralogue.RolesSystemProxy:SetCurrentRoleByName",["fields"]={["RoleName"]={0,"StrProperty"}}},{["path"]="/Script/Paralogue.BattlePassSystemProxy:IsPremium",["fields"]={["BPID"]={0,"IntProperty"},["ReturnValue"]={4,"BoolProperty"}}},{["path"]="/Script/Paralogue.BattlePassSystemProxy:Req_BattlePassClaimReward",["fields"]={["ID"]={0,"IntProperty"},["Lv"]={4,"IntProperty"},["bPremium"]={8,"BoolProperty"},["bOneKey"]={9,"BoolProperty"}}},{["path"]="/Script/Paralogue.PlayerDataSubSystem:GetClientCardList",["fields"]={["ReturnValue"]={0,"ArrayProperty"}}}}}
function M.check(scope)
    local okay,reason=pcall(function()
        assert(type(StaticFindObject)=='function','reflection lookup unavailable')
        local contract=assert(contracts[scope],'unknown interface scope')
        for _,spec in ipairs(contract) do
            local object=StaticFindObject(spec.path)
            assert(object and object:IsValid(),'interface missing: '..spec.path)
            local actual,count={},0
            object:ForEachProperty(function(property)
                local name=property:GetFName():ToString()
                local kind=property:GetFullName():match('^(%S+) ')
                assert(not actual[name],'duplicate interface field: '..spec.path..':'..name)
                actual[name]={property:GetOffset_Internal(),kind};count=count+1
            end)
            local expected_count=0
            for name,expected in pairs(spec.fields) do
                expected_count=expected_count+1
                local field=actual[name]
                assert(field and field[1]==expected[1] and field[2]==expected[2],
                    'interface field changed: '..spec.path..':'..name)
            end
            assert(count==expected_count,'interface field count changed: '..spec.path)
        end
    end)
    return okay,okay and nil or tostring(reason)
end
return M
