-- The secondary catalog rigs have several different twist-bone layouts.
-- Solve from their measured bend planes. Preserve the intermediate bones
-- and the whole paw in its bind orientation instead of naming a human knee.
local Q=require('WildsDanceStudio.body_foot_orientation')
local IK=require('WildsDanceStudio.leg_ik')
local Clip=require('WildsDanceStudio.implementer_clip')
local M={}
local function relative(a,b)return Q.mul(Q.inverse(a),b) end
local function scaled(v,t)return {x=v.x*t,y=v.y*t,z=v.z*t} end
local function limit(x,r)return math.max(-r,math.min(r,x)) end
local function below(c,ancestor)
    while c do
        if c==ancestor then return true end
        c=c.up
    end
end

local function measured(u,k,a,tip,source,spread)
    local upper=Q.sub(k.point,u.point)
    local ray=Q.sub(a.point,u.point)
    local h=Q.distance(k.point,u.point)
    local l=Q.distance(a.point,k.point)
    local span=Q.distance(a.point,u.point)
    -- Straight bind poses give no reliable side of the limb to bend toward.
    if h<.01 or l<.01 or span>(h+l)*.997 or -ray.y<.2*span then return end
    local reach=h+l
    return {u=u,k=k,a=a,tip=tip.name,floor=0,reach=reach,min=math.abs(h-l)+.02*reach,
        upper=upper,ray=ray,restU=u.world,restK=k.world,restA=a.world,
        hingeParent=relative(u.world,k.up.world),pawParent=relative(k.world,a.up.world),
        drop=Q.sub(tip.point,a.point),ground=tip.point.y,source=source,
        stance={x=u.point.x+limit(ray.x,spread*reach),y=0,z=u.point.z+limit(ray.z,spread*reach)}}
end

local function limb(list,side,front)
    local stem=side..(front and 'Arm' or 'Leg')
    local endkey=side..(front and 'Hand' or 'Foot')
    local digit=side..(front and 'MiddleH' or 'MiddleF')
    local u,k,a=list[stem..'U0'],list[stem..'L0'] or list[stem..'U1'],list[endkey..'0']
    if not u or not k or not a or not below(a,k) or not below(k,u) then return end
    local tip=a
    for _,name in ipairs({endkey,digit}) do
        for i=0,2 do
            local c=list[name..i]
            if below(c,a) and c.point.y<tip.point.y then tip=c end
        end
    end
    return measured(u,k,a,tip,front and (side=='L_' and 'R_' or 'L_') or side,.23)
end

