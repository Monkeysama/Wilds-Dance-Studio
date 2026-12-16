-- Pure source-frame-relative Foot orientation adapter for the combined body probe.
-- It never writes a joint or registers callbacks. The v1 sidecar is immutable.
local M={}
local SHA256=require('WildsDanceStudio.sha256')
local VMD_SHA256='d38ce7541f94c2a4dbb873cb04e881eea6748b97a120934e5fcbe6053700bdcc'
local PMX_SHA256='24ca0155c0679dca8680923636dfb1a917eb6174a09958be39ab705cbfef647b'
local CACHE_SHA256='c10d0cbb6cd1754be28b90317a15c8cc0bdbb83c45ee0065bf3d67111377bc82'
local function finite(n) return type(n)=='number' and n==n and n~=math.huge and n~=-math.huge end
local function vec(v)
    if not v then return nil end
    local ok,x,y,z=pcall(function()return v.x,v.y,v.z end)
    return ok and finite(x) and finite(y) and finite(z) and {x=x,y=y,z=z} or nil
end
local function quat(v)
    if not v then return nil end
    local ok,w,x,y,z=pcall(function()return v.w,v.x,v.y,v.z end)
    if not ok or not finite(w) or not finite(x) or not finite(y) or not finite(z) then return nil end
    local n=math.sqrt(w*w+x*x+y*y+z*z)
    return n>1e-8 and {w=w/n,x=x/n,y=y/n,z=z/n} or nil
end
local function add(a,b)return{x=a.x+b.x,y=a.y+b.y,z=a.z+b.z}end
local function sub(a,b)return{x=a.x-b.x,y=a.y-b.y,z=a.z-b.z}end
local function scale(a,s)return{x=a.x*s,y=a.y*s,z=a.z*s}end
local function dot(a,b)return a.x*b.x+a.y*b.y+a.z*b.z end
local function cross(a,b)return{x=a.y*b.z-a.z*b.y,y=a.z*b.x-a.x*b.z,z=a.x*b.y-a.y*b.x}end
local function length(a)return math.sqrt(dot(a,a))end
local function unit(a)local n=length(a);return n>1e-8 and scale(a,1/n) or nil end
local function qmul(a,b)return{w=a.w*b.w-a.x*b.x-a.y*b.y-a.z*b.z,x=a.w*b.x+a.x*b.w+a.y*b.z-a.z*b.y,y=a.w*b.y-a.x*b.z+a.y*b.w+a.z*b.x,z=a.w*b.z+a.x*b.y-a.y*b.x+a.z*b.w}end
local function qinv(a)return{w=a.w,x=-a.x,y=-a.y,z=-a.z}end
local function qangle(a,b)
    local d=math.abs(a.w*b.w+a.x*b.x+a.y*b.y+a.z*b.z)
    return math.deg(2*math.acos(math.min(1,math.max(-1,d))))
end
local function qrotate(q,v)return(qmul(qmul(q,{w=0,x=v.x,y=v.y,z=v.z}),qinv(q)))end
local function qslerp(a,b,t)
    local d=a.w*b.w+a.x*b.x+a.y*b.y+a.z*b.z
    if d<0 then b={w=-b.w,x=-b.x,y=-b.y,z=-b.z};d=-d end
    if d>.9995 then
        local q={w=a.w+(b.w-a.w)*t,x=a.x+(b.x-a.x)*t,y=a.y+(b.y-a.y)*t,z=a.z+(b.z-a.z)*t}
        local n=math.sqrt(q.w*q.w+q.x*q.x+q.y*q.y+q.z*q.z);return{w=q.w/n,x=q.x/n,y=q.y/n,z=q.z/n}
    end
    local theta=math.acos(math.min(1,d));local s=math.sin(theta)
    local x=math.sin((1-t)*theta)/s;local y=math.sin(t*theta)/s
    return{w=a.w*x+b.w*y,x=a.x*x+b.x*y,y=a.y*x+b.y*y,z=a.z*x+b.z*y}
end
local function from_to(a,b)
    a,b=unit(a),unit(b);if not a or not b then return nil end
    local d=math.max(-1,math.min(1,dot(a,b)))
    if d>.999999 then return{w=1,x=0,y=0,z=0} end
    local axis=cross(a,b)
    if d<-.999999 then
        local basis=math.abs(a.x)<math.abs(a.y) and {x=1,y=0,z=0} or {x=0,y=1,z=0}
        axis=unit(cross(a,basis));return{w=0,x=axis.x,y=axis.y,z=axis.z}
    end
    local q={w=1+d,x=axis.x,y=axis.y,z=axis.z};local n=math.sqrt(q.w*q.w+q.x*q.x+q.y*q.y+q.z*q.z)
    return{w=q.w/n,x=q.x/n,y=q.y/n,z=q.z/n}
end
local function orthogonal_up(forward,up)
    local f=unit(forward);return f and unit(sub(up,scale(f,dot(up,f)))) or nil
end
local function align_basis(sf,su,tf,tu)
    sf,su,tf,tu=unit(sf),orthogonal_up(sf,su),unit(tf),orthogonal_up(tf,tu)
    if not sf or not su or not tf or not tu then return nil,'degenerate foot axis' end
    local first=from_to(sf,tf);local second=from_to(qrotate(first,su),tu)
    return qmul(second,first)
