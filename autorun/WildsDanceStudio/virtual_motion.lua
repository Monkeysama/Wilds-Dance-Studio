-- Display meshes only. Keep their own rest axes and offsets.
local Q=require('WildsDanceStudio.body_foot_orientation')
local Feet=require('WildsDanceStudio.virtual_feet')
local M={}
M.prepare_feet=Feet.prepare
local identity={w=1,x=0,y=0,z=0}
local function axis(k,angle)
    local q={w=math.cos(angle*.5),x=0,y=0,z=0}
    q[k]=math.sin(angle*.5)
    return q
end

local function role(key,plan)
    if key=='Hip' or key=='Chest_2' then return 'body' end
    if key=='Head' or key=='head' or key=='j_kao' or key=='j_face' then return 'look' end
    if key=='Chest' or key=='Chest1' or key=='Spine0' then return 'bend' end
    if key:match('^Neck%d+$') then return 'neck' end
    if key:match('^Tail[0-4]?$') or key=='Tail_00' then return 'tail',tonumber(key:sub(-1)) or 0 end
    local tentacle=key:match('^Tentacle(%d+)_CH_00$')
    if tentacle then return 'wave',tonumber(tentacle) end
    local part=key:sub(3):lower()
    if not key:match('^[LR]_') then return end
    if plan.trails then
        local link=part:match('^blade[ul]([0-8])$')
        if link then return 'trail',tonumber(link) end
    end
    if plan.longArms then
        local digit=part:match('^arm([1-7])$')
        if digit then return 'curl',tonumber(digit) end
        local pair,link=part:match('^multi(%d+)_leg(%d+)$')
        if pair and (tonumber(link)==0 or tonumber(link)>=7) then
            return 'tendril',tonumber(link),tonumber(pair)
        end
    end
    if part:match('^wing%d?$') or part:match('^wing%d_0$') or part:match('^multi%d+_wing0$')
        or part=='wingu0' then return 'wing' end
    if part=='armu0' or part=='arm0' or part=='j_ude_a' or part=='j_hasami' then return 'arm' end
    if part=='legu0' or part=='leg' or part:match('^j_.*asi_a$') then return 'leg' end
    local n,link=part:match('^multi(%d+)_leg([01])$')
    if n then return 'multi',tonumber(n)*2+tonumber(link) end
    if part:match('^syokusyu%d+_0$') then return 'wave',tonumber(part:match('%d+')) end
end

