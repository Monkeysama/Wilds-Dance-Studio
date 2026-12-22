-- The score is sampled independently of volume and the live spectrum.
local Virtual=require('WildsDanceStudio.virtual_dancer')
local Stage=require('WildsDanceStudio.stage_track')
local Q=require('WildsDanceStudio.body_foot_orientation')
local M={bind=Stage.bind}
local sin,cos,floor=math.sin,math.cos,math.floor
local tau=2*math.pi
local borders={{1,0,.86},{0,1,.077},{.04,.38,1},{1,.926,0}}
local shards={{.32,.52,1},{.02,.94,1},{1,.14,.75}}
local spots={{-.897,-.70},{0,-.955},{1.06,-.495}}
local blue,beam,pool,ray={.002,.355,.73},{.01,.77,1},{.01,.16,.32},{.15,1,.9}
local ground={w=math.sqrt(.5),x=math.sqrt(.5),y=0,z=0}
local aqua,lens_core,spill={.004,.916,1},{.004,.47,.86},{.002,.28,.43}
local intensity={[0]=.68,.53,.72,.39,.46,.115,.52,.45}

function M.prepare(row,score,path)
    if score and score.effect=='Stage' then return Stage.prepare(row,score,path) end
    assert(score and score.effect=='JadeTowel' and score.period>0 and #score.levels>0,'Invalid concert score')
    row.score=score
    local parts={{kind='ring'}}
    -- Older packs have no lens or upward shaft in Concert.mmtr.
    for i=1,1+27+12+13+6+(score.lowLamps and 8 or 0) do parts[#parts+1]={kind='panel'} end
    Virtual.prepare_effects(row,'Art/WildsDanceStudio/JadeTowel/',parts)
end

local function smooth(t)
    t=math.max(0,math.min(1,t))
    return t*t*(3-2*t)
end

local function random(i)
    return (sin(i*17.71+7.2)*3712.31)%1
end

local function energy(score,t)
    if t<score.start then return 0,0,0 end
    local levels=score.levels
    local frame=(t-score.start)%score.period*#levels/score.period
    local i=floor(frame)
    local a,b,f=levels[i%#levels+1],levels[(i+1)%#levels+1],frame-i
    return a[1]+(b[1]-a[1])*f,a[2]+(b[2]-a[2])*f,a[3]+(b[3]-a[3])*f
end

function M.draw(row,anchor,time,loops,options,eye,clip,actor)
    if row.data then return Stage.draw(row,anchor,time,loops,options,clip,actor) end
    local score,parts=row.score,row.model.effects
    local t=time+loops*score.period
    local music=t-options.music_delay
    local strength=options.effect_brightness/100
    -- The opaque centre of the haze would hide a dancer seen from behind.
    local front=not eye or Q.rotate(Q.inverse(anchor.yaw),Q.sub(eye,anchor.origin)).z>0
    if row.t==t and row.music==music and row.strength==strength and row.front==front
        and Q.distance(row.origin,anchor.origin)<.00001 and Q.angle(row.yaw,anchor.yaw)<.001 then return end
    row.t,row.music,row.strength,row.front=t,music,strength,front
    row.origin,row.yaw=anchor.origin,anchor.yaw
    local transforms=Virtual.effect_transforms(row,#parts)
    local meshType=sdk.typeof('via.render.Mesh')
    local kick=energy(score,music)
    local open=smooth(t/.68)
    local index=0
    -- Unity faces +Z. WDS reflects the horizontal coordinate of the stage.
    local function panel(x,y,z,roll,w,h,depth,shape,k,v,color,alpha,tilt)
        index=index+1
        local part=parts[index]
        local visible=alpha>0 and strength>0
        if not visible and part.visible==false then return end
        local xf=transforms[index]
        local go=xf:call('get_GameObject')
        if visible then
            local pos=Q.add(anchor.origin,Q.rotate(anchor.yaw,{x=-x,y=y,z=z}))
            local q=Q.mul(anchor.yaw,roll and {w=cos(roll/2),x=0,y=0,z=sin(roll/2)} or ground)
            if tilt then q=Q.mul(q,{w=cos(tilt/2),x=sin(tilt/2),y=0,z=0}) end
            xf:call('set_Position',Vector3f.new(pos.x,pos.y,pos.z))
            xf:call('set_Rotation',Quaternion.new(q.w,q.x,q.y,q.z))
            if part.w~=w or part.h~=h or part.depth~=depth then
                xf:call('set_LocalScale',Vector3f.new(w,h,depth))
                part.w,part.h,part.depth=w,h,depth
            end
            local mesh=go:call('getComponent(System.Type)',meshType)
            assert(mesh and mesh:get_address()==part.renderer,'Concert mesh changed')
            mesh:call('setMaterialFloat4',0,part.params,Vector4f.new(t,shape,k,v))
            if part.tint~=color or part.alpha~=alpha then
                mesh:call('setMaterialFloat4',0,part.color,Vector4f.new(color[1],color[2],color[3],alpha))
                part.tint,part.alpha=color,alpha
            end
            if part.strength~=strength then
                mesh:call('setMaterialFloat',0,part.gain,intensity[shape]*strength)
                part.strength=strength
            end
        end
        if visible~=part.visible then go:call('set_DrawSelf',visible);part.visible=visible end
    end

    local size=.635*(.67+.33*open)
    panel(0,.965,-.32,-t*tau/20,size,size,size*.76,0,kick,0,blue,open)
    panel(0,.965,-.52,0,2.35,2.12,1,5,0,0,blue,front and .95+.05*kick or 0)
    for i=0,26 do
        local phase=i*tau/27
        local a=phase+.016*tau*t-.28
        local low,mid,high=energy(score,music-.045*(1+sin(phase*3)))
        local mix=mid+(high-mid)*(.5+.5*cos(2*phase))
        local value=low+(mix-low)*(.5+.5*sin(5*phase))
        local rise=smooth((t-.16-.075*(1+sin(phase)))/.43)
        local radius=.57+.228*rise
        local y=.965+radius*cos(a)
        panel(radius*sin(a),y,-.32,a,.103,.103,1,1,2*i+value,y,borders[(i*3+floor(i/3))%4+1],
            rise*(.69+.28*sin(phase*4-t*3.34)))
    end
    local measure=(music-score.start)*8/score.period
    local burst=measure<0 and 1 or math.min(1,measure%1/.17)
    for i=0,11 do
        local a=i*tau/12+.36+floor(measure)
        local r=.54+burst*.52
        panel(r*sin(a),.965+r*cos(a),-.31,a,.009,.13,1,4,0,0,ray,(1-burst)*.63)
    end
    for i=0,12 do
        local cycle=t/2.6+i/13
        local f,seed=cycle%1,(i+13*floor(cycle))*9
        local x=(.3+.54*random(seed))*(i%2==0 and -1 or 1)+.085*sin(5*f+seed)
        local y=.965+1.08-1.54*f-.72*f*f
        local r=.021+.047*random(seed+2)
        panel(x,y,-.48+.48*random(seed+1),seed+4*f,r*math.abs(cos(seed*.4+5*f)),r,1,2,seed,y,
            shards[1+floor(random(seed+3)*3)],smooth(math.min(f,1-f)*3.2)*open)
    end
    for i=0,2 do
        local top=spots[i+1]
        local x=(i-1)*1.08+.62*sin(t*1.67+i*2.1)
        local z=-.62+.31*cos(t*1.67+i)
        local power=(i==1 and .42 or 1)*(1.25+.52*kick)
        local dx,dz=top[1]-x,top[2]-z
        local span=math.sqrt(2.488^2+dx^2)
        panel((top[1]+x)/2,1.256,(top[2]+z)/2,math.atan(dx,2.488),.57,
            math.sqrt(span^2+dz^2)/2,1,3,0,i*.33,beam,power,math.atan(dz,span))
        panel(x,.012,z,nil,.72,.58,1,4,0,0,pool,power)
    end
    if not score.lowLamps then return end
    for side=-1,1,2 do
        local x,z=side*.836,.47
        local dx=side*(.186+.101*sin(t*1.67+side*.32))
        local dz=-.055+.041*cos(t*1.67)
        local span=math.sqrt(1+dx*dx)
        local roll,pitch=math.atan(dx),math.atan(dz,span)
        local power=.86+.29*kick
        -- Both axes pivot at the lens. The beam's lower end stays on it.
        panel(x,.012,z,nil,.39,.31,1,4,0,0,spill,power)
        panel(x,.064,z,roll,.198,.198,1,6,0,0,aqua,power,pitch+math.pi/2)
        panel(x+1.36*dx,1.424,z+1.36*dz,roll,.54,1.36*math.sqrt(span*span+dz*dz),
            1,7,0,0,aqua,power,pitch)
        local shift=.068*sin(pitch)
        panel(x-shift*sin(roll),.064-shift*cos(roll),z+.068*cos(pitch),
            0,.106,.081,1,4,0,0,lens_core,power)
    end
end

return M
