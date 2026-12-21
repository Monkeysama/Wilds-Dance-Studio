-- Camera direction in the hunter's head frame. Shape keys remain under the
-- same SKS lease as the song's facial animation.
local Q=require('WildsDanceStudio.body_foot_orientation')
local cfg=require('WildsDanceStudio.playback_controls').global
local M={}
local function clamp(x,a,b)return math.min(b,math.max(a,x)) end
local function alpha(dt,t)return t<=0 and 1 or 1-math.exp(-math.max(dt,0)/t) end
local sides={'Left','Right'}
local names={'Happy','Serious','Angry','Sad','Relax','Worried','Smile','Surprise','Shy','Confident'}
local map={
 ['笑い']={'Smile',.96},['にこり']={'Happy',.95},['にっこり']={'Happy',1},
 ['ウィンク２']={'Smile',1,'Left'},['ウィンク2']={'Smile',1,'Left'},
 ['ｳｨﾝｸ２右']={'Smile',1,'Right'},['ウィンク２右']={'Smile',1,'Right'},['ウィンク2右']={'Smile',1,'Right'},
 ['じと目']={'Relax',1},['なごみ']={'Relax',.68},['びっくり']={'Surprise',.73},
 ['瞳小']={'Small',1},['瞳大']={'Large',1},['ｷﾘｯ']={'Serious',1},['キリッ']={'Serious',1},
 ['真面目']={'Serious',.8},['怒り']={'Angry',.85},['困る']={'Worried',.9},
 ['悲しい']={'Sad',.9},['しょんぼり']={'Sad',.85},['照れ']={'Shy',.85},['にやり']={'Confident',.65},
 ['にやり２']={'Confident',.85},['にやり2']={'Confident',.85}}
function M.bind(keys,src,old)
    local m=map[src]
    if not m then return old end
    local result,found={},false
    for _,side in ipairs(sides) do
        local k=keys['efeye'..m[1]:lower()..side:lower()]
        if k and (not m[3] or m[3]==side) then result[k]=m[2];found=true end
    end
    if not found then return old end
    for k,v in pairs(old or {}) do
        local n=k:lower():gsub('[%s_.-]','')
        if not n:find('eyeblink') and not n:find('eyesquint') and not n:find('cheeksquint')
            and not n:find('eyewide') then result[k]=v end
    end
    return result
end
-- Eye origin relative to Head (metres) and downward range. Part IDs only
-- calibrate the geometry; capabilities come from the currently worn keys.
local geometry={
    ch03_018_0012={y=.0393,z=.0632,down=1},
    ch03_022_0012={y=.0451,z=.0738,down=.71}
}
local defaultGeometry={y=.043,z=.069,down=1}
function M.calibration(parts)
    for _,part in ipairs(parts or {}) do
        local id=tostring(part):lower():match('ch%d%d_%d%d%d_%d%d%d%d')
        if geometry[id] then return geometry[id] end
    end
    return defaultGeometry
end
function M.resolve(a,keys,signals,fallback,parts,aliases)
    local gaze,complete,poses={},true,false
    local lids={}
    for _,side in ipairs({'L','R'}) do
        local function channel(signal)
            local key=signal..'.'..side
            return signals[key] or fallback[key]
        end
        lids[side]={blink=channel('blink') or signals.blink or fallback.blink,
            up=channel('eyeWide'),down=channel('eyeSquint')}
    end
    a.lids=lids
    for _,side in ipairs(sides) do
        local suffix=side:lower()
        for _,axis in ipairs({'Up','Down','In','Out'}) do
            local name='eyeLook'..axis..side
            local channel=signals[name] or keys[name:lower()]
            if channel then
                -- Shared iris channels map two eyes to the same signed direction.
                gaze[channel]=axis=='Up' and 'up' or axis=='Down' and 'down'
                    or ((axis=='Out')==(side=='Left') and 'left' or 'right')
            else complete=false end
        end
        for _,n in ipairs(names) do
            if keys['efeye'..n:lower()..suffix] then poses=true end
        end
        if keys['efeyesmall'..suffix] or keys['efeyelarge'..suffix] then poses=true end
    end
    a.eyes=poses and cfg.eye_poses and keys or nil
    a.gaze_keys=complete and gaze or nil
    local name=signals.eyeLookUpLeft or keys.eyelookupleft
    local cal=M.calibration(parts[aliases[name] or name])
    if not a.gaze_keys or cal~=a.calibration then a.gaze=nil end
    a.calibration=cal
    a.has_gaze=false
end

function M.follows(a)
    return a.gaze_keys and cfg.gaze_mode~=1 and (cfg.gaze_mode~=2 or not a.has_gaze)
end

