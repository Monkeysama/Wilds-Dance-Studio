-- Build alternating footfalls in world space. Only the generated bone pose is written.
local Q=require('WildsDanceStudio.body_foot_orientation')
local IK=require('WildsDanceStudio.leg_ik')
local Shoe=require('WildsDanceStudio.shoe_contact')
local M={bones={{'COG','root'},{'Hip','COG'}}}
local sides={'L','R'}
for _,side in ipairs(sides) do
    local parent='Hip'
    for _,bone in ipairs({'Thigh','Knee','Shin','Foot','Instep','Toe'}) do
        local name=side..'_'..bone
        M.bones[#M.bones+1]={name,parent}
        parent=name
    end
end

local function mix(a,b,t)
    return {x=a.x+(b.x-a.x)*t,y=a.y+(b.y-a.y)*t,z=a.z+(b.z-a.z)*t}
end
local function smooth(t)return t*t*(3-2*t)end
local function arc(t)return 16*t*t*(1-t)*(1-t)end
local function horizontal(a,b)return math.sqrt((a.x-b.x)^2+(a.z-b.z)^2)end

function M.forward(model,pose,hip)
    local world={root=model.root}
    for _,bone in ipairs(M.bones) do
        local name,parent=bone[1],world[bone[2]]
        world[name]={p=Q.add(parent.p,Q.rotate(parent.q,name=='Hip' and hip or model.offset[name])),
            q=Q.mul(parent.q,pose[name])}
    end
    return world
end

local function toe_offset(model,side,foot,instep)
    return Q.rotate(foot,Q.add(model.offset[side..'_Instep'],Q.rotate(instep,model.offset[side..'_Toe'])))
end

local function ground_height(model,side,p,foot,instep,read,stand,landing)
    local offset=toe_offset(model,side,foot,instep)
    local toe=Q.add(p,offset)
    local function hit(v)return read({x=v.x,y=math.max(v.y,model.root.p.y),z=v.z})end
    local a,b=hit(p),hit(toe)
    if not a or not b then return nil end
    local ref=stand[side]
    local floor=math.max(a+ref.foot,b+ref.toe-offset.y)
    if ref.sole then
        local base=model.root.p.y
        local rear,front=Shoe.sample(ref,p,foot,read,base)
        return p.y-Shoe.gap(ref,{y=p.y-base},foot,p.y-floor,rear,front,landing)
    end
    return floor
end

local function swing(a,b,u,lift)
    local f=smooth(u)
    local p=mix(a.p,b.p,f)
    p.y=p.y+lift*arc(u)
    return {p=p,q=Q.slerp(a.q,b.q,f),instep=Q.slerp(a.instep,b.instep,f),toe=Q.slerp(a.toe,b.toe,f)}
end

function M.sample(plan,time)
    local model=plan.model
    if time<=0 then return model.initial,model.initial_hip,0 end
    if time>=plan.duration then return model.stand,model.stand_hip,#plan.steps end
    local step,index
    for i,row in ipairs(plan.steps) do
        if time<row.finish then step,index=row,i;break end
    end
    local u=(time-step.start)/(step.finish-step.start)
    local f=smooth(u)
    local body=smooth((index-1+f)/#plan.steps)
    local pose={}
    for name,q in pairs(model.initial) do pose[name]=Q.slerp(q,model.stand[name],body) end
    local moving=step.side
    local feet={L=step.feet.L,R=step.feet.R}
    feet[moving]=swing(feet[moving],step.target,u,step.lift)
    for _,side in ipairs(sides) do
        pose[side..'_Instep']=feet[side].instep
        pose[side..'_Toe']=feet[side].toe
    end

    local middle=mix(feet.L.p,feet.R.p,.5)
    local hip=mix(plan.first.Hip.p,plan.last.Hip.p,body)
    local relative=mix(plan.first_relative,plan.last_relative,body)
    hip.x,hip.z=middle.x+relative.x,middle.z+relative.z
    local lower=0
    local cog=plan.first.COG.p
    local cog_q=Q.mul(model.root.q,pose.COG)
    local function hip_local()return Q.rotate(Q.inverse(cog_q),Q.sub(hip,cog))end
    local world=M.forward(model,pose,hip_local())
    for _,side in ipairs(sides) do
        local thigh,knee,foot=world[side..'_Thigh'],world[side..'_Knee'],world[side..'_Foot']
        local target=feet[side].p
        local reach=Q.distance(thigh.p,knee.p)+Q.distance(knee.p,foot.p)-.00002
        local h=horizontal(thigh.p,target)
        if h>=reach then return nil,'return stride outside leg reach' end
        lower=math.min(lower,target.y+math.sqrt(reach*reach-h*h)-thigh.p.y)
    end
    -- Fade the small gait dip with the rotational transition at either endpoint.
    hip.y=hip.y+math.min(lower,-.035*arc(body))
    local position=hip_local()
    world=M.forward(model,pose,position)
    for _,side in ipairs(sides) do
        local prefix=side..'_'
        local thigh,knee,foot=world[prefix..'Thigh'],world[prefix..'Knee'],world[prefix..'Foot']
        local goal=feet[side]
        local solved=assert(IK.solve(thigh.p,knee.p,foot.p,goal.p))
        if Q.distance(solved.foot,goal.p)>.001 then return nil,'return foot outside leg reach' end
        local rotations=assert(IK.rotations(thigh.p,knee.p,foot.p,solved,world.Hip.q,thigh.q,knee.q))
        pose[prefix..'Thigh'],pose[prefix..'Knee']=rotations.thigh_local,rotations.knee_local
        local shin=Q.mul(rotations.knee_world,pose[prefix..'Shin'])
        pose[prefix..'Foot']=Q.mul(Q.inverse(shin),goal.q)
    end
    return pose,position,index,moving
end

function M.prepare(model,read,stand)
    local first=M.forward(model,model.initial,model.initial_hip)
    local last=M.forward(model,model.stand,model.stand_hip)
    local start,finish={},{}
    local length,clearance={},{}
    for _,side in ipairs(sides) do
        local foot,instep,toe=side..'_Foot',side..'_Instep',side..'_Toe'
        start[side]={p=first[foot].p,q=first[foot].q,instep=model.initial[instep],toe=model.initial[toe]}
        finish[side]={p=last[foot].p,q=last[foot].q,instep=model.stand[instep],toe=model.stand[toe]}
        length[side]=horizontal(start[side].p,finish[side].p)
        local p=start[side]
        local floor=ground_height(model,side,p.p,p.q,p.instep,read,stand)
        if not floor then return nil,'return start has no terrain' end
        clearance[side]=p.p.y-floor
        p=finish[side]
        floor=ground_height(model,side,p.p,p.q,p.instep,read,stand,1)
        if not floor or math.abs(p.p.y-floor)>.020 then return nil,'return stance outside terrain' end
    end
    local distance=math.max(length.L,length.R,horizontal(first.Hip.p,last.Hip.p))
    if distance<.055 then return nil end
    if math.min(clearance.L,clearance.R)>.12 then return nil,'return has no starting support' end
    local count=math.ceil(distance/.57)
    local first_side=math.abs(clearance.L-clearance.R)>.035
        and (clearance.L>clearance.R and 'L' or 'R') or (length.L>=length.R and 'L' or 'R')
    local second_side=first_side=='L' and 'R' or 'L'
    local steps,total={},0
    local feet={L=start.L,R=start.R}
    for i=1,count do
        for _,side in ipairs({first_side,second_side}) do
            local a,goal=feet[side],finish[side]
            local b=swing(start[side],goal,i/count,0)
            if i<count then
                local floor=ground_height(model,side,b.p,b.q,b.instep,read,stand)
                if not floor then return nil,'return landing has no terrain' end
                b.p.y=floor
            else b=goal end
            local stride=horizontal(a.p,b.p)
            local lift=math.min(.11,.035+stride*.14)
            local checks=math.max(4,math.ceil(stride/.07))
            for k=1,checks-1 do
                local u=k/checks
                local foot=swing(a,b,u,0)
                local floor=ground_height(model,side,foot.p,foot.q,foot.instep,read,stand,i==count and smooth(u))
                if not floor then return nil,'return swing has no terrain' end
                lift=math.max(lift,(floor-foot.p.y)/arc(u)+.01)
            end
            if lift>.18 then return nil,'return swing crosses a terrain step' end
            local duration=.20+math.min(.15,stride*.25)
            steps[#steps+1]={start=total,finish=total+duration,side=side,target=b,feet={L=feet.L,R=feet.R},lift=lift}
            total=total+duration
            feet[side]=b
        end
    end
    local function relative(hip,a,b)return Q.sub(hip,mix(a.p,b.p,.5))end
    local plan={model=model,first=first,last=last,duration=total,steps=steps,
        first_relative=relative(first.Hip.p,start.L,start.R),last_relative=relative(last.Hip.p,finish.L,finish.R)}
    -- Reject an unreachable contact plan before extending ownership.
    for _,step in ipairs(steps) do
        for i=1,7 do
            local t=step.start+(step.finish-step.start)*i/8
            local pose,err=M.sample(plan,t)
            if not pose then return nil,err end
        end
    end
    return plan
end

return M
