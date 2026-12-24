-- Edits live on the bound camera. A song change drops the pinned shot and
-- comparison state, while the model's saved corrections remain available.
local Q=require('WildsDanceStudio.body_foot_orientation')
local M={}
M.fields={
    {'x','Right (cm)',-60,60,0},{'y','Up (cm)',-60,60,0},{'z','Forward (cm)',-100,100,0},
    {'orbit','Orbit (deg)',-180,180,0},
    {'yaw','Yaw (deg)',-35,35,0},{'pitch','Pitch (deg)',-35,35,0},{'roll','Roll (deg)',-45,45,0},
    {'fov','FOV scale',.4,2,1},
}
local path='WildsDanceStudio/camera_adjust.json'
local saved,deadline
local function row(values)
    local out={}
    for _,f in ipairs(M.fields) do
        local v=values and tonumber(values[f[1]]) or f[5]
        out[f[1]]=math.max(f[3],math.min(f[4],v))
    end
    return out
end

local function load()
    saved={}
    local raw=fs and fs.read and fs.read(path)
    if not raw or raw=='' then return end
    local ok,data=pcall(json.load_string,raw)
    if ok and type(data)=='table' and data.version==1 and type(data.values)=='table' then
        for id,values in pairs(data.values) do
            if type(values)=='table' then saved[id]=row(values) end
        end
    end
end

function M.flush(force)
    if not deadline or not force and os.clock()<deadline then return end
    deadline=nil
    local ok,result=pcall(json.dump_file,path,{version=1,values=saved})
    return ok and result~=false
end

function M.bind(plan,model,song)
    if not plan.tail or not song then return end
    if not saved then load() end
    plan.adjust={id=model..' / '..song,model=model,enabled=true}
end

local function layer(a,at)
    return at and a.id..string.format(' @ %.3f',at) or a.id
end

function M.active(s)
    local plan=s and s.camera
    if plan and not (s.free_view or s.link_room or s.follow or s.end_rendered or s.recovery or plan.fixed or plan.followers)
        and plan.adjust and plan.adjust.at then return plan.adjust end
end

function M.view(a)
    local id=layer(a,a.pin)
    return {id=id,model=a.model,at=a.at,shot=a.shot,pin=a.pin,enabled=a.enabled,values=saved[id] or row(),
        fov=a.raw,terrain=a.terrain}
end

function M.edit(a,key,value)
    if key=='whole' then a.pin=nil;return end
    if key=='pin' then a.pin=value or a.at;return end
    if key=='enabled' then a.enabled=not not value;return end
    local id=layer(a,a.pin)
    if key=='reset' then saved[id]=nil
    else
        local field
        for _,f in ipairs(M.fields) do if f[1]==key then field=f;break end end
        if not field or type(value)~='number' or value~=value then return end
        saved[id]=saved[id] or row()
        saved[id][key]=math.max(field[3],math.min(field[4],value))
    end
    deadline=os.clock()+.3
end

-- Only compensate for the motion introduced by the ground, never a jump or squat.
function M.slope(plan,t,shot,h,gain,damping)
    if not h or math.abs(h)>2 or h~=h then plan.liftClock=nil;return 0 end
    local dt=t-(plan.liftClock or t)
    local reset=not plan.liftClock or plan.liftShot~=shot or dt<=0 or dt>.25 or damping<=0
    plan.liftValue=reset and h or plan.liftValue+(h-plan.liftValue)*(1-math.exp(-dt/damping))
    plan.liftClock,plan.liftShot=t,shot
    return plan.liftValue*gain
end

local function axis(x,y,z,degrees)
    local half=math.rad(degrees)*.5
    local s=math.sin(half)
    return {x=x*s,y=y*s,z=z*s,w=math.cos(half)}
end

function M.correct(plan,shot,p,q,fov,anchor,offset,group)
    local a=plan.adjust
    local frame=plan.frames[shot or 1]
    a.at,a.raw,a.shot=frame and frame.time or 0,fov,shot or 1
    if a.last_at~=a.at then
        a.last_at,a.cut=a.at,layer(a,a.at)
    end
    local base,cut=saved[a.id],saved[a.cut]
    if not a.enabled or not (base or cut) then return p,q,fov end
    local function sum(k) return (base and base[k] or 0)+(cut and cut[k] or 0) end
    local angle=sum('orbit')
    if angle~=0 then
        local pivot=group and group.focus or Q.add(anchor,Q.rotate(plan.yaw,offset or {x=0,y=0,z=0}))
        local turn=axis(0,1,0,angle)
        p=Q.add(pivot,Q.rotate(turn,Q.sub(p,pivot)))
        q=Q.mul(turn,q)
        if group and group.backdrop then group.backdrop=Q.add(pivot,Q.rotate(turn,Q.sub(group.backdrop,pivot))) end
    end
    p=Q.add(p,Q.rotate(q,{x=sum('x')*.01,y=sum('y')*.01,z=-sum('z')*.01}))
    local rot=Q.mul(axis(0,1,0,-sum('yaw')),Q.mul(axis(1,0,0,sum('pitch')),axis(0,0,1,sum('roll'))))
    q=Q.quat(Q.mul(q,rot))
    local mult=(base and base.fov or 1)*(cut and cut.fov or 1)
    if mult~=1 then fov=math.min(155,math.max(1,fov*mult)) end
    return p,q,fov
end
return M