function M.look(a,d)
    local g=M.follows(a) and a.gaze
    if not g then return end
    local mix=cfg.gaze_mode==3 and a.has_gaze and cfg.gaze_blend or 1
    local dir={left=g.x,right=-g.x,up=g.y,down=-g.y}
    for name,axis in pairs(a.gaze_keys) do
        d[name]=(d[name] or 0)*(1-mix)+math.max(0,dir[axis])*mix
    end
    return g.y*mix
end

-- Standard SKS profiles can provide upper and lower lid motions without the
-- dedicated Endfield poses. Keep authored blinks and squints in control.
function M.lids(a,d,y)
    if not y or cfg.gaze_lids==0 then return end
    for _,lid in pairs(a.lids) do
        local key=y>0 and lid.up or lid.down
        if key then
            local room=math.max(0,1-(d[lid.blink] or 0)-(d[lid.up] or 0)-(d[lid.down] or 0))
            local amount=math.min(room,math.abs(y)*cfg.gaze_lids*(y>0 and .30 or .48))
            if amount>0 then d[key]=math.max(d[key] or 0,amount) end
        end
    end
end

function M.mix(keys,d,y)
    for _,s in ipairs(sides) do
        local suffix=s:lower()
        local function key(n)return keys[n..suffix] end
        local function get(n)return d[key(n)] or 0 end
        local function put(n,x)if key(n) then d[key(n)]=x end end
        local blink=get('eyeblink')
        local smile=get('efeyesmile')
        if y and cfg.gaze_lids>0 then
            put('efeyerelax',math.max(get('efeyerelax'),math.max(0,-y)*cfg.gaze_lids*.48))
            put('eyewide',math.max(get('eyewide'),math.max(0,y)*cfg.gaze_lids*.30))
        end
        -- Blink has priority. Budget the other eyelid displacements on each side.
        local budget=1-blink
        if smile>0 then put('efeyesmile',smile*budget) end
        budget=budget*(1-smile)
        local sum=get('eyewide')+get('eyesquint')+get('cheeksquint')
        for _,n in ipairs(names) do if n~='Smile' then sum=sum+get('efeye'..n:lower()) end end
        local factor=budget/math.max(1,sum)
        for _,n in ipairs(names) do if n~='Smile' then
            local k='efeye'..n:lower()
            if d[key(k)] then put(k,get(k)*factor) end
        end end
        for _,k in ipairs({'eyewide','eyesquint','cheeksquint'}) do
            if d[key(k)] then put(k,get(k)*factor) end
        end
        local size=get('efeyelarge')-get('efeyesmall')
        if d[key('efeyelarge')] or d[key('efeyesmall')] then
            put('efeyelarge',math.max(size,0));put('efeyesmall',math.max(-size,0))
        end
    end
end
function M.target(prev,v,shot,t,cal)
    cal=cal or defaultGeometry
    local dx,dy,dz=v.x,v.y-cal.y,v.z-cal.z
    local h=math.sqrt(dx*dx+dz*dz)
    local yaw,pitch=math.deg(math.atan(dx,dz)),math.deg(math.atan(dy,h))
    local visibility=clamp((78-math.max(math.abs(yaw),math.abs(pitch)))/30,0,1)
    visibility=visibility*visibility*(3-2*visibility)
    local function aim(a,limit)
        return clamp((math.abs(a)-.65)/(limit-.65),0,1)*(a<0 and -1 or 1)*cfg.gaze_strength*visibility
    end
    local x,y=aim(yaw,cfg.gaze_horizontal),aim(pitch,cfg.gaze_vertical)
    local radius=math.max(1,math.sqrt(x*x+y*y))
    x,y=x/radius,y/radius
    if y<0 then y=y*cal.down end
    if prev and shot==prev.shot and t>=prev.t and t-prev.t<.25 then
        local a=alpha(t-prev.t,cfg.gaze_smooth)
        x,y=prev.x+a*(x-prev.x),prev.y+a*(y-prev.y)
    end
    return {x=x,y=y,t=t,shot=shot}
end
function M.capture(a,xf,last,now)
    local head=xf:call('getJointByName','Head')
    local p=last and last.p
    if not p then
        local cam=sdk.get_primary_camera()
        local go=cam and cam:call('get_GameObject')
        local trans=go and go:call('get_Transform')
        p=trans and Q.vec(trans:call('get_Position'))
    end
    if not head or not p then a.gaze=nil;return end
    local q=Q.quat(head:call('get_Rotation'))
    local v=Q.rotate(Q.inverse(q),Q.sub(p,head:call('get_Position')))
    a.gaze=M.target(a.gaze,v,last and last.shot,now,a.calibration)
end
return M
