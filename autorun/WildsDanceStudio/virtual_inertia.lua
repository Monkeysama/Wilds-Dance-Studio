-- Render-only actors lack the native Motion and Chain2 update. Solve the
-- spring drivers once in song time, so a seek and a continuous take agree.
local Q=require('WildsDanceStudio.body_foot_orientation')
local Clip=require('WildsDanceStudio.implementer_clip')
local M={}
local identity={w=1,x=0,y=0,z=0}
local function clamp(x)return math.max(-1,math.min(1,x)) end

-- Implicit damped spring. Inputs are bounded before integration so a cut
-- cannot throw the distal bones beyond the limits of a normal step.
local function spring(rate)
    local x,v=nil,0
    return function(target,dt)
        if not x then x=clamp(target) end
        local h=rate*dt
        v=(v+h*(clamp(target)-x))/(1+1.12*h+h*h)
        x=x+h*v
        return clamp(x)
    end
end

local function drivers(clip,wing)
    local sway,lift,left,right=spring(15),spring(18),spring(23),spring(23)
    local prev,heading,keys=nil,nil,{}
    for i,frame in ipairs(clip.frames) do
        local hip=Clip.world(clip,'Hip',frame)
        local yaw=Q.quat({w=hip.w,x=0,y=hip.y,z=0}) or heading or identity
        local inv=Q.inverse(yaw)
        local p=frame.bones.Hip.wpos
        local dt=i>1 and frame.time-clip.frames[i-1].time or 1/clip.fps
        local dx,dy,turn=0,0,0
        if prev and dt>0 then
            local step=Q.rotate(inv,{x=prev[1]-p[1],y=0,z=p[3]-prev[3]})
            dx,dy=step.x/dt,(p[2]-prev[2])/dt
            local delta=Q.mul(inv,heading)
            turn=2*delta.w*delta.y/dt
        end
        local tilt=Q.rotate(Q.mul(inv,hip),{x=0,y=1,z=0})
        local key={sway=sway(.62*dx+.22*turn+tilt.x,dt),lift=lift(-.72*dy+.5*tilt.z,dt)}
        if wing then
            local function drive(k,sign,filter)
                local arm=Q.mul(inv,Clip.world(clip,k..'UpperArm',frame))
                local v=Q.rotate(arm,{x=sign,y=0,z=0})
                return filter(.68*v.y-.47*v.z-.38*dy+.16*sign*turn,dt)
            end
            key.L=drive('L_',1,left)
            key.R=drive('R_',-1,right)
        end
        keys[i]=key
        prev,heading=p,yaw
    end
    return keys
end

