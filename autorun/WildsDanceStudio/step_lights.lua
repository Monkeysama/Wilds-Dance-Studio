-- Each sole has one reusable light. Positions are captured on touchdown,
-- so the expanding wave stays behind when the next step starts.
local Q=require('WildsDanceStudio.body_foot_orientation')
local M={}

function M.count(dancer)
    if not dancer or not dancer.monster then return 2 end
    if dancer.family=='Multi-legged' then return 8 end
    local motion=dancer.asset and dancer.asset.motion
    if dancer.family=='Quadruped' or motion=='Stride' or motion=='Crawler' then return 4 end
    return 2
end

function M.sample(light,slot,time)
    local plan=slot and slot.plant
    -- A vacated slot or a different dancer must not inherit a landing.
    if light.owner~=plan then light.owner,light.last,light.born=plan,nil,nil end
    -- A remote seat can exist before its first pose arrives, or after it leaves.
    local leg=plan and plan.contacts and plan.contacts[light.foot]
    if not leg or not leg.contact then return end
    local p=leg.contact
    local unit=plan.ratio or 1
    local pad=plan.pad or (plan.multi and .035*plan.height) or 0
    local height=(leg.lift or p.y-pad)/unit
    local dt=light.last and time-light.last
    if not dt or dt<0 or dt>.2 then
        light.born,light.peak,light.travel=nil,0,0
    elseif dt>0 then
        local dx,dz=p.x-light.x,p.z-light.z
        local distance=math.sqrt(dx*dx+dz*dz)/unit
        if height>.02 then
            light.travel=0
        elseif distance/dt>.42 then
            light.travel=light.travel+distance
        end
        -- A sliding step can stop without raising the toe. Do not turn
        -- heel rocking or micromovements of the standing pose into beats.
        local stopped=light.travel>.12 and distance/dt<.24
        if height<.012 and (light.peak>.033 or stopped) then
            if not light.born or time-light.born>.18 then
                local scale=plan.ground.scale or 1
                local delta=Q.rotate(slot.yaw,{x=p.x*scale,y=0,z=p.z*scale})
                light.at=Q.add(slot.origin,delta)
                light.born=time
                light.strength=math.min(1,.58+light.peak*2.8)
                light.size=math.max(.52,math.min(1.6,math.sqrt(scale*unit)))
            end
            light.peak,light.travel=0,0
        end
    end
    light.x,light.z,light.last=p.x,p.z,time
    light.peak=math.max(light.peak,height)
    if not light.born then return end
    local age=(time-light.born)/.64
    if age>=1 then light.born=nil;return end
    local radius=.5*light.size*(.115+(.36+.145*light.strength)*age*(2-age))
    return radius,light.strength*(1-age*age)^2
end

return M
