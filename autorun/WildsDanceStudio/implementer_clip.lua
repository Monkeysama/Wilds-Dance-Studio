-- Baked world transforms. Source arrays are xyzw, REFramework uses wxyz.
local Q=require('WildsDanceStudio.body_foot_orientation')
local M={}

local function rotation(v)
    return assert(Q.quat({w=v[4],x=v[1],y=v[2],z=v[3]}),'Invalid animation rotation')
end

function M.rotation(clip,frame,key)
    if not frame.rotations then return rotation(frame.bones[key].wrot) end
    local x,y,z,w=string.unpack('dddd',frame.rotations,assert(clip.offsets[key]))
    return assert(Q.quat({w=w,x=x,y=y,z=z}),'Invalid animation rotation')
end

function M.world(clip,key,a,b,f)
    local q=M.rotation(clip,a,key)
    if f and f>0 then q=Q.slerp(q,M.rotation(clip,b,key),f) end
    local w=Q.mul(q,clip.inverse[key])
    -- Conjugation by the 180-degree X rotation in the exporter basis.
    w.y,w.z=-w.y,-w.z
    return w
end

function M.open(data)
    assert(data and data.bindMap and data.boneList and data.frames,'Expected motion.json with bindMap, boneList and frames')
    assert(#data.frames==data.frameCount and #data.frames>=2 and data.fps>0,'Invalid frame count or rate')
    local frames=data.frames
    local ending=frames[#frames].time
    local duration=data.scoreDuration or ending
    assert(frames[1].time==0 and ending>0 and duration>0 and duration<math.huge,'Invalid animation duration')
    if data.scoreDuration or data.motionLoop then
        assert(data.loopStart and type(data.motionLoop)=='number'
            and data.motionLoop>=0 and data.motionLoop<ending,'Invalid motion loop')
    end
    if data.loopStart~=nil then
        assert(type(data.loopStart)=='number' and data.loopStart>=0 and data.loopStart<duration,'Invalid loop start')
    end
    local inverse,offsets={},{}
    for i,key in ipairs(data.boneList) do
        inverse[key]=Q.inverse(rotation(data.bindMap[key]))
        offsets[key]=1+(i-1)*32
    end
    assert(inverse.Hip,'Missing Hip track')
    return {frames=frames,duration=duration,loop_start=data.loopStart,motion_loop=data.motionLoop,
        motion_end=ending,fps=data.fps,keys=data.boneList,source_data=data,
        inverse=inverse,offsets=offsets,origin=frames[1].bones.Hip.wpos,arm_geometry=data.armGeometry,
        hand_geometry=data.handGeometry,hand_contacts=data.handContacts,camera_rig=data.cameraRig}
end

-- A song can run for several dances, or wrap in the middle of one.
function M.cursor(clip,time)
    if clip.motion_loop and time>=clip.motion_end then
        return clip.motion_loop+(time-clip.motion_end)%(clip.motion_end-clip.motion_loop)
    end
    return time
end

-- Locate by time, even when a slow game frame spans several source samples.
function M.sample(clip,seconds,channels,shared)
    local frames=clip.frames
    local t=math.max(0,math.min(M.cursor(clip,seconds),clip.motion_end or clip.duration))
    local i=math.min(#frames,math.floor(t*clip.fps)+1)
    while i>1 and frames[i].time>t do i=i-1 end
    while i<#frames and frames[i+1].time<=t do i=i+1 end
    local a,b=frames[i],frames[math.min(i+1,#frames)]
    local f=a==b and 0 or (t-a.time)/(b.time-a.time)
    local world,pose={},{}
    for _,channel in ipairs(channels) do
        local key=channel.key
        if key then
            -- Calibration replaces entries in world. Only the unmodified
            -- source rotations are shared between actors on this sample.
            local w=shared and shared[key]
            if not w then
                w=M.world(clip,key,a,b,f)
                if shared then shared[key]=w end
            end
            world[key]=w
            local parent=channel.parent
            pose[channel.name]=parent and Q.mul(Q.inverse(world[parent]),w) or w
        else
            pose[channel.name]={w=1,x=0,y=0,z=0}
        end
    end
    local p0,p1=a.bones.Hip.wpos,b.bones.Hip.wpos
    local function delta(k)return p0[k]+f*(p1[k]-p0[k])-clip.origin[k] end
    local offset=assert(Q.vec({x=-delta(1),y=delta(2),z=delta(3)}),'Invalid Hip position')
    return pose,offset,i,world,f
end

return M
