-- Lobby identities outlive the local character objects. Keep only value keys.
local Q=require('WildsDanceStudio.body_foot_orientation')
local M={}
local function guid(v)
    if not v or not v.mData1 then return end
    local k=string.pack('<I4I2I2BBBBBBBB',v.mData1&0xffffffff,v.mData2&65535,v.mData3&65535,
        v.mData4_0,v.mData4_1,v.mData4_2,v.mData4_3,v.mData4_4,v.mData4_5,v.mData4_6,v.mData4_7)
    if k~=string.rep('\0',16) then return k end
end

local function unique(t,key,value)
    if key~=nil then
        if t[key]==nil then t[key]=value else t[key]=false end
    end
end

-- A display name and a reused member slot do not identify a player.
function M.match(users,actors)
    local by_slot,by_hunter,by_short,loaded={},{},{},{}
    for _,u in ipairs(users) do
        unique(by_slot,u.slot,u)
        unique(by_hunter,u.hunter,u)
        unique(by_short,u.short,u)
    end
    for _,a in ipairs(actors) do unique(loaded,a.hunter,a) end
    local result={count=#users,matched=0,loaded=0,visible={},peers={},members={},choices={}}
    local self_count=0
    for _,u in ipairs(users) do
        local a=loaded[u.hunter]
        if a and by_hunter[u.hunter]==u and by_slot[u.slot]==u and u.slot>=0 and a.slot==u.slot
            and a.master==u.self and u.user and u.short and u.short~='' and by_short[u.short]==u then
            result.matched=result.matched+1
            if a.actor then result.loaded=result.loaded+1 end
            local key={slot=u.slot,hunter=u.hunter,user=u.user,short=u.short,index=a.index,
                actor=a.actor,object=a.object,info=a.info,platform=u.platform,index_in_list=u.index_in_list,name=u.name,
                distant=a.distant}
            if u.self then
                self_count=self_count+1
                if a.actor and not u.quest then result.me=key end
            elseif a.actor and a.visible and not u.quest then
                result.visible[#result.visible+1]=key
            end
        end
    end
    if self_count~=1 then result.me=nil end
    if result.me and result.me.platform~=nil then
        -- A lobby member can be identified before their model is in range.
        -- Only peers below can participate in a performance.
        for _,u in ipairs(users) do
            if not u.self and not u.quest and not u.restricted and u.slot>=0 and u.hunter and u.user and u.short and u.short~=''
                and u.platform==result.me.platform and by_slot[u.slot]==u
                and by_hunter[u.hunter]==u and by_short[u.short]==u then
                result.members[u.short]=u
                result.choices[#result.choices+1]=u
            end
        end
        for _,k in ipairs(result.visible) do
            if result.members[k.short] then result.peers[k.short]=k end
        end
    end
    return result
end

local function safe(restoring)
    local flow=sdk.get_managed_singleton('app.GameFlowManager')
    if not flow or flow:call('get_Loading')~=false then return false end
    if restoring then return true end
    local mission=sdk.get_managed_singleton('app.MissionManager')
    return mission and mission:call('get_IsActiveQuest')==false
        and not mission:call('get_IsQuestResult')
end

local function actor(ctrl,i,master)
    local info=ctrl and ctrl:get_field('_PlayerInfo')
    if not info or not info:call('get_Valid') or info:call('get_IsRequestedDestroy')
        or info:call('get_IsReqeustedUnregister') then return end
    local holder=info:call('get_ContextHolder')
    local pl=holder and holder:call('get_Pl')
    if not pl then return end
    local go=info:call('get_CharacterValid') and info:call('get_Object')
    local xf=go and go:call('get_Transform')
    -- Uninstantiated lobby members can also report IsMasterRow=true.
    return {slot=pl:call('get_NetworkLobbyIndex'),hunter=guid(pl:call('get_UniqueID')),
        master=info:get_address()==master:get_address(),index=i,object=go and go:get_address(),actor=xf and xf:get_address(),
        info=info:get_address(),visible=xf and go:call('get_DrawSelf') and go:call('get_UpdateSelf')},xf
end

local function lobby_list(net)
    local manager=net and net:get_field('_UserInfoManager')
    local lobby=manager and manager:get_field('_mlInfo')
    return lobby and lobby:get_field('_ListInfo')
end

local function member(row,i)
    local restricted=row:call('get_IsSocialRestriction')~=false
    return {index_in_list=i,slot=row:call('get_MemberIndex'),hunter=guid(row:call('get_HunterId')),
        user=guid(row:call('get_UserId')),short=row:call('get_ShortHunterId'),self=row:call('get_IsSelf'),
        quest=row:call('get_IsQuest'),platform=row:call('get_PlatformId'),restricted=restricted,
        name=not restricted and row:call('get_PlName') or nil}
end

function M.scan()
    if not safe() then return end
    local pm=sdk.get_managed_singleton('app.PlayerManager')
    local list=lobby_list(sdk.get_managed_singleton('app.NetworkManager'))
    local players=pm and pm:get_field('_PlayerList')
    local master=pm and pm:call('getMasterPlayer')
    if not list or not players or not master then return end
    local users,actors={},{}
    for i=0,list:get_size()-1 do
        local row=list[i]
        if row and row:call('get_IsValid') then
            users[#users+1]=member(row,i)
        end
    end
    local origin=master:call('get_CharacterValid') and master:call('get_Object')
    origin=origin and origin:call('get_Transform'):call('get_Position')
    for i=0,players:get_size()-1 do
        local a,xf=actor(players[i],i,master)
        if origin and a and a.visible then a.distant=Q.distance(origin,xf:call('get_Position'))>=20 end
        if a then actors[#actors+1]=a end
    end
    return M.match(users,actors)
end

function M.same_member(a,b)
    return a and b and a.hunter==b.hunter and a.user==b.user and a.slot==b.slot and a.short==b.short and a.platform==b.platform
end

function M.same(a,b)
    return M.same_member(a,b) and a.info==b.info and a.index==b.index and a.actor==b.actor and a.object==b.object
end

-- Keep both managed objects alive for the duration of the synchronous read.
-- Never hold a platform object or its buffer across frames.
local function current_uid(list,key,self,steam)
    local i=key.index_in_list
    local row=list and i and i>=0 and i<list:get_size() and list[i]
    if not row or not row:call('get_IsValid') then return end
    local current=member(row,i)
    if current.self~=self or current.quest or current.restricted or not M.same_member(current,key) then return end
    local uid=row:call('get_UniqueId')
    if not uid then return end
    local t=uid:get_type_definition()
    if t:get_full_name()=='via.network.utility.UniqueId' and t:get_size()==48
        and uid:call('get_Valid') and uid:call('get_ServiceType')==steam then return uid end
end

function M.identify(api,me,key)
    if not key then return nil,'select' end
    if not api.partner_id then return nil,'update' end
    if not me or key.platform~=me.platform or not safe() then return nil,'unavailable' end
    local list=lobby_list(sdk.get_managed_singleton('app.NetworkManager'))
    local steam=sdk.find_type_definition('via.network.ServiceType'):get_field('Steam'):get_data(nil)
    local own=current_uid(list,me,true,steam)
    local other=current_uid(list,key,false,steam)
    if not own or not other then return nil,'unavailable' end
    local id=api.partner_id(own:get_address(),other:get_address())
    if not id then return nil,'profile_failed' end
    return {key=key,id=id}
end

function M.resolve(key,restoring)
    if not key.index or not safe(restoring) then return end
    local pm=sdk.get_managed_singleton('app.PlayerManager')
    local players=pm and pm:get_field('_PlayerList')
    local master=pm and pm:call('getMasterPlayer')
    if not players or not master or key.index>=players:get_size() then return end
    local a,xf=actor(players[key.index],key.index,master)
    if a and not a.master and (a.visible or restoring) and key.slot==a.slot and key.hunter==a.hunter and key.actor==a.actor
        and key.info==a.info and key.object==a.object then return xf end
end
return M
