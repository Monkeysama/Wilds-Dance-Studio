-- Stage-local coordinates in metres. Keep the geometry, bounds and choreography together.
local Q=require('MHWS_VMD_Player.body_foot_orientation')
local Steps=require('MHWS_VMD_Player.step_lights')
local Light=require('MHWS_VMD_Player.nocturne')
local sin,cos=math.sin,math.cos
local M={}
local floats={toroa=1,torob=2,toroc=3}
-- Lake-facing lights from build_stages.FLOATS, with their wave group.
local wakes={{-3.65,-6.4,1},{-3.05,-6.93,2},{-1.73,-9.43,3},
    {2.28,-7.13,3},{3.1,-7.66,1},{4.02,-5.87,2}}
local splashes={{-1.86,-7.45},{2.94,-10.12},{-.77,-6.34},{4.81,-8.6},
    {-3.82,-9.63},{1.44,-8.55},{-2.57,-11.35},{.82,-6.15}}
local pumpkins={{-3.18,1.38,-5.64,1},{-1.81,2.41,-6.35,.77},{1.67,2.28,-6.18,.78},
    {3.04,1.72,-5.51,.93},{-3.55,2.11,4.61,1},{2.65,1.85,5.23,.91}}
local sets={
    Sundown={radius=4.78,step='gold',parts={
        {'panes'},{'strips'},{'dust',5,true},{'aura',5,true}}},
    Moonlit={radius=5.21,step='frost',parts={
        {'walk'},{'hedge',4},{'roses',4},{'field',4},{'arbor',2},{'wreath',2},
        {'dust',5,true},{'aura',5,true},{'flurry',3,true}}},
    Dollhouse={radius=5.42,step='confetti',parts={
        {'wall'},{'house'},{'curtains'},{'toys'},{'bulbs'},{'aura',1,true},{'ribbon',2},{'glitter',4,true}}},
    Castle={radius=4.18,step='cinders',parts={
        {'wall'},{'hall'},{'gallery'},{'railing'},{'gate'},{'webs'},{'chandelier'},{'flames'},
        {'gourds'},{'lanterns'},{'pumpkin',#pumpkins},{'halo',1,true},{'embers',4,true}}},
    Rooftop={radius=5.1,step='spark',parts={
        {'terrace'},{'hedges'},{'skyline'},{'offices'},{'windows'},{'festoon'},{'halo',1,true},{'flight',2,true},
        {'glimmers',3,true},{'aura',1,true}}},
    Garden={radius=5,step='leaf',parts={
        {'arcade'},{'trees'},{'meadow'},{'canopy0'},{'canopy1'},{'canopy2'},{'canopy3'},{'canopy4'},{'canopy5'},
        {'vines'},{'dew'},{'halo',1,true},{'motes',4,true},{'drift',5,true}}},
    Veranda={radius=3.72,step='petal',parts={
        {'lake'},{'shore'},{'joinery'},{'screens'},{'village'},{'trunk'},{'sprays'},{'bloom'},{'blossoms'},{'crown'},{'boughs'},
        {'wave',3},{'glint',3,true},{'splash',1,true},{'ring',1,true},
        {'toroa'},{'torob'},{'toroc'},{'wake',#wakes,true},
        {'fallen'},{'halo',1,true},{'lamp',6},{'gust',6,true}}},
    Festival={radius=5.55,step='peony',parts={
        {'pagoda'},{'towers'},{'roofs'},{'city'},{'terrace'},{'wires'},{'silk'},
        {'halo',1,true},{'pendant',3},{'carp'},{'fins'},{'wish',4},{'ember',2,true}}},
    Dock={radius=4.5,step='shard',parts={
        {'gantry'},{'ribs'},{'bulkhead'},{'frame'},{'service'},{'rotor',10},{'halo',1,true},
        {'debris',2},{'packet',12,true}}}
}

function M.prepare(row,path,holder,members)
    local m=row.model
    local spec=sets[row.theme]
    row.clearance=spec.radius
    m.effects={}
    local art=holder(m,'via.render.MeshMaterialResource',path..'art.mdf2')
    local lake=row.theme=='Veranda' and holder(m,'via.render.MeshMaterialResource',path..'lake.mdf2')
    local hull=row.theme=='Dock' and holder(m,'via.render.MeshMaterialResource',path..'hull.mdf2')
    local trace=holder(m,'via.render.MeshMaterialResource','Art/MHWS_VMD_Player/Scenes/Shared/trace.mdf2')
    local function add(kind,n,fx)
        local model=holder(m,'via.render.MeshResource',path..kind..'.mesh')
        local mat,slot=fx and trace or art,'Pigment'
        if kind=='frame' or kind=='bulkhead' then
            mat,slot=hull,'Hull'
        elseif kind=='lake' or kind=='wave' then
            mat=lake
        elseif kind=='screens' or kind=='trunk' or kind=='wall' or kind=='offices' then
            mat=holder(m,'via.render.MeshMaterialResource',path..kind..'.mdf2')
        elseif kind=='sky' or kind=='halo' or kind=='aura' then
            mat=holder(m,'via.render.MeshMaterialResource',path..kind..'.mdf2')
            slot=kind=='sky' and 'Vista' or 'Warmth'
        end
        for i=1,n or 1 do
            m.effects[#m.effects+1]={name='MHWS VMD '..kind..' '..i,scene=m.scene,
                effect=kind,index=i,mesh=model,material=mat,slot_name=slot,fx=fx}
        end
    end
    add('sky')
    for _,part in ipairs(spec.parts) do add(table.unpack(part)) end
    local feet={}
    for i,member in ipairs(members) do
        for foot=1,Steps.count(member.dancer) do feet[#feet+1]={i,foot} end
    end
    local first=#m.effects
    add(spec.step,#feet,true)
    for i,pair in ipairs(feet) do
        local part=m.effects[first+i]
        part.seat,part.foot=pair[1],pair[2]
    end
    -- Draw after the feet so fireflies can use this frame's landing strength.
    if row.theme=='Veranda' then add('firefly',4,true) end
end

local function yaw(t)
    return {w=cos(t*.5),x=0,y=sin(t*.5),z=0}
end

local function drift(t,g)
    local phase=t*(1.65+.11*g)+g*2.1
    return .039*sin(.96*t)+.055*sin(phase*.61),-.007+.016*sin(phase),
        .068*sin(t*.74)+.042*cos(phase*.82),phase
end

-- Each return is position, yaw, scale, light power and optional pendulum roll.
local function motion(kind,i,t,bands,fx,theme)
    local function level(n)
        return bands and bands[n] or .32+.22*cos(3.6*t+n*1.72)
    end
    if kind=='strips' then
        return 0,0,0,0,1,1,1,2.42
    elseif kind=='hedge' or kind=='roses' or kind=='field' then
        return 0,0,0,(i-1)*math.pi/2,1,1,1,1
    elseif kind=='arbor' or kind=='wreath' then
        return 0,0,0,(i-1)*math.pi,1,1,1,1
    elseif kind=='dust' or (kind=='aura' and (theme=='Sundown' or theme=='Moonlit')) then
        -- The soft glow follows the same path and fade as the bright core.
        local u=(t/(4.1+.22*i)+i/5)%1
        local phase=.83*t+2.4*i
        return .27*sin(phase),.46+1.34*u,.21*cos(phase*.84),i*1.26+.064*sin(phase*.41),
            1,1,1,sin(math.pi*u)^2*(.77+.1*level(i))
    elseif kind=='flurry' then
        local u=(t/(7+.32*i)+i/3)%1
        return 1.46*u-.78+.26*sin(t+i),4.78-6.15*u,.34*cos(t*.7+i),
            .16*sin(.44*t+i)+i*2.09,1,1,1,math.min(1,6*u,6*(1-u))*.58,.133*sin(t+i)
    elseif kind=='pumpkin' then
        local p=pumpkins[i]
        local u=t*1.47+i*2.24
        local angle=(p[3]>0 and math.pi or 0)+p[1]*.14+.18*sin(u*.7)
        return p[1]+.093*sin(u*.65),p[2]+.15*sin(u),p[3]+.073*cos(u),angle,
            p[4],p[4],p[4],.86+.23*fx*level(i),.115*cos(u)
    elseif kind=='chandelier' then
        return 0,5.85,-5.06,.061*sin(t*.63),1,1,1,.94+.12*fx*level(1),.032*sin(t*1.41)
    elseif kind=='flames' or kind=='gourds' or kind=='lanterns' then
        local phase=kind=='flames' and 0 or kind=='gourds' and 2 or 4
        local flicker=.093*sin(t*13.7+phase)+.061*sin(t*21.3+phase)
        return 0,0,0,0,1,1,1,(kind=='flames' and 1.53 or .96)+flicker+.21*fx*level(phase+1)
    elseif kind=='bulbs' then
        return 0,0,0,0,1,1,1,1.5
    elseif kind=='ribbon' then
        local side=i==1 and -1 or 1
        return 4.58*side,2.28,-6.118,0,1,1,1,1,.096*sin(1.64*t+side)
    elseif kind=='glitter' or kind=='embers' then
        local u=(t/(2.36+.13*i)+i*.25)%1
        local y=kind=='glitter' and 1.85-1.14*u or .41+1.33*u
        return .26*sin(t*.78+i),y,.16*cos(t*.73+i),i*1.61+.06*sin(t+i),
            1,1,1,sin(math.pi*u)^2*(.49+.19*level(i))
    elseif kind=='flight' then
        local u=(t/52+.5*i+.38)%1
        local a=(u-.5)*2.14+(i-1)*math.pi
        return 21*sin(a),4.28+i+.73*sin(a),-21*cos(a),-a,1,1,1,
            math.min(1,u*12,(1-u)*12)*(.15+.59*math.max(0,cos(t*5+i))^8)
    elseif kind=='windows' or kind=='festoon' or kind=='dew' then
        local band=kind=='dew' and 6 or kind=='windows' and 3 or 1
        return 0,0,0,0,1,1,1,1.23+.16*sin(t*1.5+band)+fx*.53*level(band)
    elseif kind=='vines' or kind:sub(1,6)=='canopy' then
        local wind=sin(.91*t+(tonumber(kind:sub(7)) or 0))
        return .043*wind,.014*cos(t),0,.006*wind,1,1,1,1
    elseif kind=='glimmers' then
        local u=(t/(2.5+.13*i)+i/3)%1
        return .07*sin(t+i),.39*u,.08*cos(t+i),i*2.1+.024*u,
            1,1,1,sin(math.pi*u)^2*(.36+.23*level(i))
    elseif kind=='drift' then
        local u=(t/(6+.14*i)+i/5)%1
        return .38*sin(2*t+i)+u-.5,5.47-7.1*u,.22*cos(1.7*t+i),i*1.31+.14*sin(t+i),
            1,1,1,math.min(1,6*u,6*(1-u))*.48,.065*cos(2*t+i)
    elseif kind=='motes' then
        local u=(t/(2.36+.14*i)+i/4)%1
        return .19*sin(t*.74+i),1.12+.67*u,.13*cos(t*.83+i),i*1.57+.09*sin(i+t*.45),
            1,1,1,sin(math.pi*u)^2*(.48+.19*level(i))
    elseif kind=='lamp' then
        local a,b=-5.1+(i-1)*2.04,1.49
        local x=-1.8-a*cos(.22)-b*sin(.22)
        local z=10.74+a*sin(.22)-b*cos(.22)
        local wind=.09*sin(1.84*t+.33*i)+.065*sin(2.62*t+i)
        return x,3.53,z,0,1,1,1,.68+fx*(.36+.35*level(i)),wind
    elseif kind=='aura' then
        return 0,0,0,0,1,1,1,theme=='Dollhouse' and .72 or .66+.14*sin(t)+.24*level(3)
    elseif kind=='halo' then
        return 0,0,0,0,1,1,1,.72+.16*sin(2*t)+.48*level(2)
    elseif kind=='lake' or kind=='wave' or kind=='glint' then
        local x,z=.039*sin(.96*t),.068*sin(t*.74)
        local gain=.95+.035*sin(1.13*t)
        if kind=='lake' then return x,0,z,0,1,1,1,gain end
        -- Travel shoreward, wrapping only when the whole crest is submerged.
        local u=(t/4.8+(i-1)/3)%1
        local rise=sin(math.pi*u)^2
        if kind=='glint' then gain=rise*(.53+.24*sin(t*3.1+i*4)) end
        return x+.17*sin(2.3*i)+.12*(u-.5),-.39-.073*(1-rise),z+1.98*(u-.5),0,1,1,1,gain
    elseif floats[kind] then
        local x,y,z,phase=drift(t,floats[kind])
        return x,y,z,0,1,1,1,1+.15*sin(phase*1.7)+.09*fx*level(floats[kind])
    elseif kind=='splash' or kind=='ring' then
        -- One impact and its widening ring share the same playback clock.
        local n=math.floor((t+.7)/2.85)
        local age=t+.7-2.85*n-.46*(1+sin(7.3*n))
        local p=splashes[n%#splashes+1]
        local height=.19+.095*sin(4.1*n)
        if kind=='splash' then
            local u=age/math.sqrt(8*height/9.81)
            if u<=0 or u>=1 then return end
            local spread=.17+1.09*u
            return p[1],-.383,p[2],n,spread,4*height*u*(1-u),spread,.88*sin(math.pi*u)^.5
        end
        if age<=0 or age>=1.88 then return end
        local radius=.09+age*(.86-.13*age)
        return p[1],-.375,p[2],n,radius,1,radius,1.42*math.min(1,age*7)*(1-age/1.88)^1.4
    elseif kind=='wake' then
        local p=wakes[i]
        local x,_,z,phase=drift(t,p[3])
        local u=((phase-math.pi)/(2*math.pi))%1
        local radius=.18+.66*u
        return p[1]+x,-.381,z+p[2],i*1.7+.18*u,radius,1,radius,.72*sin(math.pi*u)^2
    elseif kind=='firefly' then
        local side=i%2==0 and 1 or -1
        local phase=.83*t+2.4*i
        local glow=.11+.56*(.5+.5*sin(2.16*phase))^3
        return side*(3.1+.72*sin(phase*.66)),1.02+.41*sin(phase),-4.8+.79*cos(phase),
            phase*.32,1,1,1,glow,.17*sin(phase*1.24)
    elseif kind=='bloom' or kind=='blossoms' or kind=='crown' or kind=='boughs' or kind=='sprays' then
        local wind=.012*sin(t*1.21)+.023*math.max(0,sin(.72*t))^5
        return wind,.009*cos(1.48*t),0,0,1,1,1,.86
    elseif kind=='gust' then
        local u=(t/(8.4+.53*i)+(i-1)/6)%1
        local gust=math.max(0,sin(t*.78-.4))^3
        local fade=math.min(1,8*u,8*(1-u))
        local sway=sin(t*1.48+i*2.3)
        return -2.1+u*4.6+gust*.52+.29*sway,4.43-u*8.15+.12*sin(t*2.37+i),-.32*i+.25*sway,
            .14*sin(t*.8+i)+.035*(i-3),1,1,1,fade*(.48+.51*gust+.22*level(6)),.039*sway
    elseif kind=='carp' or kind=='fins' then
        -- The tail and silk body share a hinge at the end of the spine.
        local turn=.34+.26*sin(.74*t)
        if kind=='fins' then turn=turn+.51*sin(2.16*t-.4) end
        return 5.81+1.13*cos(.27*t),1.97+.26*sin(t*.92),-10.45+1.01*sin(.27*t),
            turn,.68,.68,.68,.59+.14*fx*level(3),.14*sin(.92*t+.91)
    elseif kind=='pendant' then
        local swing=.12*sin(1.75*t+i)+.028*cos(3.1*t+i)
        local x=i==1 and -6.32 or i==2 and 6.42 or 6.34
        local z=i==1 and -6.21 or i==2 and -6.18 or 5.21
        return x*.85,4.67,z,0,1.22,1.22,1.22,.82+fx*.29*level(i),swing
    elseif kind=='silk' then
        return .021*sin(1.3*t),.015*cos(t*1.31),0,0,1,1,1,.81+fx*.21*level(3)
    elseif kind=='bulkhead' or kind=='frame' then
        return 0,0,0,0,1,1,1,.34
    elseif kind=='wish' then
        local u=(t/31+i*.25)%1
        local gain=math.min(1,14*u,14*(1-u))
        return .78*sin(.42*t+i),u*18-9,.23*cos(t*.55+i),1.56*i+.077*sin(.31*t+i),
            1,1,1,gain*(1+.28*fx*level(i+2)),.013*sin(t*.42+i)
    elseif kind=='ember' then
        local u=(t*.16+i*.5)%1
        return .61*sin(t*.82+i),u*6-3,0,t*.096+i*2.1,1,1,1,sin(math.pi*u)*(.46+.6*level(i+5))
    elseif kind=='rotor' then
        local n=(i-1)%5
        local side=i>5 and 1 or -1
        local x,z=6.52*side,5.31-(n+math.floor(n/2))*3.21
        return x*cos(.363)-z*sin(.363),1.912,x*sin(.363)+z*cos(.363),
            -.363-side*math.pi/2,1,1,1,1,t*(.55+.052*n)*side+i
    elseif kind=='debris' then
        local u=.067*t+(i==1 and -.16 or 2.7)
        return 19*sin(u),3.39+1.67*sin(u+.3),-19*cos(u),-u+.26*sin(t*.54+i),1,1,1,.94,.32*t+i
    elseif kind=='packet' then
        local lane=(i-1)%4
        local u=(t*(.47+.075*lane)+math.floor((i-1)/4)/3)%1
        local x=lane==0 and -1.71 or lane==1 and 2.32 or lane==2 and -4.39 or 4.39
        local z=(lane%2==1 and 1-u or u)*18-11
        local a=.363
        local side=lane<2 and 1.13 or 1.61
        return x*cos(a)-z*sin(a),lane<2 and .026 or .086,x*sin(a)+z*cos(a),
            -a+(lane%2==1 and 0 or math.pi),side,1,side,.76+1.32*level((i-1)%8+1)
    end
    return 0,0,0,0,1,1,1,1
end

local function place(part,xf,group,row,t,bands,fx)
    local size=row.size
    local pos,q,sx,sy,sz,power,fade
    if part.seat then
        local radius
        radius,fade=Steps.sample(part,group.points[part.seat],t)
        if not radius then return 0 end
        local age=math.min(1,(t-part.born)/.64)
        local flight=sin(age*math.pi)
        local flower=part.effect=='peony'
        local petals=part.effect=='petal'
        local low=part.effect=='spark' or part.effect=='cinders' or part.effect=='gold' or part.effect=='frost'
        local small=part.effect=='leaf' or part.effect=='confetti' or low
        sx=radius*(flower and .78 or petals and .65 or small and .81 or 1.3)
        sy=(low and .12 or flower and .32 or petals and .68 or .57)*flight
        sz=sx
        q=yaw(part.foot*1.7+((petals or small) and age*1.83 or .363))
        pos={x=part.at.x,y=group.origin.y+.012*size,z=part.at.z}
        power=flower and 1.69 or 1.32
    else
        local x,y,z,turn,rx,ry,rz,gain,roll=motion(part.effect,part.index,t,bands,fx,row.theme)
        if not x then return 0 end
        q=Q.mul(group.yaw,yaw(turn))
        if roll then q=Q.mul(q,{w=cos(roll*.5),x=0,y=0,z=sin(roll*.5)}) end
        pos=Q.add(group.origin,Q.rotate(group.yaw,{x=x*size,y=y*size,z=z*size}))
        if part.effect=='strips' then pos.y=pos.y+row.ceiling_lift end
        sx,sy,sz,power=rx*size,ry*size,rz*size,gain
    end
    xf:call('set_Position',Vector3f.new(pos.x,pos.y,pos.z))
    xf:call('set_Rotation',Quaternion.new(q.w,q.x,q.y,q.z))
    xf:call('set_LocalScale',Vector3f.new(sx,math.max(.001,sy),sz))
    -- Trace material is alpha-blended. Match opaque pigment luminance in exposure stops.
    if part.effect=='gust' or part.effect=='ember' or part.effect=='wake' or part.effect=='firefly'
        or part.effect=='glint' or part.effect=='splash' or part.effect=='ring'
        or part.effect=='flight' or part.effect=='motes' or part.effect=='drift' or part.effect=='glimmers'
        or part.effect=='glitter' or part.effect=='embers' or part.effect=='flurry' or part.effect=='dust'
        or (part.effect=='aura' and (row.theme=='Sundown' or row.theme=='Moonlit')) then
        fade=power;power=.85
    end
    if part.effect=='halo' or part.effect=='aura' then power=power+1.9
    elseif part.fx then power=power+4.58 end
    return power,fade
end

local fixed={sky=true,shore=true,joinery=true,screens=true,village=true,trunk=true,fallen=true,pagoda=true,towers=true,roofs=true,city=true,
    panes=true,strips=true,walk=true,hedge=true,roses=true,field=true,arbor=true,wreath=true,
    terrace=true,wires=true,gantry=true,ribs=true,bulkhead=true,frame=true,service=true,
    hedges=true,skyline=true,offices=true,arcade=true,trees=true,meadow=true,wall=true,house=true,curtains=true,toys=true,bulbs=true,
    hall=true,gallery=true,railing=true,gate=true,webs=true}
function M.draw(row,go,group,time,bands,resolve,prefs,eye)
    local scene,effects=prefs.stage_brightness,prefs.effect_brightness
    local resized=row.size~=row.light_size
    if row.theme=='Sundown' then
        -- The pendants start at 2.813 m. Raise the entire rig above the near
        -- plane on overhead shots without moving the walls or the camera.
        local lift=math.max(0,eye.y-group.origin.y+.18-2.813*row.size)
        resized=resized or lift~=row.ceiling_lift
        row.ceiling_lift=lift
    end
    local relit=row.model.brightness~=scene
    if not resized and not relit and row.effects_level==effects and row.light_time==time then return end
    if relit then
        local mesh=go:call('getComponent(System.Type)',sdk.typeof('via.render.Mesh'))
        assert(mesh and mesh:get_address()==row.model.renderer,'Studio unavailable')
        Light.brightness(mesh,row.model,scene)
    end
    local pulse=0
    for _,part in ipairs(row.model.effects) do
        local unused=part.seat and not group.points[part.seat] and not part.owner and not part.visible
        if not unused and (resized or relit or not fixed[part.effect]) then
            local xf=assert(resolve(part),'Studio unavailable')
            local power,fade=place(part,xf,group,row,time,bands,effects/100)
            if part.effect=='petal' and power>0 then
                pulse=math.max(pulse,fade*math.max(0,1-(time-part.born)/.32))
            elseif part.effect=='firefly' then
                fade=fade+.48*pulse
            end
            local level=part.fx and effects or scene
            local visible=power>.004 and (not part.fx or level>0)
            local obj=xf:call('get_GameObject')
            if visible then
                local mesh=obj:call('getComponent(System.Type)',sdk.typeof('via.render.Mesh'))
                assert(mesh and mesh:get_address()==part.renderer,'Studio unavailable')
                Light.brightness(mesh,part,level*(fade or 1))
                mesh:call('setMaterialFloat',0,part.power,power+0.0)
                if not part.visible then
                    local camera=sdk.get_primary_camera():call('get_GameObject')
                    local output=camera:call('getComponent(System.Type)',sdk.typeof('via.render.RenderOutput'))
                    if output then mesh:call('set_RenderOutputID',output:call('get_RenderOutputID')) end
                end
            end
            if part.visible~=visible then
                obj:call('set_DrawSelf',visible)
                part.visible=visible
            end
        end
    end
    row.light_size,row.light_time,row.effects_level=row.size,time,effects
end

return M