-- Spider and insect limbs grow outwards. Their high joint is the second
-- pivot and the terminal fan may continue several links past the pad.
local function radial(list)
    local legs={}
    for n=0,1 do
        for _,side in ipairs({'L_','R_'}) do
            local key=side..'Multi'..n..'_Leg'
            local u,k,a=list[key..0],list[key..2],list[key..5]
            if not a or not k or not u or not below(a,k) or not below(k,u) then return end
            local tip=a
            for j=6,8 do
                local c=list[key..j]
                if below(c,a) and c.point.y<tip.point.y then tip=c end
            end
            local source=n==0 and side or (side=='L_' and 'R_' or 'L_')
            local leg=measured(u,k,a,tip,source,.65)
            if not leg then return end
            legs[#legs+1]=leg
        end
    end
    if not list.L_Multi2_Leg0 then return legs end
end

function M.bind(plan,list)
    for _,c in ipairs(plan.chain) do
        if c.up then
            c.point=Q.add(c.up.point,Q.rotate(c.up.world,c.p))
            c.world=Q.mul(c.up.world,c.q)
        else c.point,c.world=c.p,c.q end
    end
    local legs
    if plan.mode=='Crawler' then
        legs=radial(list)
        if not legs then return end
    else
        local l,r=limb(list,'L_',false),limb(list,'R_',false)
        if not l or not r then return end
        legs={l,r}
        local fl,fr=limb(list,'L_',true),limb(list,'R_',true)
        if fl and fr and fl.reach>.6*l.reach and math.abs(fl.ground-l.ground)<.35*l.reach then
            legs[3],legs[4]=fl,fr
        end
    end
    local l,r=legs[1],legs[2]
    plan.supports=legs
    plan.pad=.045*l.reach
    plan.center=plan.pad-(l.ground+r.ground)*.5
    plan.height=math.max(.3*l.reach,list.Hip.point.y+plan.center)
    for _,leg in ipairs(legs) do
        -- Append only joints that the existing pose writer does not own.
        for _,c in ipairs({leg.u,leg.k,leg.a}) do
            if not c.role then plan.channels[#plan.channels+1]=c end
            c.role='support'
        end
        local sign=leg.source=='L_' and 1 or -1
        leg.stance.x=leg.stance.x-sign*.115*plan.height
    end
end

-- The source may pirouette while a quadruped keeps its back facing the
-- stage. Remove the source heading from the step before applying the stance.
-- For a biped freeze the paw heading as well as the quiet source handle.
function M.prepare(plan,clip)
    for i,frame in ipairs(clip.frames) do
        local q=Clip.world(clip,'Hip',frame)
        local yaw=Q.quat({w=q.w,x=0,y=q.y,z=0}) or {w=1,x=0,y=0,z=0}
        local v=frame.bones.Hip.wpos
        local at={x=clip.origin[1]-v[1],y=0,z=v[3]-clip.origin[3]}
        for _,side in ipairs({'L_','R_'}) do
            local a=plan[side].track[i]
            a.turn=plan.turn or yaw
            a.step={x=a.goal.x+a.dx,y=0,z=a.goal.z+a.dz}
            if plan.turn then
                local localStep=scaled(Q.rotate(Q.inverse(yaw),Q.sub(a.step,at)),.48)
                localStep.x=localStep.x+(side=='L_' and 1 or -1)*.115*.52*plan.height/plan.ratio
                a.step=Q.add(at,Q.rotate(plan.turn,localStep))
            end
        end
    end
    for _,side in ipairs({'L_','R_'}) do
        local t=plan[side].track
        local i=1
        while i<=#t do
            local j=i
            while j<#t and t[j].lift==0 and t[j+1].lift==0
                and Q.distance(t[j].goal,t[j+1].goal)*clip.fps<.21 do j=j+1 end
            if j>=i+2 then
                local mid=t[(i+j)//2]
                -- One weight for the whole stance. Cutting a long pivot
                -- into separate anchors snaps the ankle at each boundary.
                local weight=1
                for k=i,j do
                    local turn=Q.angle(mid.turn,t[k].turn)
                    local travel=Q.distance(mid.step,t[k].step)*plan.ratio/plan.height
                    weight=math.min(weight,math.max(0,(52-turn)/30),math.max(0,(.25-travel)/.125))
                end
                for k=math.max(1,i-3),math.min(#t,j+3) do
                    local a=t[k]
                    local w=weight*math.min(1,(k-i+4)/4,(j-k+4)/4)
                    a.turn=Q.slerp(a.turn,mid.turn,w)
                    a.step=Q.add(a.step,scaled(Q.sub(mid.step,a.step),w))
                end
            end
            i=j+1
        end
    end
end

local function step(plan,side,i,f)
    local t=plan[side].track
    local a,b=t[i],t[i+1] or t[i]
    local function blend(x,y)return (x+f*(y-x))*plan.ratio end
    return {x=blend(a.step.x,b.step.x),y=blend(a.lift,b.lift),z=blend(a.step.z,b.step.z),
        turn=Q.slerp(a.turn,b.turn,f)}
end

function M.solve(plan,p,at,heading,i,f)
    local goals={L_=step(plan,'L_',i,f),R_=step(plan,'R_',i,f)}
    local jump=math.min(goals.L_.y,goals.R_.y)
    local low,high=-math.huge,math.huge
    for _,leg in ipairs(plan.supports) do
        local g=goals[leg.source]
        local goal=Q.add(g,Q.rotate(g.turn,leg.stance))
        goal.y=leg.floor+plan.pad-leg.drop.y+jump+math.min(.28*leg.reach,g.y-jump)
        leg.goal=goal
        local origin=goal.y-leg.u.point.y
        low=math.max(low,origin+leg.min)
        local dx,dz=goal.x-leg.u.point.x-at.x,goal.z-leg.u.point.z-at.z
        local h=math.sqrt((.99*leg.reach)^2-math.min((.52*leg.reach)^2,dx*dx+dz*dz))
        high=math.min(high,origin+math.min(.958*leg.reach,h))
    end
    at.y=math.min(high,math.max(low,plan.center+at.y-plan.height))
    for _,leg in ipairs(plan.supports) do
        local u,k,a=leg.u,leg.k,leg.a
        local root=Q.add(u.point,at)
        local delta=Q.sub(leg.goal,root)
        delta.y=math.min(-leg.min,delta.y)
        local room=math.sqrt(math.max(0,(.99*leg.reach)^2-delta.y^2))
        local factor=math.min(1,room/math.max(.00001,math.sqrt(delta.x^2+delta.z^2)))
        delta.x,delta.z=delta.x*factor,delta.z*factor
        local basis=Q.mul(heading,IK.rotation_between(leg.ray,Q.rotate(Q.inverse(heading),delta)))
        local knee=Q.add(root,Q.rotate(basis,leg.upper))
        local ankle=Q.add(root,Q.rotate(basis,leg.ray))
        local solution=assert(IK.solve(root,knee,ankle,Q.add(root,delta),knee))
        local q=assert(IK.rotations(root,knee,ankle,solution,u.up.world,
            Q.mul(basis,leg.restU),Q.mul(basis,leg.restK)))
        p[u.name]=q.thigh_local
        p[k.name]=relative(leg.hingeParent,q.knee_local)
        local foot=goals[leg.source].turn
        p[a.name]=relative(Q.mul(q.knee_world,leg.pawParent),Q.mul(foot,leg.restA))
        leg.contact=Q.add(solution.foot,Q.rotate(foot,leg.drop))
    end
end

return M
