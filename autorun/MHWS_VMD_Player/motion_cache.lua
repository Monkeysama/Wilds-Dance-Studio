-- Only importer paths are immutable. Keep one warm selection and let active
-- players hold their own data; ordinary user-edited JSON is still read on Play.
local M={}
local entries=setmetatable({},{__mode='v'})
local job,warm,candidate,since
local clock=mhws_vmd_link and mhws_vmd_link.now or os.clock
local deadline

function M.managed(path)
    return mhws_vmd_import and mhws_vmd_import.read_cache and path
        and path:match('^MHWS_VMD_Player/Cache/2%-%x+%.json$')
end

function M.ready(path)
    if not M.managed(path) or entries[path] then return true end
    if not job then job={path=path,data={}} end
    return false
end

function M.read(path)
    if not M.managed(path) then return json.load_file(path) end
    local raw=assert(entries[path],'Motion is not ready')
    if raw.load_error then error(raw.load_error,0) end
    return raw
end

-- One native transfer per frame, regardless of the number of remote players.
function M.tick()
    deadline=clock()+.004
    if not job then return end
    local ok,done,err=pcall(mhws_vmd_import.read_cache,job.path,job.data)
    if ok and done==nil then return end
    if not ok or not done then job.data={load_error=tostring(err or done)} end
    entries[job.path]=job.data
    warm,job=job.data,nil
end

function M.prefetch(path)
    if not M.managed(path) then return end
    local now=clock()
    if candidate~=path then candidate,since=path,now;return end
    if now-since>=.2 and not job then
        if entries[path] then warm=entries[path] else M.ready(path) end
    end
end

function M.reset()
    entries=setmetatable({},{__mode='v'})
    warm,job,candidate=nil,nil,nil
end

-- Only numeric preparation may yield. Never suspend a live RE object, an SDK
-- call or a partially acquired pose. All jobs share the frame's time budget.
local function pause(i)
    if i%32==0 and deadline and clock()>=deadline then coroutine.yield() end
end

function M.advance(owner,fn)
    if not owner.work then owner.work=coroutine.create(fn) end
    if deadline and clock()>=deadline then return false end
    local ok,value=coroutine.resume(owner.work,pause)
    if not ok then owner.work=nil;error(value,0) end
    if coroutine.status(owner.work)~='dead' then return false end
    owner.work=nil
    return true,value
end
return M
