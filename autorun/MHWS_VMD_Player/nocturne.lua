-- The moving light assemblies share mesh resources, but have independent
-- transforms and emissions. Keep every instance hidden until the set is ready.
local Q=require('MHWS_VMD_Player.body_foot_orientation')
local Steps=require('MHWS_VMD_Player.step_lights')
local M={}

function M.prepare(m,path,holder,members)
    local material=holder(m,'via.render.MeshMaterialResource',path..'electric.mdf2')
    m.effects={}
    local function add(kind,count,mdf)
        local mesh=holder(m,'via.render.MeshResource',path..kind..'.mesh')
        for i=1,count do
            m.effects[#m.effects+1]={name='MHWS VMD '..kind..' '..i,scene=m.scene,
                effect=kind,index=i,mesh=mesh,material=mdf or material}
        end
    end
    add('orbit',1)
    add('meter',8)
    add('sweep',8,holder(m,'via.render.MeshMaterialResource',path..'sweep.mdf2'))
    add('vault',1,holder(m,'via.render.MeshMaterialResource',path..'vault.mdf2'))
    add('stars',3)
    add('meteor',1)
    add('galaxy',2)
    add('wave',1)
    add('rose',1)
    add('pendant',2)
    add('halo',3)
    add('flow',2)
    local seats={}
    for i,member in ipairs(members) do
        for foot=1,Steps.count(member.dancer) do seats[#seats+1]={seat=i,foot=foot} end
    end
    local first=#m.effects
    add('ripple',#seats,holder(m,'via.render.MeshMaterialResource',path..'ripple.mdf2'))
    for i,v in ipairs(seats) do
        local part=m.effects[first+i]
        part.seat,part.foot=v.seat,v.foot
    end
end

local function yaw(turn)
    return {x=0,y=math.sin(turn/2),z=0,w=math.cos(turn/2)}
end

local tracks={5.7,10.4,14.72}
local speeds={.57,-.38,.26}
local drift={.021,-.034,.047}
local function motion(kind,i,t,bands,bass,sky,rise)
    -- Turn, horizontal and vertical scale, emission, optional lift or tilt.
    if kind=='orbit' then
        return -t*.61,.81+.224*bass,1,.42+2.5*bass*bass
    elseif kind=='meter' then
        local level=bands[i]
        return (i-1)*math.pi/48+.16*t,1,.05+level^1.45,.16+1.85*level*level
    elseif kind=='sweep' then
        -- Pairs share a cue. The feet stay fixed while the heads lean
        -- in opposite directions and bass opens the two outer shafts.
        local sign=i%2==1 and 1 or -1
        local phase=math.floor(i/2)*math.pi/2
        local sway=.065+.235*math.sin(1.06*t+.38*math.sin(.53*t)+phase)
        local spread=.88+.22*math.sin(.82*t+phase)+.24*bass
        return (2*i-1)*math.pi/8,spread,1+.061*math.cos(1.17*t+phase),
            .34+.85*bands[7+i%2]+.23*math.sin(.82*t+phase),sign*sway
    elseif kind=='halo' then
        local turn=speeds[i]*t+.08*math.sin(t*1.6+i)
        return turn,tracks[i]/5.7,1,1.4+2.2*bands[i+2]
    elseif kind=='flow' then
        -- Alternate the 24 deck seams. Fade at both ends of each outward pass.
        local u=(.41*t+(i-1)*.5)%1
        return (i-1)*math.pi/12,.34+1.08*u,1,math.sin(math.pi*u)^2*(1.7+3*bass)
    elseif kind=='vault' then
        return sky,1,rise,1.36+.12*math.sin(t*.91)
    elseif kind=='galaxy' then
        return sky+6.8/21+(i-1)*math.pi,1,1,.58+.54*bands[6]+.16*math.sin(2*t)
    elseif kind=='stars' then
        local pulse=(.5+.5*math.cos((1.4+.56*i)*t+i*2.1))^3
        local lift=.32*math.sin(t*.45+i*2.7)
        return i*2.1+drift[i]*t,1-.026*(i-1),1,.17+pulse*(2.2+bands[5+i]*2.4),lift
    elseif kind=='meteor' then
        local u=(t+1)%5.8/1.55
        if u>=1 then return 0,1,1,0,0 end
        return -.65+1.36*u,1,1,4*math.sin(u*math.pi)^2,7.9-5.2*u
    elseif kind=='pendant' then
        local phase=t*1.13+(i-1)*math.pi
        return (i-1)*math.pi/24+.022*math.sin(phase),1,1,
            .88+.55*math.sin(phase*2.3)+bands[7],.34*math.cos(phase)
    else
        local sign=kind=='wave' and 1 or -1
        local level=bands[sign==1 and 3 or 5]
        return sign*(.16*t+.056*math.sin(1.5*t)),1,.81+.15*math.sin(sign*t*2)+.17*level,
            .74+1.6*level,1.84+.2*math.sin(t+sign)
    end
end

-- Power follows the music in stops. Scale the material's linear intensity
-- separately so the fan's transparent shader keeps its calibrated gain.
function M.bind_light(mesh,part)
    local slot=part.slot or 0
    for j=0,mesh:call('getMaterialVariableNum',slot)-1 do
        local name=mesh:call('getMaterialVariableName',slot,j)
        if name=='Emissive_Power' then part.power=j end
        if name=='Emissive_Intensity' then part.intensity=j end
        if part.power and part.intensity then break end
    end
    assert(part.power and part.intensity,'Studio unavailable')
    part.base=mesh:call('getMaterialFloat',slot,part.intensity)
    part.brightness=100
end

function M.brightness(mesh,part,value)
    if part.brightness==value then return end
    mesh:call('setMaterialFloat',part.slot or 0,part.intensity,part.base*(value/100))
    part.brightness=value
end

function M.bind(mesh)
    local banks={}
    for i=0,mesh:call('get_MaterialNum')-1 do
        local phase=tonumber(mesh:call('getMaterialName',i):match('^Pulse(%d+)$'))
        if phase then
            local bank={slot=i,band=phase+1,phase=phase*math.pi/4}
            M.bind_light(mesh,bank)
            banks[#banks+1]=bank
        end
    end
    assert(#banks==8,'Studio unavailable')
    return banks
end

local function timed_levels(time)
    local bands={}
    for i=1,8 do
        bands[i]=.15+.7*(.5+.5*math.cos(time*5.4-i*1.35))^2
    end
    return bands
end

-- Measure from the source clock, not a running phase. A backward seek
-- reproduces the same light pose and a paused pose never keeps spinning.
local scenery={vault=true,stars=true,galaxy=true,meteor=true}
function M.draw(row,go,group,time,levels,resolve,prefs)
    local scene,effects=prefs.stage_brightness,prefs.effect_brightness
    if row.light_time==time and row.light_size==row.size and
        row.model.brightness==scene and row.effects_level==effects then return end
    local mesh=go:call('getComponent(System.Type)',sdk.typeof('via.render.Mesh'))
    assert(mesh and mesh:get_address()==row.model.renderer,'Studio unavailable')
    M.brightness(mesh,row.model,scene)
    local phase=time*math.pi*.72+.4*math.sin(time*1.2)
    local bands=levels or timed_levels(time)
    local bass=math.max(bands[1],bands[2]*.74)
    for _,bank in ipairs(row.banks) do
        local wave=(1+math.cos(phase-bank.phase))*.5
        local pulse=.12+(.5+bands[bank.band]*5)*wave^3
        if (bank.brightness==0)~=(effects==0) then
            mesh:call('setMaterialsEnable',bank.slot,effects>0)
        end
        M.brightness(mesh,bank,effects)
        mesh:call('setMaterialFloat',bank.slot,bank.power,pulse)
    end

    local size=row.size
    local sky=.086*math.sin(time*.38)+.023*math.sin(time*.84)
    local rise=1+.041*math.sin(time*.68)
    local p=group.origin
    for _,part in ipairs(row.model.effects) do
        local ripple,fade
        if part.seat then
            ripple,fade=Steps.sample(part,group.points[part.seat],time)
            if not ripple then
                if part.visible then
                    local xf=assert(resolve(part),'Studio unavailable')
                    xf:call('get_GameObject'):call('set_DrawSelf',false)
                    part.visible=false
                end
                goto continue
            end
        end
        local xf=assert(resolve(part),'Studio unavailable')
        local obj=xf:call('get_GameObject')
        local led=obj:call('getComponent(System.Type)',sdk.typeof('via.render.Mesh'))
        assert(led and led:get_address()==part.renderer,'Studio unavailable')
        local turn,radius,height,power,lift
        if part.seat then
            turn,radius,height,power=0,ripple/size,1,2.2
        else
            turn,radius,height,power,lift=motion(part.effect,part.index,time,bands,bass,sky,rise)
        end
        local q=Q.mul(group.yaw,yaw(turn))
        if part.seat then
            xf:call('set_Position',Vector3f.new(part.at.x,p.y+.009*size,part.at.z))
        elseif part.effect=='sweep' then
            if not part.visible or row.light_size~=size then
                local base=Q.rotate(q,{x=0,y=.16*size,z=-17.3*size})
                xf:call('set_Position',Vector3f.new(p.x+base.x,p.y+base.y,p.z+base.z))
            end
            q=Q.mul(q,{x=0,y=0,z=math.sin(lift/2),w=math.cos(lift/2)})
        elseif part.effect=='galaxy' then
            -- The stars spin within an inclined disk, with the axis fixed
            -- relative to the aurora. Its far edge stays inside the sky.
            local center=Q.rotate(q,{x=0,y=4.34*rise*size,z=-18.1*size})
            xf:call('set_Position',Vector3f.new(p.x+center.x,p.y+center.y,p.z+center.z))
            local half=.14*time
            q=Q.mul(q,{x=0,y=0,z=math.sin(.175),w=math.cos(.175)})
            q=Q.mul(q,{x=math.sin(.51),y=0,z=0,w=math.cos(.51)})
            q=Q.mul(q,{x=0,y=0,z=math.sin(half),w=math.cos(half)})
        elseif lift or not part.visible then
            xf:call('set_Position',Vector3f.new(p.x,p.y+(lift or 0)*size,p.z))
        end
        xf:call('set_Rotation',Quaternion.new(q.w,q.x,q.y,q.z))
        xf:call('set_LocalScale',Vector3f.new(size*radius,size*height,size*radius))
        local level=scenery[part.effect] and scene or effects
        if part.seat then level=effects*fade end
        M.brightness(led,part,level)
        led:call('setMaterialFloat',0,part.power,power)
        local show=power>.005 and (level>0 or part.effect=='vault')
        if show and not part.visible then
            local camera=sdk.get_primary_camera():call('get_GameObject')
            local output=camera:call('getComponent(System.Type)',sdk.typeof('via.render.RenderOutput'))
            if output then led:call('set_RenderOutputID',output:call('get_RenderOutputID')) end
        end
        if show~=part.visible then
            obj:call('set_DrawSelf',show)
            part.visible=show
        end
        ::continue::
    end
    row.light_time,row.light_size,row.effects_level=time,size,effects
end

return M