function M.bind(plan,xf,clip)
    local seen,links={},{}
    for _,c in ipairs(plan.channels) do seen[c.name]=true end
    local tail,wings,fur,tips={},{},{},{}
    for _,j in pairs(xf:call('get_Joints')) do
        local name=j:call('get_Name')
        local n=name:match('^Tail_?(%d+)$')
        if n then tail[tonumber(n)+1]=j
        elseif name:match('^[CLR]_Tail%d+_fur%d?_CH_00$') then fur[#fur+1]=j
        elseif name:match('^[LR]_Wing[UL]%d$') or name:match('^[LR]_HandW0$')
            or name:match('^[LR]_%a+W[123]$') then wings[name]=j
        elseif plan.wing and name:match('^[LR]_%a+W4_CH_end$') then
            local base=name:sub(1,-9)
            local point=Q.vec(j:call('get_BaseLocalPosition'))
            for i=3,0,-1 do
                j=j:call('get_Parent')
                if not j or j:call('get_Name')~=base..i then break end
                plan.base[base..i]=Q.vec(j:call('get_BaseLocalPosition'))
                if i==0 and j:call('get_Parent'):call('get_Name')==base:sub(1,2)..'HandW0' then
                    tips[base]=point
                    plan.rest[base..i]=Q.quat(j:call('get_BaseLocalRotation'))
                end
            end
        end
    end
    local function add(j,driver,delay,x,y,z)
        local name=j:call('get_Name')
        if not seen[name] then
            local up=j:call('get_Parent')
            plan.channels[#plan.channels+1]={name=name,parent=up:call('get_Name'),id=j:get_address()}
            seen[name]=true
        end
        links[#links+1]={name=name,driver=driver,lag=delay*clip.fps,x=x,y=y,z=z,
            rest=assert(Q.quat(j:call('get_LocalRotation')))}
    end

    -- Follow only a continuous tail. Retain authored bends (including the
    -- curled Congalala tip) and spread the total angle over the chain.
    local count=0
    while tail[count+1] do
        local up=tail[count+1]:call('get_Parent')
        if count>0 and up:get_address()~=tail[count]:get_address() then break end
        count=count+1
    end
    if count>=2 then
        local gain=(plan.multi or plan.mode=='Crawler') and .36 or plan.mode=='Swim' and .48 or 1
        local reach=math.min(.38,.045*count)
        for i=1,count do
            local t=(i-1)/(count-1)
            local weight=gain*(.82+.36*t)/math.max(count,4)
            add(tail[i],'tail',reach*t,.18*weight,1.06*weight,0)
        end
        for _,j in ipairs(fur) do
            add(j,'fur',reach+.075,0,0,.25)
        end
    end
    for _,side in ipairs({'L','R'}) do
        local k=side..'_'
        local sign=side=='L' and 1 or -1
        local root=wings[k..'WingU0']
        if root then
            local elbow=wings[k..'WingL0'] or wings[k..'WingU2'] or wings[k..'WingU1']
            local hand=wings[k..'HandW0']
            add(root,side,0,0,-sign*.13,sign*.09)
            if elbow then add(elbow,side,.045,0,sign*.24,-sign*.13) end
            if hand then add(hand,side,.09,0,-sign*.19,sign*.18) end
            -- Dragon fingers often point down local -Z. Bird feathers
            -- instead run along +/-X. Bend about the transverse axis.
            for _,finger in ipairs({'IndexW','MiddleW','RingW','PinkyW'}) do
                local base=k..finger
                local second=wings[base..'2']
                if second and wings[base..'1'] then
                    local v=second:call('get_BaseLocalPosition')
                    local axial=math.abs(v.z)>math.abs(v.x)
                    for n=1,3 do
                        local joint=wings[base..n]
                        if joint then
                            local gain=.10-.012*n
                            add(joint,side,.095+.035*n,axial and gain or 0,0,axial and 0 or sign*gain)
                        end
                    end
                end
            end
        end
    end
    if #links>0 then
        plan.inertia={links=links,keys=drivers(clip,next(wings)~=nil),tips=tips,tail=count>=2}
    end
end

-- On a downstroke the membrane may reach the floor before the wrist.
-- Reconstruct the fingertips in the yaw-only scapula frame and roll the
-- whole wing up by the minimum angle needed to clear the standing plane.
local function clear_wings(plan,p,at)
    local base=plan.base
    local y,q=at.y,p.Hip
    for n=0,plan.spines do
        local key=n==plan.spines and 'Chest' or 'Spine'..n
        y=y+Q.rotate(q,base[key]).y
        q=Q.mul(q,p[key])
    end
    for _,k in ipairs({'L_','R_'}) do
        local sign=k=='L_' and 1 or -1
        local root=k..'WingU0'
        local height=y+Q.rotate(q,base[k..'ScapulaW']).y+base[root].y
        local wrist,rot={x=0,y=0,z=0},p[root]
        for _,suffix in ipairs({'WingU1','WingL0','HandW0'}) do
            wrist=Q.add(wrist,Q.rotate(rot,base[k..suffix]))
            rot=Q.mul(rot,p[k..suffix])
        end
        local raise=0
        for key,tip in pairs(plan.inertia.tips) do
            if key:sub(1,2)==k then
                local point=tip
                for n=3,0,-1 do
                    local name=key..n
                    point=Q.add(base[name],Q.rotate(p[name] or plan.rest[name],point))
                end
                point=Q.add(wrist,Q.rotate(rot,point))
                local clearance=.065*plan.height-height
                if point.y<clearance and sign*point.x>0 then
                    local r=math.sqrt(point.x^2+point.y^2)
                    raise=math.max(raise,math.asin(clamp(clearance/r))-math.atan(point.y,sign*point.x))
                end
            end
        end
        if raise>0 then
            p[root]=Q.mul({w=math.cos(raise*.5),x=0,y=0,z=sign*math.sin(raise*.5)},p[root])
        end
    end
end

function M.apply(plan,p,at,i,f)
    local state=plan.inertia
    local keys=state.keys
    for _,link in ipairs(state.links) do
        local at=math.max(1,i+f-link.lag)
        local index=math.floor(at)
        local a,b,t=keys[index],keys[index+1] or keys[index],at-index
        local x,y,z
        if link.driver=='tail' then
            x=link.x*(a.lift+t*(b.lift-a.lift))
            y=link.y*(a.sway+t*(b.sway-a.sway))
            z=0
        else
            local key=link.driver=='fur' and 'sway' or link.driver
            local v=a[key]+t*(b[key]-a[key])
            x,y,z=link.x*v,link.y*v,link.z*v
        end
        local bend=Q.quat({w=1,x=x*.5,y=y*.5,z=z*.5})
        p[link.name]=Q.mul(p[link.name] or link.rest,bend)
    end
    if next(state.tips) then clear_wings(plan,p,at) end
end

return M