end
local function distance(a,b)return length(sub(a,b))end
local function csv(text)
    local out={};for n in tostring(text):gmatch('[^,]+') do out[#out+1]=tonumber(n) end
    return #out==3 and {x=out[1],y=out[2],z=out[3]} or nil
end
local function parse_sidecar(raw)
    local meta={frames={}}
    for line in raw:gmatch('[^\r\n]+') do
        if line:sub(1,1)~='#' then
            local k,v=line:match('^([%w_]+)=(.+)$')
            if k then meta[k]=v
            elseif line:sub(1,6)=='axis_L' or line:sub(1,6)=='axis_R' then
                local side,fsrc,usrc=line:match('^axis_([LR])\tforward\t([^\t]+)\tup\t([^\t]+)$')
                if side then meta['axis_'..side]={forward=csv(fsrc),up=csv(usrc)} end
            elseif line:sub(1,5)=='frame' then
                meta.header=true
            elseif line:match('^%d+\t') then
                local c={};for v in (line..'\t'):gmatch('(.-)\t') do c[#c+1]=v end
                if #c==9 then
                    local f=tonumber(c[1]);if f~=#meta.frames or f%1~=0 then return nil,'orientation row order/duplicate' end;local q={}
                    for _,side in ipairs({'L','R'}) do local o=side=='L' and 2 or 6;q[side]={w=tonumber(c[o]),x=tonumber(c[o+1]),y=tonumber(c[o+2]),z=tonumber(c[o+3])} end
                    meta.frames[f+1]=q
                else return nil,'orientation row shape invalid' end
            end
        end
    end
    if meta.schema_version~='1' or meta.algorithm~='pmx-vmd-source-foot-orientation-delta-v1'
        or meta.source_pmx_sha256~=PMX_SHA256 or meta.source_vmd_sha256~=VMD_SHA256 or tonumber(meta.max_frame)~=1078
        or not meta.header or #meta.frames~=1079 then return nil,'orientation sidecar metadata mismatch' end
    for _,side in ipairs({'L','R'}) do
        local a=meta['axis_'..side];if not a or not a.forward or not a.up then return nil,'orientation sidecar axis missing '..side end
        for i=1,#meta.frames do local q=meta.frames[i] and meta.frames[i][side];if not q then return nil,'orientation row missing '..side..' '..(i-1) end;if not finite(q.w) or not finite(q.x) or not finite(q.y) or not finite(q.z) then return nil,'non-finite orientation quaternion' end;local n=math.sqrt(q.w*q.w+q.x*q.x+q.y*q.y+q.z*q.z);if not finite(n) or n<.99 or n>1.01 then return nil,'orientation quaternion invalid '..side..' '..(i-1) end end
    end
    meta.max_frame=tonumber(meta.max_frame)
    return meta
end

function M.load(profile)
    if not profile or not profile.vmd or not profile.source
        or profile.vmd.sha256~=VMD_SHA256 or profile.source.pmx_sha256~=PMX_SHA256 then
        return nil,'combined Foot test only supports audited dance profile'
    end
    local ok,f=pcall(io.open,'WildsDanceStudio\\foot_orientation_v1.tsv','rb')
    if not ok or not f then return nil,'orientation sidecar unavailable' end
    local read_ok,raw=pcall(f.read,f,'*a');pcall(f.close,f)
    if not read_ok or type(raw)~='string' or #raw>1000000
        or SHA256.digest(raw)~=CACHE_SHA256 then return nil,'orientation sidecar SHA-256 mismatch' end
    local source,err=parse_sidecar(raw)
    if not source then return nil,err end
    for _,side in ipairs({'L','R'}) do
        if qangle(source.frames[1][side],{w=1,x=0,y=0,z=0})>1e-4 then return nil,'Foot frame0 must be identity' end
    end
    return source
end
function M.bind(source,side,anchor_world,shin_world,foot_offset,instep_offset,instep_local,toe_offset)
    -- The two target axes come from authored frame0 FK, NOT processed live pose
    -- from the previous tick. They include the current rig's Instep/Toe offsets.
    local toe_vector=add(instep_offset,qrotate(instep_local,toe_offset))
    local target_forward=qrotate(anchor_world,toe_vector)
    local target_up=qrotate(shin_world,scale(foot_offset,-1))
    local axes=source['axis_'..side]
    local alignment,err=align_basis(axes.forward,axes.up,target_forward,target_up)
    if not alignment then return nil,err end
    return {alignment=alignment,anchor=anchor_world}
end
function M.prepare(source,binding,side,frame,authored_shin_world)
    if not finite(frame) or frame<0 or frame>source.max_frame then return nil,'Foot source frame out of range' end
    local low=math.floor(frame)
    local delta=qslerp(source.frames[low+1][side],source.frames[math.min(low+2,#source.frames)][side],frame-low)
    local mapped=qmul(qmul(binding.alignment,delta),qinv(binding.alignment))
    local desired_world=quat(qmul(mapped,binding.anchor))
    -- Cancel the parent ONCE using this frame's analytically predicted Shin.
    local desired_local=quat(qmul(qinv(authored_shin_world),desired_world))
    if not desired_world or not desired_local then return nil,'invalid Foot goal' end
    if qangle(desired_world,binding.anchor)>45 then return nil,'Foot delta exceeds 45 deg budget' end
    return {world=desired_world,rotation=desired_local}
end
M.mul=qmul;M.rotate=qrotate;M.inverse=qinv;M.angle=qangle;M.distance=distance
M.slerp=qslerp
M.vec=vec;M.quat=quat;M.sub=sub;M.add=add;M.align=align_basis
return M
