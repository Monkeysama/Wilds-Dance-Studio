local Q=require('WildsDanceStudio.body_foot_orientation')
local M={}

function M.sample(ref,p,q,read,base)
    local function hit(offset)
        local point=Q.add(p,Q.rotate(q,offset))
        point.y=math.max(base,p.y)
        local h=read(point)
        if h then return h-base end
    end
    return hit(ref.sole[1]),hit(ref.sole[2])
end

local function clearance(ref,p,q,rear,front)
    local low=p.y+Q.rotate(q,ref.sole[1]).y-rear
    -- Rolled heels can rest on an outer edge or the tip of the toe box.
    for i=2,#ref.sole do low=math.min(low,p.y+Q.rotate(q,ref.sole[i]).y-front) end
    return low
end

-- The game may stand below the collision surface. Fade back to that
-- measured stance only on the last landing of each foot.
function M.calibrate(ref,p,q,rear,front)
    local idle=clearance(ref,p,q,rear,front)
    ref.idle=idle
    -- Leave 15 mm for heel roll beyond the measured standing correction.
    ref.lift=math.min(.065,math.max(.05,.001-idle+.015))
    return idle-math.max(-ref.lift,math.min(.045,idle-.001))
end

-- Limit the extra correction over ankle/toe IK at ledges and extreme rotations.
function M.gap(ref,p,q,fallback,rear,front,landing)
    if not ref.sole then return fallback end
    if not rear and not front then return fallback end
    local bias=ref.bias
    if landing then bias=bias+(ref.idle-bias)*landing end
    local gap=clearance(ref,p,q,rear or -math.huge,front or -math.huge)-bias
    -- A lone hit at an edge can prevent penetration but cannot establish a lower floor.
    local lower=rear and front and .05 or 0
    local lift=ref.lift or .05
    if rear and front and math.abs(rear-front)>.05 then lift=.05 end
    return math.max(fallback-lift,math.min(fallback+lower,gap))
end
return M