-- Only evaluate ancestors of animated joints and possible contact points.
-- Parent order in get_Joints is not guaranteed.
function M.bind(xf,a,clip)
    local free=a.motion=='Hover' or a.motion=='Swim' or a.motion=='Tendrils' and a.kind~='Large monster'
        and not xf:call('getJointByName','Foot')
    local lift=free and .26*a.span or 0
    local h=(a.high-a.low)*.5+lift
    local plan={simple=true,mode=a.motion,channels={},chain={},positions={},frames=clip.frames,
        height=h,radius=a.span*.61,low=a.low,lift=lift,tiny=a.span<2}
    local carrier=a.motion=='Tendrils' and xf:call('getJointByName','L_Multi0_Leg7')
    plan.longArms=carrier and carrier:call('get_Parent'):call('get_Name')=='L_Multi0_Leg0'
    plan.flatArms=plan.longArms and xf:call('getJointByName','L_Multi0_Leg0_Offset')~=nil
    plan.trails=a.code=='Em0160_00_0' or a.code=='Em0160_50_0'
    plan.necks=0
    local seen={}
    local function add(j)
        local k=j:call('get_Name')
        if k=='root' then return end
        if seen[k] then return seen[k] end
        local up=assert(j:call('get_Parent'),'Unsupported monster skeleton')
        local parent=add(up)
        local c={name=k,id=j:get_address(),parent=up:call('get_Name'),up=parent,
            p=assert(Q.vec(j:call('get_BaseLocalPosition'))),q=assert(Q.quat(j:call('get_BaseLocalRotation')))}
        c.role,c.index,c.pair=role(k,plan)
        if c.role=='neck' then plan.necks=plan.necks+1 end
        c.sign=k:sub(1,2)=='R_' and -1 or 1
        if c.role or not parent then plan.channels[#plan.channels+1]=c end
        if c.role=='body' then plan.anchor=k end
        if c.role=='look' then plan.head=k end
        plan.chain[#plan.chain+1]=c
        seen[k]=c
        return c
    end
    for _,j in pairs(xf:call('get_Joints')) do
        local k=j:call('get_Name')
        local toe=not free and (k:match('^[LR]_Middle[FH]%d$') or k:match('^[LR]_Foot%d$')
            or k:match('^[LR]_Multi%d+_Leg%d+$') or k:match('^[LR]_j_.*asi_d$'))
        local paw=a.motion=='Stride' and (k:match('^[LR]_Hand%d$') or k:match('^[LR]_MiddleH%d$'))
        local endcap=plan.trails and k:match('^[LR]_Blade[UL]9_end$')
        if role(k,plan) or toe or paw or endcap or k:match('^Spine%d+$') or k=='waist' then add(j).toe=toe end
    end
    assert(plan.anchor,'Unsupported monster skeleton')
    if (a.motion=='Stride' or a.motion=='Crawler') and seen.Hip then Feet.bind(plan,seen) end
    plan.head=plan.head or plan.anchor
    return plan
end

local function swing(c,plan,bend,look,arms,legs,time)
    local role,n,sign=c.role,c.index,c.sign
    local k=sign>0 and 'L_' or 'R_'
    local arm,leg=arms[k],legs[k]
    if role=='bend' then return bend end
    if role=='look' then return plan.necks>0 and Q.slerp(identity,look,.45) or look end
    if role=='neck' then return Q.slerp(identity,look,.55/plan.necks) end
    if role=='wing' then
        if plan.trails then return axis('z',sign*(.31+.26*arm.y)) end
        local flap=plan.mode=='Hover' and .26*math.sin(time*14) or .12
        return axis('z',sign*(flap+.45*arm.y))
    end
    if role=='arm' then return axis('x',-.44*arm.z-.35*arm.y) end
    if role=='curl' then
        local phase=time*3.5-.62*n+sign
        return Q.mul(axis('x',-.08*arm.y+.07*math.sin(phase)),axis('y',.06*sign*math.cos(phase)))
    end
    if role=='tendril' then
        -- In both octopus rigs links 1..7 are siblings. Move their common
        -- carrier, then send the wave down the serial segment starting at 7.
        local phase=time*3.2+sign+c.pair*2.1
        if n==0 then
            local drop=plan.flatArms and .32 or 0
            return Q.mul(axis('x',drop+.048*math.sin(phase)-.04*leg.z),axis('y',sign*.12*arm.z))
        end
        phase=phase-(n-7)*.58
        return Q.mul(axis('x',-.022+.04*math.cos(phase)),axis('y',sign*(.08*math.sin(phase)+.045*arm.y)))
    end
    if role=='leg' then return axis('x',-.48*leg.z) end
    if role=='tail' then
        if plan.inertia and plan.inertia.tail and plan.mode~='Swim' then return identity end
        local wave=plan.mode=='Swim' and .25 or .077
        return axis('y',wave*math.sin(time*5-n*.7)+.11*(arms.L_.y-arms.R_.y))
    end
    if role=='wave' or role=='multi' and plan.mode=='Tendrils' then
        if plan.longArms then return identity end
        return axis('x',.19*math.sin(time*4+n*1.3)+.23*arm.y)
    end
    if role=='multi' then
        if n%2==1 then return identity end
        local step=n%4==0 and leg or legs[sign>0 and 'R_' or 'L_']
        return axis('z',sign*(.32*step.z+.12*arm.y))
    end
    return identity
end

function M.pose(plan,w,at,i,f)
    local a,b=plan.frames[i],plan.frames[i+1] or plan.frames[i]
    local time=a.time+f*(b.time-a.time)
    local yaw=Q.quat({w=w.Hip.w,x=0,y=w.Hip.y,z=0}) or identity
    if plan.trails then plan.heading,plan.time=yaw,time end
    local inv=Q.inverse(yaw)
    local tilt=Q.slerp(identity,Q.mul(inv,w.Hip),plan.supports and .12 or .23)
    local turn=Q.mul(plan.turn or yaw,plan.longArms and Q.slerp(identity,tilt,.32) or tilt)
    local bend=Q.slerp(identity,Q.mul(Q.inverse(w.Hip),w.Chest),.25)
    local look=Q.slerp(identity,Q.mul(Q.inverse(w.Chest),w.Head),.67)
    local arms,legs={},{}
    for _,k in ipairs({'L_','R_'}) do
        arms[k]=Q.rotate(Q.mul(inv,w[k..'UpperArm']),{x=k=='L_' and 1 or -1,y=0,z=0})
        legs[k]=Q.rotate(Q.mul(inv,w[k..'Thigh']),{x=0,y=-1,z=0})
    end
    local p,lowest={},math.huge
    for _,c in ipairs(plan.chain) do
        local q=Q.mul(c.q,swing(c,plan,bend,look,arms,legs,time))
        if not c.up then
            q=Q.mul(turn,q)
            c.point,c.world=Q.rotate(turn,c.p),q
        else
            c.point=Q.add(c.up.point,Q.rotate(c.up.world,c.p))
            c.world=Q.mul(c.up.world,q)
        end
        if c.toe then lowest=math.min(lowest,c.point.y) end
        if c.role or not c.up then p[c.name]=q end
    end
    -- Allow a small pad below the lowest toe. All root siblings, including
    -- the split spine, share one rigid translation.
    local dy=at.y-plan.height
    if plan.supports then
        Feet.solve(plan,p,at,plan.turn or yaw,i,f)
        for _,c in ipairs(plan.chain) do
            if c.up then
                c.point=Q.add(c.up.point,Q.rotate(c.up.world,c.p))
                c.world=Q.mul(c.up.world,p[c.name] or c.q)
            end
        end
    elseif plan.lift>0 then
        at.y=plan.lift-plan.low+math.max(-plan.lift*.5,dy)
    elseif lowest<math.huge then
        at.y=-lowest+.025*plan.height+math.max(0,dy)
    else
        at.y=-plan.low+math.max(0,dy)
    end
    for _,c in ipairs(plan.channels) do
        if c.parent=='root' then plan.positions[c.name]=Q.add(at,c.point) end
    end
    return p,at
end

-- Arkveld has two parallel rows of joints on each wing, extending along
-- local -Z. Turn them together after the wrist springs have been sampled.
function M.trails(plan,p,at,i,f)
    local keys=plan.inertia.keys
    local a,b=keys[i],keys[i+1] or keys[i]
    for _,c in ipairs(plan.chain) do
        if c.up then
            c.point=Q.add(c.up.point,Q.rotate(c.up.world,c.p))
            if c.role=='trail' then
                local k=c.sign>0 and 'L' or 'R'
                local arm=a[k]+f*(b[k]-a[k])
                local t=c.index/8
                local phase=plan.time*3.6-3.4*t
                local sweep=1.19-1.1*t+.23*arm+.14*math.sin(phase)
                local elevation=-.18+.30*arm+.15*math.sin(phase+1.3)+.09*t
                local room=at.y+c.point.y-.09*plan.height
                -- Longest link is 2 model units. Do not flatten the entire
                -- extension just because the final segment nears the floor.
                elevation=math.max(elevation,math.asin(math.max(-1,math.min(1,-room/2))))
                local world=Q.mul(plan.heading,Q.mul(axis('y',-c.sign*sweep),axis('x',elevation)))
                p[c.name]=Q.mul(Q.inverse(c.up.world),world)
            end
            c.world=Q.mul(c.up.world,p[c.name] or c.q)
        end
    end
end

return M
